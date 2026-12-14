"""Model diagnostics for any highspy.Highs model (catalog Model or user-built).

  formulation_check(h, names=None) -> [{"text", "severity", "where"}]
      Pre-solve checks on the model as built. Read-only: never changes h.

  explain_infeasible(h, names=None, max_items=10, time_limit=30.0, minimal_time=5.0) -> dict
      Finds a small set of constraints/bounds that cannot all hold and explains
      it in plain language. Works on a private copy of the model; h is untouched.
      minimal_time caps the seconds HiGHS spends shrinking the set to a minimal one.

`h` may be a highspy.Highs or any object with a `.h` Highs attribute (catalog
_highs.Model). `names` optionally maps raw row/column names to friendly labels.

Verified against highspy 1.16.1:
  * getIis() with the default iis_strategy=0 ("light test") only catches
    trivial conflicts (a column with lb > ub, one row vs. its columns' bounds);
    it returns an EMPTY IIS for e.g. {x + y <= 1, x >= 2}. Presolve and
    solving first make no difference.
  * iis_strategy=4 (kIisStrategyIrreducible) or 6 (= 2 elastic LP + 4) returns
    a true IIS without a prior solve. row_status_/col_status_ are indexed by
    ALL rows/cols: 1 in conflict, 0 maybe, -1 not in conflict.
  * Strategy 4/6 is slow on big IISs (50x50 transportation: ~4-6 s); when
    iis_time_limit cuts it short getIis returns kWarning with a partially
    reduced set, which we re-check with one LP solve before using.
    Strategy 2 alone is fast (100x100: ~1.2 s) but not guaranteed minimal.
  * For a MIP, getIis() works on the LP relaxation: if the relaxation is
    infeasible you get its IIS; if only integrality makes it infeasible
    (e.g. 2x = 1, x integer) it returns kWarning with valid_ = False.
    That case falls back to our own deletion filter that solves MIPs.
"""
import math
import time

import highspy

INF = highspy.kHighsInf
_TOL = 1e-9
_CAP = 10   # max items reported per check type in formulation_check


# ---------------------------------------------------------------- helpers
def _highs(h):
    if isinstance(h, highspy.Highs):
        return h
    inner = getattr(h, "h", None)
    if isinstance(inner, highspy.Highs):
        return inner
    raise TypeError("expected a highspy.Highs model (or an object with a .h Highs attribute)")


def _fmt(v):
    if v >= INF:
        return "unlimited"
    if v <= -INF:
        return "-unlimited"
    return f"{v:.6g}"


class _View:
    """Plain-Python snapshot of the LP: bounds, costs, names, row and column lists."""

    def __init__(self, h, names=None):
        lp = h.getLp()
        self.nr, self.nc = int(lp.num_row_), int(lp.num_col_)
        self.clo = [float(v) for v in lp.col_lower_]
        self.cup = [float(v) for v in lp.col_upper_]
        self.rlo = [float(v) for v in lp.row_lower_]
        self.rup = [float(v) for v in lp.row_upper_]
        self.cost = [float(v) for v in lp.col_cost_]
        self.maximize = lp.sense_ == highspy.ObjSense.kMaximize
        integ = list(lp.integrality_)
        self.integer = [bool(integ) and int(integ[j]) in (1, 3) for j in range(self.nc)]
        cn, rn = list(lp.col_names_), list(lp.row_names_)
        names = names or {}
        self.cname = [cn[j] if j < len(cn) and cn[j] else f"col{j}" for j in range(self.nc)]
        self.rname = [rn[i] if i < len(rn) and rn[i] else f"row{i}" for i in range(self.nr)]
        self.clabel = [names.get(n, n) for n in self.cname]
        self.rlabel = [names.get(n, n) for n in self.rname]
        A = lp.a_matrix_
        start, idx = list(A.start_), list(A.index_)
        val = [float(v) for v in A.value_]
        self.rows = [[] for _ in range(self.nr)]
        self.cols = [[] for _ in range(self.nc)]
        if A.format_ == highspy.MatrixFormat.kColwise:
            for j in range(min(self.nc, len(start) - 1)):
                for k in range(start[j], start[j + 1]):
                    if val[k] != 0.0:
                        self.rows[idx[k]].append((j, val[k]))
                        self.cols[j].append((idx[k], val[k]))
        else:  # kRowwise / kRowwisePartitioned: start_ still spans each row
            for i in range(min(self.nr, len(start) - 1)):
                for k in range(start[i], start[i + 1]):
                    if val[k] != 0.0:
                        self.rows[i].append((idx[k], val[k]))
                        self.cols[idx[k]].append((i, val[k]))

    def binary(self, j):
        return self.integer[j] and self.clo[j] >= -_TOL and self.cup[j] <= 1 + _TOL

    def expr(self, i, max_terms=6):
        terms = self.rows[i]
        out = []
        for n, (j, a) in enumerate(terms[:max_terms]):
            sign = "-" if a < 0 else "+"
            mag = abs(a)
            t = self.clabel[j] if mag == 1 else f"{mag:.6g}*{self.clabel[j]}"
            out.append((("-" if sign == "-" else "") + t) if n == 0 else f" {sign} {t}")
        s = "".join(out) if out else "0"
        if len(terms) > max_terms:
            s += f" + ... ({len(terms)} terms)"
        return s


def _item(text, severity, where):
    return {"text": text, "severity": severity, "where": where}


# ---------------------------------------------------------------- formulation_check
def formulation_check(h, names=None):
    h = _highs(h)
    v = _View(h, names)
    out = []
    buckets = {}

    def add(kind, text, severity, where):
        n = buckets.get(kind, 0)
        buckets[kind] = n + 1
        if n < _CAP:
            out.append(_item(text, severity, where))

    # contradictory bounds
    for j in range(v.nc):
        if v.clo[j] > v.cup[j] + _TOL:
            add("col_lbub", f"Variable '{v.clabel[j]}' must be at least {_fmt(v.clo[j])} and at most "
                f"{_fmt(v.cup[j])} - impossible.", "error", v.cname[j])
        elif v.integer[j]:
            lo, up = v.clo[j], v.cup[j]
            flo = math.isfinite(lo) and abs(lo - round(lo)) > 1e-9
            fup = math.isfinite(up) and abs(up - round(up)) > 1e-9
            if flo or fup:
                clo = math.ceil(lo - 1e-9) if math.isfinite(lo) else lo
                fup_ = math.floor(up + 1e-9) if math.isfinite(up) else up
                if clo > fup_:
                    add("int_frac", f"Whole-number variable '{v.clabel[j]}' must lie between {_fmt(lo)} and "
                        f"{_fmt(up)}, but no whole number fits there.", "error", v.cname[j])
                else:
                    add("int_frac", f"Whole-number variable '{v.clabel[j]}' has fractional limits "
                        f"({_fmt(lo)} to {_fmt(up)}); it can only take {_fmt(clo)} to {_fmt(fup_)}.",
                        "warning", v.cname[j])
    for i in range(v.nr):
        if v.rlo[i] > v.rup[i] + _TOL:
            add("row_lbub", f"Constraint '{v.rlabel[i]}' needs at least {_fmt(v.rlo[i])} and at most "
                f"{_fmt(v.rup[i])} - impossible.", "error", v.rname[i])

    # empty rows / rows impossible from variable limits
    for i in range(v.nr):
        lo, up = v.rlo[i], v.rup[i]
        if not v.rows[i]:
            if lo > _TOL or up < -_TOL:
                add("row_empty_bad", f"Constraint '{v.rlabel[i]}' has no variables in it (its left side is always 0), "
                    f"but it requires a value between {_fmt(lo)} and {_fmt(up)} - it can never hold.",
                    "error", v.rname[i])
            elif lo > -INF or up < INF:
                add("row_empty", f"Constraint '{v.rlabel[i]}' has no variables in it; it has no effect. "
                    "Check that its terms were added.", "warning", v.rname[i])
            continue
        mn = mx = 0.0
        for j, a in v.rows[i]:
            l, u = v.clo[j], v.cup[j]
            mn += a * (l if a > 0 else u)
            mx += a * (u if a > 0 else l)
        if not math.isnan(mn) and up < INF and mn > up + 1e-6 * max(1, abs(up)):
            add("row_act", f"Constraint '{v.rlabel[i]}' allows at most {_fmt(up)}, but even with every variable at its "
                f"limit the smallest possible value is {_fmt(mn)} - it can never hold.", "error", v.rname[i])
        if not math.isnan(mx) and lo > -INF and mx < lo - 1e-6 * max(1, abs(lo)):
            add("row_act", f"Constraint '{v.rlabel[i]}' needs at least {_fmt(lo)}, but even with every variable at its "
                f"limit the largest possible value is {_fmt(mx)} - it can never hold.", "error", v.rname[i])

    # columns: unused, unbounded improving direction
    for j in range(v.nc):
        c = v.cost[j]
        if abs(c) > _TOL:
            d = 1 if (c > 0) == v.maximize else -1      # direction that improves the objective
            col_free = v.cup[j] >= INF if d > 0 else v.clo[j] <= -INF
            blocked = False
            for i, a in v.cols[j]:
                delta = a * d
                if (delta > 0 and v.rup[i] < INF) or (delta < 0 and v.rlo[i] > -INF):
                    blocked = True
                    break
            if col_free and not blocked:
                way = "up" if d > 0 else "down"
                add("unbounded", f"Variable '{v.clabel[j]}' improves the objective and nothing stops it going {way} "
                    "forever (no limit on it and no constraint holds it back) - the model is unbounded if it has "
                    "any solution. Add a limit.", "error", v.cname[j])
            elif not v.cols[j]:
                add("col_empty_cost", f"Variable '{v.clabel[j]}' is in the objective but in no constraint; it will just "
                    "sit at its best limit. Check that it was added to its constraints.", "warning", v.cname[j])
        elif not v.cols[j]:
            add("col_unused", f"Variable '{v.clabel[j]}' is not used anywhere (no constraint, no cost).",
                "info", v.cname[j])

    # coefficient range and big-M
    amax = amin = None
    wmax = wmin = None
    for i in range(v.nr):
        for j, a in v.rows[i]:
            m = abs(a)
            if amax is None or m > amax:
                amax, wmax = m, (i, j)
            if amin is None or m < amin:
                amin, wmin = m, (i, j)
            if m >= 1e6 and v.binary(j):
                add("bigm", f"Constraint '{v.rlabel[i]}' multiplies yes/no variable '{v.clabel[j]}' by {m:.3g}. "
                    "A big-M this large can make the solver accept wrong answers or run slowly; use the "
                    "smallest value that is still always large enough.", "warning", v.rname[i])
    if amax and amin and amax / amin > 1e6:
        add("range", f"Coefficients range from {amin:.3g} (in '{v.rlabel[wmin[0]]}') to {amax:.3g} "
            f"(in '{v.rlabel[wmax[0]]}'), a ratio of {amax / amin:.1e}. That usually means mixed units "
            "(e.g. dollars vs. millions) or a big-M that is too large; rescale.", "warning",
            f"{v.rname[wmin[0]]}, {v.rname[wmax[0]]}")

    # duplicate / parallel rows
    seen = {}
    for i in range(v.nr):
        r = v.rows[i]
        if not r:
            continue
        s = r[0][1]
        key = tuple(sorted((j, float(f"{a / s:.10g}")) for j, a in r))
        lo, up = v.rlo[i] / s, v.rup[i] / s
        if s < 0:
            lo, up = up, lo
        if key in seen:
            k, plo, pup = seen[key]
            if max(lo, plo) > min(up, pup) + 1e-9 * max(1, abs(lo), abs(up)):
                add("dup", f"Constraints '{v.rlabel[k]}' and '{v.rlabel[i]}' have the same left side "
                    "but limits that contradict each other - they can't both hold.", "error", v.rname[i])
            else:
                add("dup", f"Constraint '{v.rlabel[i]}' repeats '{v.rlabel[k]}' (same variables and "
                    "coefficients); one of them is redundant.", "warning", v.rname[i])
        else:
            seen[key] = (i, lo, up)

    for kind, n in buckets.items():
        if n > _CAP:
            out.append(_item(f"... and {n - _CAP} more issues like the ones above.", "info", kind))
    order = {"error": 0, "warning": 1, "info": 2}
    out.sort(key=lambda o: order[o["severity"]])
    return out


# ---------------------------------------------------------------- explain_infeasible
_ST_INFEAS = {"Infeasible", "Primal infeasible or unbounded"}


class _Copy:
    """Private copy of the model with a zero objective, for feasibility tests."""

    def __init__(self, h, deadline):
        self.h = highspy.Highs()
        self.h.setOptionValue("output_flag", False)
        self.h.passModel(h.getModel())
        self.deadline = deadline
        n = self.h.getNumCol()
        if n:
            self.h.changeColsCost(n, list(range(n)), [0.0] * n)
        self.unknown = 0

    def status(self):
        """'infeasible' | 'feasible' | 'unknown' (time limit or other)."""
        left = self.deadline - time.monotonic()
        if left <= 0:
            self.unknown += 1
            return "unknown"
        self.h.setOptionValue("time_limit", float(left))
        self.h.run()
        st = self.h.modelStatusToString(self.h.getModelStatus())
        if st in _ST_INFEAS:       # zero objective -> can't be unbounded
            return "infeasible"
        if st == "Optimal":
            return "feasible"
        self.unknown += 1
        return "unknown"


def _deletion_filter(cp, cands, relax, restore):
    """Drop candidates (in growing/shrinking chunks) while the model stays infeasible.
    Only drops when infeasibility is CONFIRMED, so the kept set is always infeasible."""
    keep, i, chunk = [], 0, max(1, len(cands) // 8)
    while i < len(cands):
        if time.monotonic() >= cp.deadline:
            keep.extend(cands[i:])
            return keep, False
        grp = cands[i:i + chunk]
        relax(grp)
        if cp.status() == "infeasible":
            i += len(grp)
            chunk *= 2
        else:
            restore(grp)
            if len(grp) == 1:
                keep.append(grp[0])
                i += 1
            else:
                chunk = max(1, len(grp) // 2)
    return keep, True


def _own_filter(h, v, deadline):
    """Deletion filter over rows, then over finite column bounds. Solves the model
    itself (MIP if it is one) on a zero objective."""
    cp = _Copy(h, deadline)
    rows = [i for i in range(v.nr) if v.rlo[i] > -INF or v.rup[i] < INF]

    def rrelax(g):
        for i in g:
            cp.h.changeRowBounds(i, -INF, INF)

    def rrestore(g):
        for i in g:
            cp.h.changeRowBounds(i, v.rlo[i], v.rup[i])

    keep_rows, done1 = _deletion_filter(cp, rows, rrelax, rrestore)
    # rows not kept are already relaxed in cp; now filter column bounds of involved columns
    cols = sorted({j for i in keep_rows for j, _ in v.rows[i]} |
                  {j for j in range(v.nc) if v.clo[j] > v.cup[j]})
    cb = [(j, "lower") for j in cols if v.clo[j] > -INF] + [(j, "upper") for j in cols if v.cup[j] < INF]
    cur = {j: [v.clo[j], v.cup[j]] for j in cols}

    def brelax(g):
        for j, side in g:
            cur[j][0 if side == "lower" else 1] = -INF if side == "lower" else INF
            cp.h.changeColBounds(j, cur[j][0], cur[j][1])

    def brestore(g):
        for j, side in g:
            cur[j][0 if side == "lower" else 1] = v.clo[j] if side == "lower" else v.cup[j]
            cp.h.changeColBounds(j, cur[j][0], cur[j][1])

    keep_b, done2 = _deletion_filter(cp, cb, brelax, brestore)
    return keep_rows, keep_b, done1 and done2 and cp.unknown == 0


def _single_row_fix(h, v, rows, deadline, budget_rows):
    """For each conflict row, the smallest loosening of THAT row alone that makes the
    whole model feasible (elastic solve). Returns {row index: (raise upper by, lower lower by)}."""
    out = {}
    if not rows:
        return out
    cp = _Copy(h, deadline)
    slack = {}
    for i in rows[:budget_rows]:
        base = cp.h.getNumCol()
        cp.h.addCol(1.0, 0.0, 0.0, 1, [i], [1.0])    # pushes the row value up
        cp.h.addCol(1.0, 0.0, 0.0, 1, [i], [-1.0])   # pushes it down
        slack[i] = (base, base + 1)
    for i, (a, b) in slack.items():
        cp.h.changeColBounds(a, 0.0, INF)
        cp.h.changeColBounds(b, 0.0, INF)
        if cp.status() == "feasible":
            cv = cp.h.getSolution().col_value
            up_by, down_by = float(cv[b]), float(cv[a])   # col b raises the upper limit, col a lowers the lower one
            if up_by > 1e-9 or down_by > 1e-9:
                out[i] = (up_by, down_by)
        cp.h.changeColBounds(a, 0.0, 0.0)
        cp.h.changeColBounds(b, 0.0, 0.0)
    return out


def _row_text(v, i, side):
    lo, up = v.rlo[i], v.rup[i]
    e = v.expr(i)
    if lo == up:
        return f"'{v.rlabel[i]}' requires {e} to equal exactly {_fmt(lo)}"
    if side == "upper" or (side is None and up < INF and lo <= -INF):
        return f"'{v.rlabel[i]}' allows {e} to be at most {_fmt(up)}"
    if side == "lower" or (side is None and lo > -INF and up >= INF):
        return f"'{v.rlabel[i]}' requires {e} to be at least {_fmt(lo)}"
    return f"'{v.rlabel[i]}' requires {e} to stay between {_fmt(lo)} and {_fmt(up)}"


def _bound_text(v, j, side):
    n = v.clabel[j]
    lo, up = v.clo[j], v.cup[j]
    if lo > up:
        return f"'{n}' must be at least {_fmt(lo)} and at most {_fmt(up)}"
    if side == "both" or (lo == up):
        return f"'{n}' is fixed at {_fmt(lo)}" if lo == up else f"'{n}' must stay between {_fmt(lo)} and {_fmt(up)}"
    if side == "lower":
        return f"'{n}' can't be negative" if lo == 0 else f"'{n}' must be at least {_fmt(lo)}"
    return f"'{n}' can be at most {_fmt(up)}"


_RB = {2: "lower", 3: "upper", 4: "both"}


def _highs_iis(h, strategy, tl):
    """Run HiGHS getIis on a copy. Returns (rows[(i, side)], bounds[(j, side)], irreducible) or None.
    row_status_/col_status_ are indexed by ALL rows/cols (-1 = not in conflict, 0 = maybe, 1 = in conflict)."""
    if tl <= 0:
        return None
    ih = highspy.Highs()
    ih.setOptionValue("output_flag", False)
    ih.passModel(h.getModel())
    ih.setOptionValue("iis_strategy", int(strategy))
    ih.setOptionValue("iis_time_limit", float(max(0.05, tl)))
    try:
        hs, iis = ih.getIis()
    except Exception:          # noqa: BLE001  - highspy without getIis
        return None
    if hs == highspy.HighsStatus.kError or not iis.valid_ or (len(iis.row_index_) + len(iis.col_index_)) == 0:
        return None
    ri, ci = [int(i) for i in iis.row_index_], [int(j) for j in iis.col_index_]
    rstat, cstat = list(iis.row_status_), list(iis.col_status_)
    irr = hs == highspy.HighsStatus.kOk and all(i < len(rstat) and int(rstat[i]) == 1 for i in ri) \
        and all(j < len(cstat) and int(cstat[j]) == 1 for j in ci)
    rows = [(i, _RB.get(int(b))) for i, b in zip(ri, iis.row_bound_)]
    bounds = [(j, _RB[int(b)]) for j, b in zip(ci, iis.col_bound_) if int(b) in _RB]
    return rows, bounds, irr


def _subset_infeasible(h, v, rows, bounds, deadline):
    """True if the LP relaxation restricted to just these rows and bounds is infeasible."""
    cp = _Copy(h, deadline)
    n = cp.h.getNumCol()
    if n:
        cp.h.changeColsIntegrality(n, list(range(n)), [0] * n)
    keep_r = {i for i, _ in rows}
    for i in range(v.nr):
        if i not in keep_r:
            cp.h.changeRowBounds(i, -INF, INF)
    keep_b = {}
    for j, side in bounds:
        keep_b.setdefault(j, set()).add(side)
    for j in range(v.nc):
        sides = keep_b.get(j, set())
        lo = v.clo[j] if sides & {"lower", "both"} else -INF
        up = v.cup[j] if sides & {"upper", "both"} else INF
        if lo != v.clo[j] or up != v.cup[j]:
            cp.h.changeColBounds(j, lo, up)
    return cp.status() == "infeasible"


def explain_infeasible(h, names=None, max_items=10, time_limit=30.0, minimal_time=5.0):
    t0 = time.monotonic()
    deadline = t0 + float(time_limit)
    h = _highs(h)
    v = _View(h, names)
    res = {"status": "unknown", "conflict_rows": [], "conflict_bounds": [], "explanation": [],
           "method": "", "irreducible": False, "seconds": 0.0}
    is_mip = any(v.integer)

    def done():
        res["seconds"] = round(time.monotonic() - t0, 3)
        return res

    # 1. confirm infeasibility on a copy (zero objective)
    cp = _Copy(h, deadline)
    st = cp.status()
    res["status"] = st
    if st == "feasible":
        res["explanation"] = ["The model has a feasible solution, so there is no conflict to explain. "
                              "If the solver said otherwise, it may have hit a time limit or a numerical problem."]
        res["method"] = "feasibility check (zero objective)"
        return done()
    if st == "unknown":
        res["explanation"] = ["Could not confirm within the time limit whether the model has any solution."]
        res["method"] = "feasibility check timed out"
        return done()

    # 2. HiGHS IIS: irreducible (elastic seed + deletion) within half the budget,
    #    then the fast elastic-only strategy, then our own deletion filter.
    rows_sides, bounds_sides, method = None, None, ""
    lp_relax_infeasible = True
    got = _highs_iis(h, 6, min(float(minimal_time), 0.5 * (deadline - time.monotonic())))
    if got and got[2]:
        method = "HiGHS IIS (iis_strategy=6: elastic LP, then reduced to an irreducible set)"
    elif got and _subset_infeasible(h, v, got[0], got[1], deadline):
        method = ("HiGHS IIS (iis_strategy=6) cut short by the time limit; the set was re-checked and "
                  "does conflict, but may not be minimal")
    else:
        got = _highs_iis(h, 2, deadline - time.monotonic())
        if got and (got[2] or _subset_infeasible(h, v, got[0], got[1], deadline)):
            method = "HiGHS IIS (iis_strategy=2: elastic LP, fast, not guaranteed minimal; re-checked)"
        else:
            got = None
    if got:
        rows_sides, bounds_sides, res["irreducible"] = got
        if is_mip:
            method += " on the LP relaxation - whole-number rules were not needed for this conflict"
    else:
        if is_mip:
            r = highspy.Highs()
            r.setOptionValue("output_flag", False)
            r.passModel(h.getModel())
            n = r.getNumCol()
            r.changeColsIntegrality(n, list(range(n)), [0] * n)
            lp_relax_infeasible = _Copy(r, deadline).status() == "infeasible"
        kr, kb, irr = _own_filter(h, v, deadline)
        rows_sides = [(i, None) for i in kr]
        bounds_sides = [(j, s) for j, s in kb]
        res["irreducible"] = irr
        method = ("deletion filter (own: drop rows, then variable limits, while the "
                  + ("MIP" if is_mip else "LP") + " stays infeasible)"
                  + ("" if irr else "; stopped early or some solves timed out, so the set may not be minimal")
                  + ("; HiGHS IIS unavailable because the LP relaxation is feasible" if is_mip and not lp_relax_infeasible
                     else "; HiGHS IIS returned nothing usable"))
    res["method"] = method

    for i, side in rows_sides:
        res["conflict_rows"].append({"name": v.rname[i], "label": v.rlabel[i], "lower": v.rlo[i],
                                     "upper": v.rup[i], "side": side, "text": _row_text(v, i, side)})
    for j, side in bounds_sides:
        val = v.clo[j] if side == "lower" else v.cup[j] if side == "upper" else None
        res["conflict_bounds"].append({"name": v.cname[j], "label": v.clabel[j], "side": side,
                                       "lower": v.clo[j], "upper": v.cup[j], "value": val,
                                       "integer": v.integer[j], "text": _bound_text(v, j, side)})

    # 3. plain-language explanation
    ex = []
    parts = [r["text"] for r in res["conflict_rows"]]
    nonneg = [b for b in res["conflict_bounds"] if b["side"] == "lower" and b["lower"] == 0]
    if len(nonneg) > 3:
        nn_ids = {id(b) for b in nonneg}
        parts += [b["text"] for b in res["conflict_bounds"] if id(b) not in nn_ids]
        shown_n = ", ".join(f"'{b['label']}'" for b in nonneg[:5])
        parts.append(f"{len(nonneg)} variables ({shown_n}, ...) can't be negative")
    else:
        parts += [b["text"] for b in res["conflict_bounds"]]
    ints = [v.clabel[j] for j in sorted({j for i, _ in rows_sides for j, _ in v.rows[i]}) if v.integer[j]]
    if is_mip and not lp_relax_infeasible:
        parts.append("the whole-number (yes/no or integer) requirement on " +
                     ", ".join(f"'{n}'" for n in ints[:max_items]) + (" ..." if len(ints) > max_items else ""))
    n = len(parts)
    ex.append(f"These {n} rules can't all hold at the same time:" if n > 1 else "This rule can never hold:")
    shown = parts[:max_items]
    ex.extend(f"- {p}." for p in shown)
    if n > len(shown):
        ex.append(f"- ... and {n - len(shown)} more (see conflict_rows / conflict_bounds).")
    fixes = _single_row_fix(h, v, [i for i, _ in rows_sides], deadline, max_items)
    for i, (up_by, down_by) in fixes.items():
        lo, up = v.rlo[i], v.rup[i]
        if lo == up:
            new = lo + up_by - down_by
            ex.append(f"Changing '{v.rlabel[i]}' alone from {_fmt(lo)} to {_fmt(new)} would make the model solvable.")
        elif up_by > 1e-9:
            ex.append(f"Raising the limit in '{v.rlabel[i]}' alone from {_fmt(up)} to {_fmt(up + up_by)} "
                      "would make the model solvable.")
        else:
            ex.append(f"Lowering the requirement in '{v.rlabel[i]}' alone from {_fmt(lo)} to {_fmt(lo - down_by)} "
                      "would make the model solvable.")
    if rows_sides:
        names_ = ", ".join(f"'{v.rlabel[i]}'" for i, _ in rows_sides[:max_items])
        ex.append(f"To fix it, loosen at least one of: {names_}"
                  + (" (or the variable limits listed)" if bounds_sides else "")
                  + " - or check the data behind them.")
    elif bounds_sides:
        ex.append("To fix it, correct the variable limits listed above.")
    if is_mip and not lp_relax_infeasible and ints:
        ex.append("Allowing fractional values for " + ", ".join(f"'{n}'" for n in ints[:max_items])
                  + " would also remove this conflict.")
    res["explanation"] = ex
    return done()
