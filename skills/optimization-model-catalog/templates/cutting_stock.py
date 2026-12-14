"""1-D cutting stock: cut stock bars/rolls of one length into pieces to meet
demand with the fewest bars. Column generation: HiGHS LP master over cutting
patterns + integer knapsack pricing (HiGHS MILP) for new patterns; then an
integer master over the generated patterns. The integer step is a heuristic
unless its bar count equals the rounded-up LP bound (then it is proven optimal).
solve(data) -> contract dict (see _highs.py); status "feasible" = good plan,
not proven optimal."""
import math, time
import _highs as H


def _f(v, what, missing, optional=False, default=None):
    if v is None or v == "":
        if not optional:
            missing.append(what)
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        missing.append(what + " (not a number: %r)" % (v,))
        return default


def _master(pats, P, D, integer, tl):
    m = H.Model(tl)
    x = [m.var("bars[pattern %d]" % (k + 1), integer=integer) for k in range(len(pats))]
    for n in P:
        m.con("demand[%s]" % n, H.qsum(p[n] * x[k] for k, p in enumerate(pats) if p.get(n)) >= D[n])
    st = m.solve(H.qsum(x), "min")
    return m, x, st


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    t0 = time.time()
    tl = float(min(float(opts.get("time_limit", 30)), 60.0))
    L = _f(data.get("stock_length"), "stock_length", missing)
    kerf = _f(data.get("kerf"), "kerf", missing, optional=True)
    pieces = data.get("pieces") or []
    if not pieces:
        return H.result("error", warnings=["Need pieces (name, length, demand) and stock_length."])
    P, D = {}, {}
    for p in pieces:
        n = p.get("name")
        P[n] = _f(p.get("length"), "length of '%s'" % n, missing)
        D[n] = _f(p.get("demand"), "demand of '%s'" % n, missing)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(P) != len(pieces):
        return H.result("error", warnings=["Piece names must be unique."])
    if kerf is None:
        kerf = 0.0
        assumptions.append({"text": "Saw/knife width (kerf) not given: taken as 0.", "affects_answer": True})
    else:
        assumptions.append({"text": "Kerf %g is charged once per piece (each piece = length + kerf), which is slightly conservative when the last piece ends exactly at the bar end." % kerf, "affects_answer": True})
    if L <= 0 or kerf < 0:
        return H.result("error", warnings=["stock_length must be positive and kerf non-negative."])
    for n in P:
        if P[n] <= 0 or D[n] < 0 or D[n] != int(D[n]):
            return H.result("error", warnings=["Piece '%s' needs a positive length and a whole, non-negative demand." % n])
        if P[n] + kerf > L + 1e-9:
            return H.result("infeasible", warnings=["Piece '%s' (%g + kerf %g) is longer than the stock (%g)." % (n, P[n], kerf, L)])
    P = {n: P[n] for n in P if D[n] > 0}
    if not P:
        return H.result("optimal", 0.0, {"patterns": [], "bars_used": 0}, warnings=warnings, assumptions=assumptions)
    assumptions.append({"text": "One stock length, unlimited stock; extra pieces beyond demand are allowed (reported as surplus); leftover offcuts are waste.", "affects_answer": True})
    U = {n: P[n] + kerf for n in P}
    # start: one homogeneous pattern per piece
    pats = [{n: int(min(D[n], math.floor(L / U[n] + 1e-9)))} for n in P]
    lp_obj, duals, iters = None, {}, 0
    while True:
        iters += 1
        left = tl - (time.time() - t0)
        m, x, st = _master(pats, P, D, False, max(left, 1.0))
        if st != "optimal":
            return H.result("error", warnings=["LP master did not solve (%s)." % st], assumptions=assumptions)
        lp_obj = m.objective()
        _, duals = m.binding_and_duals()
        pi = {n: duals.get("demand[%s]" % n, 0.0) for n in P}
        if time.time() - t0 > 0.5 * tl or iters > 1000:
            warnings.append("Pattern generation stopped early (time); the LP bound may be slightly off and the plan may not be optimal.")
            lp_obj = None
            break
        k = H.Model(max(tl - (time.time() - t0), 1.0))
        a = {n: k.var("a[%s]" % n, ub=min(D[n], math.floor(L / U[n] + 1e-9)), integer=True) for n in P}
        k.con("length", H.qsum(U[n] * a[n] for n in P) <= L)
        if k.solve(H.qsum(pi[n] * a[n] for n in P), "max") != "optimal":
            break
        if k.objective() <= 1 + 1e-9:
            break
        new = {n: int(round(k.value(a[n]))) for n in P if k.value(a[n]) > 0.5}
        if new in pats:
            break
        pats.append(new)
    bound = math.ceil(lp_obj - 1e-6) if lp_obj is not None else None
    m, x, st = _master(pats, P, D, True, max(tl - (time.time() - t0), 1.0))
    if st not in ("optimal", "time_limit"):
        return H.result(st, warnings=warnings, assumptions=assumptions)
    bars = int(round(m.objective()))
    used = []
    made = {n: 0 for n in P}
    for kk, p in enumerate(pats):
        c = int(round(m.value(x[kk])))
        if c:
            ln = sum(U[n] * q for n, q in p.items())
            used.append({"cut": p, "bars": c, "waste_per_bar": L - ln})
            for n, q in p.items():
                made[n] += q * c
    sol = {"patterns": used, "bars_used": bars, "lp_bound": bound,
           "surplus_pieces": {n: made[n] - D[n] for n in P if made[n] > D[n]},
           "waste_total": sum(u["waste_per_bar"] * u["bars"] for u in used),
           "piece_value_in_bars": {n: pi.get(n, 0.0) for n in P} if lp_obj is not None else {}}
    if bound is not None and bars == bound:
        status = "optimal"
    else:
        status = "feasible"
        warnings.append("Not proven optimal: %d bars used%s. The integer step only uses the patterns generated for the LP." % (bars, ", at least %d needed (LP bound)" % bound if bound else ""))
    return H.result(status, float(bars), sol, [], {}, warnings, assumptions)
