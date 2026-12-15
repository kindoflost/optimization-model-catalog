"""Plain-language sensitivity report for a solved catalog LP (HiGHS).

sensitivity(m, objective_label="cost", units=None, top=5) -> list of dicts
  constraints (largest |shadow price| first, at most `top`):
    {"kind": "constraint", "constraint": name, "shadow_price": float,
     "rhs": float, "valid_from": float|None, "valid_to": float|None, "sentence": str}
  variables at zero that are not worth using (largest |reduced cost| first, at most `top`):
    {"kind": "variable", "variable": label, "reduced_cost": float, "sentence": str}

Sign convention (same as result()["duals"]): shadow_price = change in the
objective per +1 unit of the constraint's right-hand side, reading the
constraint as written (variables left, constant right).  valid_from/valid_to
is the right-hand-side range over which that shadow price holds (HiGHS
ranging; None = no limit on that side).  reduced_cost = how much the
variable's objective coefficient must improve (rise for max, fall for min)
before using it can pay.

Whole-number (MIP) models: returns []; report() adds a note.  Shadow prices are
not defined there and no fixed-integer approximation is offered.
"""
import highspy

_BIG = 1e29
MIP_NOTE = ("Shadow prices and reduced costs are not available for whole-number "
            "(integer) models; they only exist for continuous linear programs.")


def _amt(v, units):
    v = abs(v)
    if units:
        return "%s%s" % (units, format(v, ",.2f"))
    return _plain(v)


def _plain(v):
    s = format(v, ",.4f").rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _fin(v):
    return None if v is None or abs(v) >= _BIG else float(v)


def _range_text(a, b):
    if a is not None and b is not None:
        return "between %s and %s" % (_plain(a), _plain(b))
    if a is not None:
        return "at or above %s" % _plain(a)
    if b is not None:
        return "at or below %s" % _plain(b)
    return "at any value"


def sensitivity(m, objective_label="cost", units=None, top=5, tol=1e-9):
    if m.is_mip:
        return []
    h = m.h
    sol = h.getSolution()
    if not sol.dual_valid:
        return []
    lp = h.getLp()
    basis = h.getBasis()
    rlo, rup = list(lp.row_lower_), list(lp.row_upper_)
    rdual, rval = list(sol.row_dual), list(sol.row_value)
    try:
        st, rg = h.getRanging()
        ok = rg.valid
    except Exception:
        ok = False
    if ok:
        rdn, rupv = list(rg.row_bound_dn.value_), list(rg.row_bound_up.value_)
    up_word, dn_word = "raise", "lower"

    cons = []
    for name, c in m.cons.items():
        i = c.index
        s = m.sign.get(name, 1.0)
        d = s * rdual[i]
        if abs(d) <= tol * max(1.0, abs(m.objective())):
            continue
        lo, up = rlo[i], rup[i]
        if lo == up or up >= highspy.kHighsInf:
            bound = lo
        elif lo <= -highspy.kHighsInf:
            bound = up
        else:  # ranged row: the side it sits on
            bound = up if abs(rval[i] - up) <= abs(rval[i] - lo) else lo
        rhs = s * bound + 0.0
        a = b = None
        if ok:
            a, b = _fin(rdn[i]), _fin(rupv[i])
            if s < 0:
                a, b = (None if b is None else -b), (None if a is None else -a)
        a = None if a is None else a + 0.0
        b = None if b is None else b + 0.0
        eps = 1e-9 * max(1.0, abs(rhs))
        if b is None or b > rhs + eps:      # increasing stays in range
            sent = "One more unit of '%s' would %s %s by %s, valid while it stays %s (now %s)." % (
                name, up_word if d > 0 else dn_word, objective_label, _amt(d, units), _range_text(a, b), _plain(rhs))
        elif a is None or a < rhs - eps:    # at the top of its range: only decreasing is covered
            sent = "One unit less of '%s' would %s %s by %s, valid while it stays %s (now %s); more of it changes the rate." % (
                name, dn_word if d > 0 else up_word, objective_label, _amt(d, units), _range_text(a, b), _plain(rhs))
        else:
            sent = "'%s' is at a breakpoint (now %s): its shadow price of %s per unit changes as soon as it moves." % (
                name, _plain(rhs), _amt(d, units))
        cons.append({"kind": "constraint", "constraint": name, "shadow_price": d + 0.0, "rhs": rhs + 0.0,
                     "valid_from": a, "valid_to": b, "sentence": sent})
    cons.sort(key=lambda r: -abs(r["shadow_price"]))

    cdual, cval = list(sol.col_dual), list(sol.col_value)
    clo, cup = list(lp.col_lower_), list(lp.col_upper_)
    names = list(lp.col_names_) if len(lp.col_names_) == len(cdual) else [None] * len(cdual)
    cst = list(basis.col_status)
    mx = m.sense == "max"
    vars_ = []
    for j, rc in enumerate(cdual):
        if j in m.slacks or clo[j] != 0.0 or cup[j] <= clo[j] or abs(cval[j]) > 1e-9:
            continue
        if cst[j] == highspy.HighsBasisStatus.kBasic:
            continue
        need = -rc if mx else rc           # >0 means unattractive at zero
        if need <= tol * max(1.0, abs(m.objective())):
            continue
        lab = m.labels.get(j) or names[j] or ("column %d" % j)
        if mx:
            sent = "'%s' is not used; it would need to add %s more %s per unit to be worth using." % (lab, _amt(need, units), objective_label)
        else:
            sent = "'%s' is not used; its %s per unit would need to drop by %s to be worth using." % (lab, objective_label, _amt(need, units))
        vars_.append({"kind": "variable", "variable": lab, "reduced_cost": need + 0.0, "sentence": sent})
    vars_.sort(key=lambda r: -r["reduced_cost"])
    return cons[:top] + vars_[:top]


def report(m, reported_objective=None, objective_label="objective", units=None, top=5):
    """(entries, notes) for result(): notes are plain sentences for warnings."""
    if m.is_mip:
        return [], [MIP_NOTE]
    rows = sensitivity(m, objective_label, units, top)
    notes = []
    vals = list(m.h.getSolution().col_value)
    if any(vals[j] > 1e-7 for j in m.slacks):
        notes.append("Some limits had to be broken (elastic mode); the shadow prices reflect the overrun penalty, not the real economics.")
    o = m.objective()
    if reported_objective is not None and abs(reported_objective - o) > 1e-6 * max(1.0, abs(o)):
        notes.append("Shadow prices refer to the solver's objective (%s), which differs from the reported objective (%s), e.g. by penalty terms."
                     % (_plain(o), _plain(reported_objective)))
    return rows, notes
