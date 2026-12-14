"""p-median MILP: choose exactly p sites, assign each customer to one open
site, minimise total demand-weighted distance (or travel time / cost).
solve(data) -> contract dict (see _highs.py)."""
import _highs as H


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return "bad"


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    sites = data.get("sites") or []
    custs = data.get("customers") or []
    dist = data.get("distance") or {}
    p = _num(data.get("p"))
    if not sites or not custs or not dist:
        return H.result("error", warnings=["Need sites (names), customers (name, weight), distance[site][customer] and p (how many sites to open)."])
    if p in (None, "bad"):
        return H.result("error", warnings=["Missing input: p (how many sites to open)."])
    if p != int(p) or p < 1 or p > len(sites):
        return H.result("error", warnings=["p must be a whole number between 1 and the number of sites (%d); got %r." % (len(sites), data.get("p"))])
    p = int(p)
    S = [s.get("name") if isinstance(s, dict) else s for s in sites]
    W, no_w = {}, []
    for c in custs:
        n = c.get("name") if isinstance(c, dict) else c
        w = _num(c.get("weight", c.get("demand"))) if isinstance(c, dict) else None
        if w == "bad":
            missing.append("weight of customer '%s'" % n)
        if w is None:
            w = 1.0
            no_w.append(n)
        W[n] = w
    if missing:
        return H.result("error", warnings=["Invalid input: " + "; ".join(missing)])
    if len(set(S)) != len(S) or len(W) != len(custs):
        return H.result("error", warnings=["Site and customer names must be unique."])
    if no_w:
        assumptions.append({"text": "Weight (demand / population) not given for %d customer(s): each counts as 1." % len(no_w), "affects_answer": True})
    A, bad, n_forbid = {}, [], 0
    for s in S:
        row = dist.get(s) or {}
        for c in W:
            v = _num(row.get(c))
            if v == "bad":
                bad.append("distance[%s][%s]" % (s, c))
            elif v is None:
                n_forbid += 1
            else:
                A[s, c] = v
    if bad:
        return H.result("error", warnings=["Distance is not a number: " + ", ".join(bad)])
    if n_forbid:
        assumptions.append({"text": "%d site-customer pairs have no distance: treated as NOT allowed." % n_forbid, "affects_answer": True})
    fixed = set(data.get("must_open") or [])
    if any(s not in S for s in fixed):
        return H.result("error", warnings=["must_open names unknown sites."])
    if len(fixed) > p:
        return H.result("error", warnings=["must_open has %d sites but p = %d." % (len(fixed), p)])
    orph = [c for c in W if not any((s, c) in A for s in S)]
    if orph:
        return H.result("error", warnings=["No site has a distance to: " + ", ".join(map(str, orph))])
    if any(v < 0 for v in list(A.values()) + list(W.values())):
        warnings.append("Some distances or weights are negative.")
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    y = {s: m.var("open[%s]" % s, lb=1.0 if s in fixed else 0.0, ub=1.0, integer=True) for s in S}
    x = {k: m.var("assign[%s -> %s]" % (k[1], k[0]), ub=1.0) for k in A}
    m.con("p", H.qsum(y.values()) == p)
    for c in W:
        m.con("assign[%s]" % c, H.qsum(x[s, c] for s in S if (s, c) in A) == 1)
    for (s, c) in A:
        m.con("link[%s -> %s]" % (c, s), x[s, c] - y[s] <= 0)
    status = m.solve(H.qsum(W[c] * A[s, c] * x[s, c] for (s, c) in A), "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions)
    opened = [s for s in S if m.value(y[s]) > 0.5]
    assign = {}
    for c in W:
        best = max((s for s in S if (s, c) in A), key=lambda s: m.value(x[s, c]))
        assign[c] = best
    d = [A[assign[c], c] for c in W]
    tw = sum(W.values())
    sol = {"open": opened, "assign": assign,
           "average_distance": (sum(W[c] * A[assign[c], c] for c in W) / tw) if tw else None,
           "max_distance": max(d)}
    if status == "time_limit":
        warnings.append("Time limit reached: best plan found, not proven optimal.")
    return H.result(status, m.objective(), sol, [], {}, warnings, assumptions)
