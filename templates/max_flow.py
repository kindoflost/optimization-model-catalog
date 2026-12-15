"""Max flow / min cut on a directed graph with arc capacities."""
import math
from collections import deque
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
    warnings, assumptions = [], []
    s, t = data.get("source"), data.get("sink")
    arcs_in = data.get("arcs")
    if s is None or t is None:
        return _err("Missing 'source' and/or 'sink'.")
    s, t = str(s), str(t)
    if s == t:
        return _err("Source and sink are the same node.")
    if not isinstance(arcs_in, list) or not arcs_in:
        return _err("Missing 'arcs' (list of {from, to, capacity}).")
    arcs, seen, nodes = [], {}, {s, t}
    for i, a in enumerate(arcs_in):
        if not isinstance(a, dict):
            return _err(f"Arc #{i + 1} is not an object with from/to/capacity.")
        u, v = str(a.get("from")), str(a.get("to"))
        cap = _num(a.get("capacity")) if a.get("capacity") is not None else None
        if cap is None or cap < 0:
            return _err(f"Arc {u} -> {v} has a missing or invalid capacity: {a.get('capacity')!r}. Capacities are required.")
        nodes.update((u, v))
        seen[(u, v)] = seen.get((u, v), 0) + 1
        arcs.append((f"{u} -> {v}" + (f" #{seen[(u, v)]}" if seen[(u, v)] > 1 else ""), u, v, cap))
    if not any(a[1] == s for a in arcs):
        warnings.append(f"No arc leaves the source '{s}'; max flow is 0.")
    if not any(a[2] == t for a in arcs):
        warnings.append(f"No arc enters the sink '{t}'; max flow is 0.")
    assumptions.append({"text": "Arcs are directed: capacity applies only from -> to. For two-way links list both directions.", "affects_answer": True})
    m = H.Model(time_limit=_num(opts.get("time_limit")) or 30, mip_rel_gap=_num(opts.get("mip_rel_gap")) or 1e-4)
    f = [m.var(f"f{i}", label="flow " + arcs[i][0]) for i in range(len(arcs))]
    for i, a in enumerate(arcs):
        m.con(f"capacity[{a[0]}]", f[i] <= a[3])
    OUT, IN = {}, {}
    for i, a in enumerate(arcs):
        OUT.setdefault(a[1], []).append(i)
        IN.setdefault(a[2], []).append(i)
    for n in sorted(nodes):
        if n in (s, t):
            continue
        m.con(f"conservation[{n}]", H.qsum(f[i] for i in OUT.get(n, [])) - H.qsum(f[i] for i in IN.get(n, [])) == 0)
    obj = H.qsum(f[i] for i in IN.get(t, [])) - H.qsum(f[i] for i in OUT.get(t, []))
    status = m.solve(obj, "max")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings + ["Solver did not return a flow."], assumptions=assumptions, options=opts)
    fv = [m.value(x) for x in f]
    flow = {a[0]: round(fv[i], 9) for i, a in enumerate(arcs) if H.nz(fv[i])}
    # min cut: nodes reachable from source in the residual graph
    adj = {n: [] for n in nodes}
    for i, a in enumerate(arcs):
        if a[3] - fv[i] > 1e-7:
            adj[a[1]].append(a[2])
        if fv[i] > 1e-7:
            adj[a[2]].append(a[1])
    reach, q = {s}, deque([s])
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in reach:
                reach.add(v)
                q.append(v)
    cut = {a[0]: a[3] for a in arcs if a[1] in reach and a[2] not in reach}
    sol = {"flow": flow, "min_cut": cut, "source_side": sorted(reach)}
    binding, duals = m.binding_and_duals()
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="total flow")
