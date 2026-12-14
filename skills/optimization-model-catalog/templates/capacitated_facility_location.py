"""Capacitated facility location MILP: open sites (fixed cost, capacity), meet
every customer's demand from open sites, minimise fixed + per-unit shipping cost.
Multi-sourcing (a customer may be split) or single-sourcing (one site each).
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
    facs = data.get("facilities") or []
    custs = data.get("customers") or []
    cost = data.get("cost") or {}
    if not facs or not custs or not cost:
        return H.result("error", warnings=["Need facilities (name, fixed_cost, capacity), customers (name, demand) and cost[facility][customer] per unit."])
    F, CAP, D = {}, {}, {}
    for f in facs:
        n = f.get("name")
        fc, cp = _num(f.get("fixed_cost")), _num(f.get("capacity"))
        if fc in (None, "bad"):
            missing.append("fixed_cost of facility '%s'" % n)
        if cp in (None, "bad"):
            missing.append("capacity of facility '%s'" % n)
        F[n], CAP[n] = fc, cp
    for c in custs:
        n = c.get("name") if isinstance(c, dict) else c
        d = _num(c.get("demand")) if isinstance(c, dict) else None
        if d in (None, "bad"):
            missing.append("demand of customer '%s'" % n)
        D[n] = d
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(F) != len(facs) or len(D) != len(custs):
        return H.result("error", warnings=["Facility and customer names must be unique."])
    A, bad, n_forbid = {}, [], 0
    for f in F:
        row = cost.get(f) or {}
        for c in D:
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
        assumptions.append({"text": "%d facility-customer pairs have no cost: treated as NOT allowed." % n_forbid, "affects_answer": True})
    single = data.get("single_sourcing")
    if single is None:
        single = False
        assumptions.append({"text": "single_sourcing not given: a customer's demand MAY be split across several sites. Say if each customer must get everything from one site.", "affects_answer": True})
    single = bool(single)
    assumptions.append({"text": "cost[facility][customer] is per unit shipped; total serving cost = cost x units.", "affects_answer": True})
    must_open = set(data.get("must_open") or [])
    must_close = set(data.get("must_close") or [])
    unk = [s for s in must_open | must_close if s not in F]
    if unk:
        return H.result("error", warnings=["must_open/must_close name unknown facilities: " + ", ".join(map(str, unk))])
    if must_open & must_close:
        return H.result("error", warnings=["A facility is in both must_open and must_close."])
    elastic = bool(data.get("elastic", False))
    usable = [f for f in F if f not in must_close]
    if sum(CAP[f] for f in usable) < sum(D.values()) - 1e-9:
        warnings.append("Total capacity of sites that may open (%.6g) is below total demand (%.6g): infeasible unless elastic." % (sum(CAP[f] for f in usable), sum(D.values())))
    orphans = [c for c in D if not any((f, c) in A for f in usable)]
    if single:
        orphans += [c for c in D if c not in orphans and not any((f, c) in A and CAP[f] >= D[c] for f in usable)]
    if orphans and not elastic:
        return H.result("error", warnings=["No allowed site can serve (or, single-sourcing, has capacity for) customer(s): " + ", ".join(map(str, orphans)) + ". Fix the data or set elastic: true."])
    if any(v < 0 for v in list(F.values()) + list(CAP.values()) + list(D.values()) + list(A.values())):
        warnings.append("Some numbers are negative.")
    pen = None
    if elastic:
        pen = _num(data.get("penalty"))
        if pen in (None, "bad"):
            big = max([abs(v) for v in F.values()] + [abs(v) for v in A.values()] + [1.0])
            pen = 1000.0 * big
            assumptions.append({"text": "Elastic: each unit of unmet demand costs %g (1000 x largest fixed or unit cost)." % pen, "affects_answer": True})
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    y = {f: m.var("open[%s]" % f, lb=1.0 if f in must_open else 0.0, ub=0.0 if f in must_close else 1.0, integer=True) for f in F}
    x = {k: m.var("frac[%s -> %s]" % k, ub=1.0, integer=single) for k in A}
    u = {}
    obj = H.qsum(F[f] * y[f] for f in F) + H.qsum(D[c] * A[f, c] * x[f, c] for (f, c) in A)
    for c in D:
        terms = [x[f, c] for f in F if (f, c) in A]
        e = H.qsum(terms) if terms else 0
        if elastic:
            u[c] = m.var("unmet[%s]" % c, ub=1.0)
            e = e + u[c]
            obj = obj + pen * D[c] * u[c]
        m.con("demand[%s]" % c, e == 1)
    for f in F:
        terms = [D[c] * x[f, c] for c in D if (f, c) in A]
        if terms:
            m.con("capacity[%s]" % f, H.qsum(terms) - CAP[f] * y[f] <= 0)
    for (f, c) in A:
        m.con("link[%s -> %s]" % (f, c), x[f, c] - y[f] <= 0)
    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions)
    opened = [f for f in F if m.value(y[f]) > 0.5]
    ship = {"%s -> %s" % (f, c): D[c] * m.value(x[f, c]) for (f, c) in A if m.value(x[f, c]) > 1e-7}
    used = {f: sum(D[c] * m.value(x[f, c]) for c in D if (f, c) in A) for f in opened}
    sol = {"open": opened, "ship": ship, "capacity_used": used,
           "fixed_cost": sum(F[f] for f in opened),
           "shipping_cost": sum(D[c] * A[f, c] * m.value(x[f, c]) for (f, c) in A)}
    if elastic:
        um = {c: D[c] * m.value(u[c]) for c in D if m.value(u[c]) > 1e-7}
        if um:
            sol["unmet_demand"] = um
            warnings.append("Not all demand met; short: " + ", ".join("%s %.6g" % kv for kv in um.items()) + ".")
    if status == "time_limit":
        warnings.append("Time limit reached: best plan found, not proven optimal.")
    # computed here, not with m.binding_and_duals(): that walks every link row
    binding = ["capacity[%s]" % f for f in opened if used[f] >= CAP[f] - 1e-6 * max(1.0, CAP[f])]
    return H.result(status, m.objective(), sol, binding, {}, warnings, assumptions)
