"""Capacitated facility location MILP: open sites (fixed cost, capacity), meet
every customer's demand from open sites, minimise fixed + per-unit shipping cost.
Multi-sourcing (a customer may be split) or single-sourcing (one site each).
solve(data) -> contract dict (see _highs.py)."""
import highspy
import _highs as H


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return "bad"


def _greedy(F, CAP, D, A, usable, must_open, start=None):
    """Single-sourcing greedy plan (also valid for split): open cheap sites until
    capacity covers demand, give big customers first to their cheapest open site
    with room, open more if stuck, then try closing each site. None if stuck."""
    custs = {c: sorted((A[f, c], f) for f in usable if (f, c) in A) for c in D}
    mean = {f: sum(A[f, c] for c in D if (f, c) in A) / max(1, sum(1 for c in D if (f, c) in A)) for f in usable}
    order = sorted(usable, key=lambda f: (f not in must_open, F[f] / max(CAP[f], 1e-9) + mean[f]))
    tot, opened = sum(D.values()), set(f for f in usable if f in must_open)
    if start:
        opened |= set(start)
        order = sorted(start, key=lambda f: order.index(f)) + [f for f in order if f not in start]
    for f in order:
        if sum(CAP[g] for g in opened) >= tot:
            break
        opened.add(f)

    def assign(op):
        res, give = {f: CAP[f] for f in op}, {}
        for c in sorted(D, key=lambda c: -D[c]):
            for _, f in custs[c]:
                if f in op and res[f] >= D[c] - 1e-9:
                    res[f] -= D[c]
                    give[c] = f
                    break
            else:
                return None
        return give

    def cost(op, give):
        return sum(F[f] for f in op) + sum(D[c] * A[give[c], c] for c in give)

    give = assign(opened)
    while give is None:
        rest = [f for f in order if f not in opened]
        if not rest:
            return None
        opened.add(rest[0])
        give = assign(opened)
    best = cost(opened, give)
    for f in sorted(opened, key=lambda f: -F[f]):
        if f in must_open:
            continue
        trial = opened - {f}
        g2 = assign(trial)
        if g2 is not None and cost(trial, g2) < best - 1e-9:
            opened, give, best = trial, g2, cost(trial, g2)
    # local search: move a customer to a cheaper open site with room, or swap
    # two customers between sites, while it lowers cost (bounded passes)
    res = {f: CAP[f] for f in opened}
    for c, f in give.items():
        res[f] -= D[c]
    cl = list(give)
    for _ in range(3):
        better = False
        for c in cl:
            f = give[c]
            for v, g in custs[c]:
                if v >= A[f, c] - 1e-12:
                    break
                if g in opened and res[g] >= D[c] - 1e-9:
                    res[g] -= D[c]; res[f] += D[c]; give[c] = g; better = True
                    break
        for i, c1 in enumerate(cl):
            for c2 in cl[i + 1:]:
                f1, f2 = give[c1], give[c2]
                if f1 == f2 or (f2, c1) not in A or (f1, c2) not in A:
                    continue
                gain = D[c1] * (A[f1, c1] - A[f2, c1]) + D[c2] * (A[f2, c2] - A[f1, c2])
                if gain > 1e-9 and res[f2] + D[c2] >= D[c1] - 1e-9 and res[f1] + D[c1] >= D[c2] - 1e-9:
                    res[f1] += D[c1] - D[c2]; res[f2] += D[c2] - D[c1]
                    give[c1], give[c2] = f2, f1
                    better = True
        if not better:
            break
    return opened, give, cost(opened, give)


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
    # variables start continuous: LP rounds below add only the useful link rows,
    # then integrality is switched on for the MIP
    y = {f: m.var("open[%s]" % f, lb=1.0 if f in must_open else 0.0, ub=0.0 if f in must_close else 1.0) for f in F}
    x = {k: m.var("frac[%s -> %s]" % k, ub=1.0 if CAP[k[0]] >= D[k[1]] or not single else 0.0) for k in A}
    m.is_mip = True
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
    # Links x[f,c] <= open[f] are only cuts here (capacity already forces a site
    # open when it ships), but they make the LP bound strong. Adding all of them
    # makes the LP huge, so add the violated ones over a few LP rounds.
    import time as _t
    t0, tl = _t.time(), float(min(float(opts.get("time_limit", 30)), 60.0))
    linked = set()
    m.h.setOptionValue("time_limit", tl)
    m.h.minimize(obj)
    for _ in range(25):
        if m.h.getModelStatus() != highspy.HighsModelStatus.kOptimal or _t.time() - t0 > 0.4 * tl:
            break
        cv = list(m.h.getSolution().col_value)
        viol = [k for k in A if k not in linked and cv[x[k].index] > cv[y[k[0]].index] + 1e-6]
        if not viol:
            break
        for k in viol:
            m.con("link[%s -> %s]" % k, x[k] - y[k[0]] <= 0)
            linked.add(k)
        m.h.run()
    # Starting plans: plain greedy, and the LP's fractional sites rounded up at
    # a few thresholds (split: exact shipping LP on those sites; single:
    # greedy on them). The cheapest becomes HiGHS's starting solution.
    starts = []
    can_start = sum(CAP[f] for f in usable) >= sum(D.values()) - 1e-9
    if can_start:
        g = _greedy(F, CAP, D, A, usable, must_open)
        if g:
            starts.append((g[2], "greedy", g))
    if can_start and m.h.getModelStatus() == highspy.HighsModelStatus.kOptimal and _t.time() - t0 < 0.5 * tl:
        cv = list(m.h.getSolution().col_value)
        tried = set()
        for th in (0.5, 0.25, 1e-6):
            S = frozenset(f for f in usable if cv[y[f].index] >= th or f in must_open)
            if S in tried or sum(CAP[f] for f in S) < sum(D.values()) - 1e-9:
                continue
            tried.add(S)
            if single:
                g = _greedy(F, CAP, D, A, list(S), must_open, start=S)
                if g:
                    starts.append((g[2], "lp", g))
                continue
            for f in F:
                v = 1.0 if f in S else 0.0
                m.h.changeColBounds(y[f].index, v, v)
            m.h.run()
            if m.h.getModelStatus() == highspy.HighsModelStatus.kOptimal:
                starts.append((m.h.getInfo().objective_function_value, "lp", list(m.h.getSolution().col_value)))
            for f in F:
                m.h.changeColBounds(y[f].index, 1.0 if f in must_open else 0.0, 0.0 if f in must_close else 1.0)
            if _t.time() - t0 > 0.5 * tl:
                break
    for f in F:
        m.h.changeColIntegrality(y[f].index, highspy.HighsVarType.kInteger)
    if single:
        for k in A:
            m.h.changeColIntegrality(x[k].index, highspy.HighsVarType.kInteger)
    m.h.setOptionValue("time_limit", max(1.0, tl - (_t.time() - t0)))
    if starts:  # warm start: HiGHS begins from the cheapest starting plan
        best = min(starts, key=lambda t: t[0])
        if isinstance(best[2], list):
            cols = best[2]
        else:
            opened0, give0, _ = best[2]
            cols = [0.0] * m.h.getNumCol()
            for f in opened0:
                cols[y[f].index] = 1.0
            for c, f in give0.items():
                cols[x[f, c].index] = 1.0
        ws = highspy.HighsSolution()
        ws.col_value = cols
        m.h.setSolution(ws)
    # run directly: m.solve() would re-set the objective, which drops the
    # starting solution (objective already set by the LP rounds above)
    m._cols = None
    m.h.run()
    status = H._STATUS.get(m.h.modelStatusToString(m.h.getModelStatus()), "error")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    if abs(m.objective()) == float("inf"):
        return H.result("time_limit", warnings=warnings + ["Time limit reached before any plan was found; raise time_limit or shrink the problem."], assumptions=assumptions)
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
    return H.result(status, m.objective(), sol, binding, {}, warnings, assumptions, model=m, options=opts)
