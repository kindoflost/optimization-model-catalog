"""Small travelling salesman (MILP, Miller-Tucker-Zemlin): visit every node once
at least total distance/time/cost, as a closed tour or an open path. For real
road trips with stops, vehicles or time windows use the Fleet Route Optimizer.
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
    warnings, assumptions = [], []
    opts = data.get("options", {}) or {}
    nodes = [n.get("name") if isinstance(n, dict) else n for n in (data.get("nodes") or [])]
    dist = data.get("distance")
    if not nodes or dist is None:
        return H.result("error", warnings=["Need nodes (names) and distance: a matrix in node order or {from: {to: value}}."])
    if len(set(nodes)) != len(nodes):
        return H.result("error", warnings=["Node names must be unique."])
    n = len(nodes)
    if n < 2:
        return H.result("error", warnings=["Need at least 2 nodes."])
    D, bad = {}, []
    if isinstance(dist, list):
        if len(dist) != n or any(not isinstance(r, list) or len(r) != n for r in dist):
            return H.result("error", warnings=["distance matrix must be %d x %d (node order)." % (n, n)])
        for i, a in enumerate(nodes):
            for j, b in enumerate(nodes):
                if i != j:
                    v = _num(dist[i][j])
                    if v == "bad":
                        bad.append("%s->%s" % (a, b))
                    elif v is not None:
                        D[a, b] = v
    else:
        for a, row in dist.items():
            if a not in nodes:
                bad.append("unknown node '%s'" % a)
                continue
            for b, v in (row or {}).items():
                if b not in nodes:
                    bad.append("unknown node '%s'" % b)
                    continue
                if a != b:
                    v = _num(v)
                    if v == "bad":
                        bad.append("%s->%s" % (a, b))
                    elif v is not None:
                        D[a, b] = v
    if bad:
        return H.result("error", warnings=["Invalid distance entries: " + ", ".join(bad)])
    mirrored = 0
    for (a, b) in list(D):
        if (b, a) not in D:
            D[b, a] = D[a, b]
            mirrored += 1
    if mirrored:
        assumptions.append({"text": "%d legs were given in one direction only: taken as the same both ways." % mirrored, "affects_answer": True})
    if any(v < 0 for v in D.values()):
        warnings.append("Negative distances found: check the data.")
    start = data.get("start")
    if start is None:
        start = nodes[0]
        assumptions.append({"text": "Start not given: tour starts at the first node, '%s' (does not change a closed tour's length)." % start, "affects_answer": False})
    if start not in nodes:
        return H.result("error", warnings=["start '%s' is not a node." % start])
    ret = data.get("return_to_start")
    if ret is None:
        ret = True
        assumptions.append({"text": "Closed tour: comes back to '%s' at the end (set return_to_start: false for a one-way path)." % start, "affects_answer": True})
    ret = bool(ret)
    end = data.get("end")
    if end is not None and end not in nodes:
        return H.result("error", warnings=["end '%s' is not a node." % end])
    elastic = bool(data.get("elastic", False))
    real = dict(D)
    pen_arcs = set()
    if elastic:
        big = 1000.0 * max([abs(v) for v in D.values()] + [1.0])
        for a in nodes:
            for b in nodes:
                if a != b and (a, b) not in D:
                    D[a, b] = big
                    pen_arcs.add((a, b))
        if pen_arcs:
            assumptions.append({"text": "Elastic: missing legs allowed at %g each (1000 x longest leg)." % big, "affects_answer": True})
    missing = n * (n - 1) - len(real)
    if missing and not elastic:
        assumptions.append({"text": "%d legs have no distance: treated as NOT allowed." % missing, "affects_answer": True})
    # open path: zero-cost return arcs to start (only from end if given)
    A = dict(D)
    if not ret:
        for a in nodes:
            if a != start and (end is None or a == end):
                A[a, start] = 0.0
            elif a != start and (a, start) in A:
                del A[a, start]
    if n > 40:
        warnings.append("%d nodes: MTZ may not prove optimality within the time limit; for routes use the Fleet Route Optimizer." % n)
    for v in nodes:
        if not any((v, w) in A for w in nodes) or not any((w, v) in A for w in nodes):
            return H.result("infeasible", warnings=["Node '%s' has no allowed leg in or out. Add distances or use elastic: true." % v], assumptions=assumptions)
    if n == 2:
        a, b = start, [v for v in nodes if v != start][0]
        tot = real.get((a, b), D.get((a, b), 0)) + (real.get((b, a), D.get((b, a), 0)) if ret else 0)
        tour = [a, b] + ([a] if ret else [])
        return H.result("optimal", tot, {"tour": tour, "legs": [[tour[i], tour[i + 1], D[tour[i], tour[i + 1]]] for i in range(len(tour) - 1)]}, [], {}, warnings, assumptions)
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-6))
    x = {k: m.var("x[%s->%s]" % k, binary=True) for k in A}
    for v in nodes:
        m.con("out[%s]" % v, H.qsum(x[v, w] for w in nodes if (v, w) in A) == 1)
        m.con("in[%s]" % v, H.qsum(x[w, v] for w in nodes if (w, v) in A) == 1)
    u = {v: m.var("order[%s]" % v, lb=1.0, ub=n - 1.0) for v in nodes if v != start}
    for (a, b) in A:
        if a != start and b != start:
            m.con("mtz[%s->%s]" % (a, b), u[a] - u[b] + (n - 1) * x[a, b] <= n - 2)
    for (a, b) in A:
        if (b, a) in A and a < b:
            m.con("no2cycle[%s,%s]" % (a, b), x[a, b] + x[b, a] <= 1)
    status = m.solve(H.qsum(A[k] * x[k] for k in A), "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    nxt = {a: b for (a, b) in A if m.value(x[a, b]) > 0.5}
    tour = [start]
    while len(tour) < n:
        tour.append(nxt[tour[-1]])
    if ret:
        tour.append(start)
    legs = [[tour[i], tour[i + 1], D[tour[i], tour[i + 1]]] for i in range(len(tour) - 1)]
    sol = {"tour": tour, "legs": legs}
    used_pen = [[a, b] for a, b, _ in legs if (a, b) in pen_arcs]
    if used_pen:
        sol["missing_legs_used"] = used_pen
        warnings.append("Elastic: used %d leg(s) with no distance: %s." % (len(used_pen), ", ".join("%s->%s" % tuple(p) for p in used_pen)))
    total = sum(l[2] for l in legs if (l[0], l[1]) not in pen_arcs)
    if status == "time_limit":
        warnings.append("Time limit reached: best tour found, not proven shortest.")
    return H.result(status, total, sol, [], {}, warnings, assumptions)
