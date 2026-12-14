"""Min-cost network flow / transshipment with node supplies/demands, arc costs and capacities."""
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
    nodes_in = data.get("nodes")
    arcs_in = data.get("arcs")
    if not isinstance(nodes_in, dict) or not nodes_in:
        return _err("Missing 'nodes' (name -> net supply; positive = supplies, negative = demands, 0 = transshipment).")
    if not isinstance(arcs_in, list) or not arcs_in:
        return _err("Missing 'arcs' (list of {from, to, cost, capacity}).")
    nodes = {}
    for k, v in nodes_in.items():
        b = _num(v)
        if b is None:
            return _err(f"Supply/demand for node '{k}' is missing or not a number: {v!r}.")
        nodes[str(k)] = b
    arcs, nocap, seen = [], 0, {}
    for i, a in enumerate(arcs_in):
        if not isinstance(a, dict):
            return _err(f"Arc #{i + 1} is not an object with from/to/cost.")
        u, v = str(a.get("from")), str(a.get("to"))
        if u not in nodes or v not in nodes:
            return _err(f"Arc #{i + 1} ({u} -> {v}) uses a node that is not in 'nodes'. Add it with 0 if it is a pure transshipment point.")
        c = _num(a.get("cost"))
        if c is None:
            return _err(f"Arc {u} -> {v} has no numeric cost.")
        cap_raw = a.get("capacity")
        if cap_raw is None:
            cap, nocap = H.INF, nocap + 1
        else:
            cap = _num(cap_raw)
            if cap is None or cap < 0:
                return _err(f"Arc {u} -> {v} has an invalid capacity: {cap_raw!r}.")
        seen[(u, v)] = seen.get((u, v), 0) + 1
        name = f"{u} -> {v}" + (f" #{seen[(u, v)]}" if seen[(u, v)] > 1 else "")
        arcs.append((name, u, v, c, cap))
    if nocap:
        assumptions.append({"text": f"{nocap} arc(s) had no capacity and are treated as unlimited.", "affects_answer": True})
    net = sum(nodes.values())
    if abs(net) > 1e-9:
        warnings.append(f"Supplies and demands do not net to zero (net {net:+g}); a plain flow cannot balance" + ("" if elastic else " (infeasible unless elastic is on)."))
    big = max([abs(a[3]) for a in arcs] + [1.0])
    penalty = _num(opts.get("penalty")) or 1000.0 * big * max(1, len(nodes))
    if elastic:
        assumptions.append({"text": f"Elastic mode: supply or demand left unmet at any node costs {penalty:g} per unit.", "affects_answer": True})
    m = H.Model(time_limit=_num(opts.get("time_limit")) or 30, mip_rel_gap=_num(opts.get("mip_rel_gap")) or 1e-4)
    f = [m.var(f"f{i}", ub=a[4], label="flow " + a[0]) for i, a in enumerate(arcs)]
    sp = {n: m.var(f"sp{j}", slack=True) for j, n in enumerate(nodes)} if elastic else {}
    sm = {n: m.var(f"sm{j}", slack=True) for j, n in enumerate(nodes)} if elastic else {}
    OUT, IN = {}, {}
    for i, a in enumerate(arcs):
        OUT.setdefault(a[1], []).append(i)
        IN.setdefault(a[2], []).append(i)
    for n, b in nodes.items():
        out = H.qsum(f[i] for i in OUT.get(n, []))
        inn = H.qsum(f[i] for i in IN.get(n, []))
        lhs = out - inn
        if elastic:
            lhs = lhs + sp[n] - sm[n]
        m.con(f"balance[{n}]", lhs == b)
    # capacity rows (explicit so binding/duals name them)
    for i, a in enumerate(arcs):
        if a[4] < H.INF:
            m.con(f"capacity[{a[0]}]", f[i] <= a[4])
    obj = H.qsum(a[3] * f[i] for i, a in enumerate(arcs))
    if elastic:
        obj = obj + H.qsum(penalty * (sp[n] + sm[n]) for n in nodes)
    status = m.solve(obj)
    if status not in ("optimal", "time_limit"):
        w = list(warnings)
        if status == "infeasible":
            w.append("Infeasible: supplies cannot reach demands through the arcs and capacities given (or supply and demand do not balance). Set elastic: true to see where it falls short.")
        elif status == "unbounded":
            w.append("Unbounded: a negative-cost loop with no capacity limit. Add capacities or fix the costs.")
        return H.result(status, warnings=w, assumptions=assumptions, options=opts)
    flow = {a[0]: round(m.value(f[i]), 9) for i, a in enumerate(arcs) if H.nz(m.value(f[i]))}
    sol = {"flow": flow}
    if elastic:
        un = {}
        for n in nodes:
            d = m.value(sp[n]) - m.value(sm[n])
            if H.nz(d):
                un[n] = round(d, 9)
        if un:
            sol["unbalanced"] = un
            warnings.append("Some nodes could not be balanced; solution.unbalanced shows the gap (positive = supply left unrouted, negative = demand unmet).")
    binding, duals = m.binding_and_duals()
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="cost")
