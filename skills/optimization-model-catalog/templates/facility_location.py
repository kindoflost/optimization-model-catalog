"""Uncapacitated facility location MILP (strong formulation x_ij <= y_i):
open sites with a fixed cost, serve every customer from an open site, minimise
fixed + serving cost. solve(data) -> contract dict (see _highs.py)."""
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
    facs = data.get("facilities") or []
    custs = data.get("customers") or []
    cost = data.get("cost") or {}
    if not facs or not custs or not cost:
        return H.result("error", warnings=["Need facilities (name, fixed_cost), customers (name, demand) and cost[facility][customer]."])
    F, C = {}, {}
    for f in facs:
        n = f.get("name")
        fc = _num(f.get("fixed_cost"))
        if fc is None or fc == "bad":
            missing.append("fixed_cost of facility '%s'" % n)
        F[n] = fc
    no_dem = []
    for c in custs:
        if not isinstance(c, dict):
            c = {"name": c}
        n = c.get("name")
        d = _num(c.get("demand"))
        if d == "bad":
            missing.append("demand of customer '%s' (not a number)" % n)
        if d is None:
            d = 1.0
            no_dem.append(n)
        C[n] = d
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(F) != len(facs) or len(C) != len(custs):
        return H.result("error", warnings=["Facility and customer names must be unique."])
    if no_dem:
        if len(no_dem) == len(C):
            assumptions.append({"text": "No demands given: each cost[facility][customer] is taken as the TOTAL cost of serving that customer from that facility.", "affects_answer": True})
        else:
            assumptions.append({"text": "Demand not given for %s: taken as 1 (cost then = total cost of serving it)." % ", ".join(map(str, no_dem)), "affects_answer": True})
    A, bad, n_forbid = {}, [], 0
    for f in F:
        row = cost.get(f) or {}
        for c in C:
            v = _num(row.get(c))
            if v == "bad":
                bad.append("cost[%s][%s]" % (f, c))
            elif v is None:
                n_forbid += 1
            else:
                A[f, c] = v
    if bad:
        return H.result("error", warnings=["Cost is not a number: " + ", ".join(bad)])
    if n_forbid:
        assumptions.append({"text": "%d facility-customer pairs have no cost: treated as NOT allowed (that facility cannot serve that customer)." % n_forbid, "affects_answer": True})
    must_open = set(data.get("must_open") or [])
    must_close = set(data.get("must_close") or [])
    unk = [s for s in must_open | must_close if s not in F]
    if unk:
        return H.result("error", warnings=["must_open/must_close name unknown facilities: " + ", ".join(map(str, unk))])
    if must_open & must_close:
        return H.result("error", warnings=["A facility is in both must_open and must_close: " + ", ".join(must_open & must_close)])
    elastic = bool(data.get("elastic", False))
    orphans = [c for c in C if not any((f, c) in A and f not in must_close for f in F)]
    if orphans and not elastic:
        return H.result("error", warnings=["No allowed (open-able) facility can serve: " + ", ".join(map(str, orphans)) + ". Add a cost for at least one facility, or set elastic: true to leave them unserved."])
    if any(v < 0 for v in F.values()) or any(v < 0 for v in A.values()) or any(v < 0 for v in C.values()):
        warnings.append("Some fixed costs, costs or demands are negative.")
    pen = None
    if elastic:
        pen = _num(data.get("penalty"))
        if pen is None or pen == "bad":
            big = max([abs(v) for v in F.values()] + [abs(v) * C[c] for (f, c), v in A.items()] + [1.0])
            pen = 1000.0 * big
            assumptions.append({"text": "Elastic: leaving a customer unserved costs %g (1000 x largest fixed or serving cost)." % pen, "affects_answer": True})
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    y = {f: m.var("open[%s]" % f, lb=1.0 if f in must_open else 0.0, ub=0.0 if f in must_close else 1.0, integer=True) for f in F}
    x = {k: m.var("serve[%s -> %s]" % k, ub=1.0) for k in A}
    u = {}
    obj = H.qsum(F[f] * y[f] for f in F) + H.qsum(C[c] * A[f, c] * x[f, c] for (f, c) in A)
    for c in C:
        terms = [x[f, c] for f in F if (f, c) in A]
        e = H.qsum(terms) if terms else 0
        if elastic:
            u[c] = m.var("unserved[%s]" % c, ub=1.0)
            e = e + u[c]
            obj = obj + pen * C[c] * u[c]
        m.con("serve[%s]" % c, e == 1)
    for (f, c) in A:
        m.con("link[%s -> %s]" % (f, c), x[f, c] - y[f] <= 0)
    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    opened = [f for f in F if m.value(y[f]) > 0.5]
    assign, split = {}, {}
    for (f, c) in A:
        v = m.value(x[f, c])
        if v > 1e-6:
            split.setdefault(c, {})[f] = v
    for c, d in split.items():
        assign[c] = max(d, key=d.get) if len(d) > 1 else next(iter(d))
        if len(d) > 1:
            warnings.append("Customer '%s' is split between equal-cost sites %s; any one of them is optimal." % (c, ", ".join(d)))
    fixed = sum(F[f] for f in opened)
    sol = {"open": opened, "assign": assign,
           "fixed_cost": fixed, "serving_cost": sum(C[c] * A[f, c] * v for c, d in split.items() for f, v in d.items())}
    if elastic:
        un = [c for c in C if m.value(u[c]) > 1e-6]
        if un:
            sol["unserved"] = un
            warnings.append("Unserved customers: " + ", ".join(map(str, un)) + ".")
    if status == "time_limit":
        warnings.append("Time limit reached: best plan found, not proven optimal.")
    return H.result(status, m.objective(), sol, [], {}, warnings, assumptions)
