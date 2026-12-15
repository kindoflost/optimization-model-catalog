"""Single-pair shortest path as an LP on a directed graph with non-negative costs."""
import math
import _highs as H


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _err(msg):
    return H.result("error", warnings=[msg])


def solve(data: dict) -> dict:
    opts = data.get("options") or {}
    elastic = bool(data.get("elastic", False))
    warnings, assumptions = [], []
    s, t = data.get("source"), data.get("target")
    arcs_in = data.get("arcs")
    if s is None or t is None:
        return _err("Missing 'source' and/or 'target'.")
    s, t = str(s), str(t)
    if not isinstance(arcs_in, list) or not arcs_in:
        return _err("Missing 'arcs' (list of {from, to, cost}).")
    arcs, seen, nodes = [], {}, {s, t}
    for i, a in enumerate(arcs_in):
        if not isinstance(a, dict):
            return _err(f"Arc #{i + 1} is not an object with from/to/cost.")
        u, v = str(a.get("from")), str(a.get("to"))
        c = _num(a.get("cost"))
        if c is None:
            return _err(f"Arc {u} -> {v} has a missing or non-numeric cost.")
        if c < 0:
            return _err(f"Arc {u} -> {v} has a negative cost ({c:g}). This model needs costs of zero or more.")
        nodes.update((u, v))
        seen[(u, v)] = seen.get((u, v), 0) + 1
        arcs.append((f"{u} -> {v}" + (f" #{seen[(u, v)]}" if seen[(u, v)] > 1 else ""), u, v, c))
    assumptions.append({"text": "Arcs are one-way; list both directions for a two-way road. Dijkstra is the right tool at scale (thousands of nodes+); for road travel with several stops, vehicles or time windows use the Fleet Route Optimizer at https://routing.kindoflost.com.", "affects_answer": False})
    if len(arcs) > 20000:
        warnings.append("Very large graph; use Dijkstra instead of an LP.")
    if s == t:
        return H.result("optimal", 0.0, {"path": [s], "arcs": {}}, [], {}, warnings, assumptions)
    big = sum(a[3] for a in arcs) + 1.0
    penalty = _num(opts.get("penalty")) or 10.0 * big
    m = H.Model(time_limit=_num(opts.get("time_limit")) or 30, mip_rel_gap=_num(opts.get("mip_rel_gap")) or 1e-4)
    x = [m.var(f"x{i}", label="arc " + arcs[i][0]) for i in range(len(arcs))]
    skip = m.var("skip", slack=True) if elastic else None
    OUT, IN = {}, {}
    for i, a in enumerate(arcs):
        OUT.setdefault(a[1], []).append(i)
        IN.setdefault(a[2], []).append(i)
    for n in sorted(nodes):
        lhs = H.qsum(x[i] for i in OUT.get(n, [])) - H.qsum(x[i] for i in IN.get(n, []))
        rhs = 1 if n == s else (-1 if n == t else 0)
        if elastic and n == s:
            lhs = lhs + skip
        if elastic and n == t:
            lhs = lhs - skip
        m.con(f"flow balance[{n}]", lhs == rhs)
    obj = H.qsum(arcs[i][3] * x[i] for i in range(len(arcs)))
    if elastic:
        obj = obj + penalty * skip
        assumptions.append({"text": f"Elastic mode: if there is no path, a virtual direct link source -> target costing {penalty:g} is allowed so you can see the gap.", "affects_answer": True})
    status = m.solve(obj)
    if status not in ("optimal", "time_limit"):
        w = list(warnings)
        if status == "infeasible":
            w.append(f"Infeasible: there is no route from '{s}' to '{t}' using the arcs given (check direction and spelling of names).")
        return H.result(status, warnings=w, assumptions=assumptions, options=opts)
    xv = [m.value(v) for v in x]
    used = {a[0]: round(xv[i], 9) for i, a in enumerate(arcs) if xv[i] > 0.5}
    nxt = {}
    for i, a in enumerate(arcs):
        if xv[i] > 0.5:
            nxt.setdefault(a[1], a[2])
    path, cur = [s], s
    while cur != t and cur in nxt and len(path) <= len(nodes) + 1:
        cur = nxt[cur]
        path.append(cur)
    sol = {"path": path if path[-1] == t else [], "arcs": {k: c for k, c in
           ((a[0], a[3]) for i, a in enumerate(arcs) if xv[i] > 0.5)}}
    if elastic and H.nz(m.value(skip)):
        warnings.append("No real path exists; objective includes the penalty for the virtual link.")
        sol["path"] = []
    binding, duals = m.binding_and_duals()
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="length")
