"""Seating / table assignment with affinities (MILP): seat every guest at one
table within capacity; maximise the total affinity score of pairs seated at the
same table (positive = want together, negative = keep apart); hard or elastic
together/apart rules and fixed seats. solve(data) -> contract dict (_highs.py)."""
import _highs as H


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return "bad"


def _pairs(raw):
    """Accept [a, b, score] lists or {"a":..,"b":..,"score":..} dicts."""
    out = []
    for p in raw or []:
        if isinstance(p, dict):
            out.append((p.get("a"), p.get("b"), p.get("score")))
        elif isinstance(p, (list, tuple)) and len(p) == 3:
            out.append(tuple(p))
        else:
            out.append((None, None, None))
    return out


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    guests = [g.get("name") if isinstance(g, dict) else g for g in (data.get("guests") or [])]
    tables = data.get("tables") or []
    if not guests or not tables:
        return H.result("error", warnings=["Need guests (names) and tables (name, capacity)."])
    if len(set(guests)) != len(guests):
        return H.result("error", warnings=["Guest names must be unique."])
    CAP, MIN = {}, {}
    for t in tables:
        n = t.get("name")
        c = _num(t.get("capacity"))
        if c in (None, "bad"):
            missing.append("capacity of table '%s'" % n)
            continue
        CAP[n] = int(c)
        mn = _num(t.get("min"))
        MIN[n] = 0 if mn in (None, "bad") else int(mn)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(CAP) != len(tables):
        return H.result("error", warnings=["Table names must be unique."])
    G = set(guests)
    if len(guests) > sum(CAP.values()):
        return H.result("infeasible", warnings=["%d guests but only %d seats: add %d seats or a table." % (len(guests), sum(CAP.values()), len(guests) - sum(CAP.values()))], assumptions=assumptions)
    if sum(MIN.values()) > len(guests):
        return H.result("infeasible", warnings=["Table minimums add up to %d but there are only %d guests." % (sum(MIN.values()), len(guests))], assumptions=assumptions)
    aff, bad = {}, []
    for a, b, s in _pairs(data.get("affinity")):
        v = _num(s)
        if a not in G or b not in G or a == b:
            bad.append("affinity pair (%s, %s): unknown or repeated guest" % (a, b))
            continue
        if v in (None, "bad"):
            bad.append("affinity score for (%s, %s)" % (a, b))
            continue
        k = tuple(sorted((a, b)))
        aff[k] = aff.get(k, 0.0) + v
    together = [list(g) for g in (data.get("together") or [])]
    apart = [list(g) for g in (data.get("apart") or [])]
    fixed = data.get("fixed") or {}
    for grp in together + apart:
        for g in grp:
            if g not in G:
                bad.append("rule names unknown guest '%s'" % g)
    for g, t in fixed.items():
        if g not in G or t not in CAP:
            bad.append("fixed seat %s -> %s: unknown guest or table" % (g, t))
    if bad:
        return H.result("error", warnings=["Invalid input: " + "; ".join(bad)])
    if not aff:
        warnings.append("No affinity scores given: any seating that meets the rules is equally good.")
    assumptions.append({"text": "Pairs with no affinity score are neutral (0); scores of a pair add up if listed twice; only same-table matters (not who sits next to whom).", "affects_answer": False})
    for grp in together:
        if len(grp) > max(CAP.values()):
            warnings.append("Together group %s is larger than the biggest table." % grp)
    elastic = bool(data.get("elastic", False))
    pen = None
    if elastic and (together or apart):
        pen = _num(data.get("penalty"))
        if pen in (None, "bad"):
            pen = 1000.0 * max([abs(v) for v in aff.values()] + [1.0])
            assumptions.append({"text": "Elastic: each broken together/apart rule costs %g (1000 x largest score)." % pen, "affects_answer": True})

    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    T = list(CAP)
    x = {(g, t): m.var("x[%s@%s]" % (g, t), binary=True) for g in guests for t in T}
    for g in guests:
        m.con("seat[%s]" % g, H.qsum(x[g, t] for t in T) == 1)
    for t in T:
        m.con("capacity[%s]" % t, H.qsum(x[g, t] for g in guests) <= CAP[t])
        if MIN[t]:
            m.con("min[%s]" % t, H.qsum(x[g, t] for g in guests) >= MIN[t])
    for g, t in fixed.items():
        m.con("fixed[%s]" % g, x[g, t] == 1)
    # symmetry: identical tables and nothing fixed -> first guest at first table
    if not fixed and len(set((CAP[t], MIN[t]) for t in T)) == 1:
        m.con("symmetry", x[guests[0], T[0]] == 1)
    obj = 0
    terms = []
    same = {}
    for (a, b), s in aff.items():
        if s > 0:
            ys = []
            for t in T:
                y = m.var("y[%s,%s@%s]" % (a, b, t), ub=1.0)
                m.con("ya[%s,%s@%s]" % (a, b, t), y <= x[a, t])
                m.con("yb[%s,%s@%s]" % (a, b, t), y <= x[b, t])
                ys.append(y)
            terms.append(s * H.qsum(ys))
        elif s < 0:
            z = m.var("z[%s,%s]" % (a, b), ub=1.0)
            for t in T:
                m.con("z[%s,%s@%s]" % (a, b, t), z >= x[a, t] + x[b, t] - 1)
            terms.append(s * z)
    broken = []
    sgn_pen = []
    for i, grp in enumerate(together):
        for a, b in zip(grp, grp[1:]):
            d = m.var("broken_together[%s,%s]" % (a, b), ub=1.0) if pen else None
            for t in T:
                if d is None:
                    m.con("together[%s,%s@%s]" % (a, b, t), x[a, t] - x[b, t] == 0)
                else:
                    m.con("together+[%s,%s@%s]" % (a, b, t), x[a, t] - x[b, t] <= d)
                    m.con("together-[%s,%s@%s]" % (a, b, t), x[b, t] - x[a, t] <= d)
            if d is not None:
                broken.append(("together", a, b, d))
                sgn_pen.append(pen * d)
    for grp in apart:
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                a, b = grp[i], grp[j]
                d = m.var("broken_apart[%s,%s]" % (a, b), ub=1.0) if pen else None
                for t in T:
                    m.con("apart[%s,%s@%s]" % (a, b, t), x[a, t] + x[b, t] <= (1 + d if d is not None else 1))
                if d is not None:
                    broken.append(("apart", a, b, d))
                    sgn_pen.append(pen * d)
    obj = H.qsum(terms) if terms else 0
    if sgn_pen:
        obj = obj - H.qsum(sgn_pen)
    if isinstance(obj, (int, float)):
        obj = 0 * x[guests[0], T[0]]
    status = m.solve(obj, "max")
    if status not in ("optimal", "time_limit"):
        if status == "infeasible":
            warnings.append("Rules conflict (together/apart/fixed/table sizes). Rerun with elastic: true to see which rule has to give.")
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    at = {g: t for (g, t) in x if m.value(x[g, t]) > 0.5}
    seat = {t: [g for g in guests if at[g] == t] for t in T}
    score = sum(s for (a, b), s in aff.items() if at[a] == at[b])
    sol = {"tables": seat,
           "seat_of": at,
           "happy_pairs": [[a, b, s] for (a, b), s in aff.items() if s > 0 and at[a] == at[b]],
           "unhappy_pairs": [[a, b, s] for (a, b), s in aff.items() if s < 0 and at[a] == at[b]],
           "missed_pairs": [[a, b, s] for (a, b), s in aff.items() if s > 0 and at[a] != at[b]],
           "affinity_score": score}
    if pen:
        br = [[k, a, b] for k, a, b, d in broken if m.value(d) > 0.5]
        sol["broken_rules"] = br
        if br:
            warnings.append("Elastic: broke %d rule(s): %s." % (len(br), "; ".join("%s %s-%s" % tuple(r) for r in br)))
    if status == "time_limit":
        warnings.append("Time limit reached: best seating found, not proven optimal.")
    binding = [t for t in m.binding_and_duals()[0] if t.startswith("capacity")]
    return H.result(status, score, sol, binding, {}, warnings, assumptions, model=m, options=opts)
