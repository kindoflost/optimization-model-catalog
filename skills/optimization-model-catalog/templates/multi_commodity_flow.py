"""Multi-commodity min-cost flow: several commodities share arc capacities.

data = {
  "arcs": [{"from": "A", "to": "B", "capacity": 10 | null, "cost": 1 | {"K1": 1, "K2": 2}}],
  "commodities": [{"name": "K1", "origin": "A", "destination": "D", "demand": 8}],
  "elastic": false,                 # true -> unmet demand allowed at a penalty
  "options": {"time_limit": 30, "penalty": <per unit unmet>}
}
capacity null = unlimited (explicit); a missing capacity or cost is an error.
"""
import _highs as H


class _Bad(Exception):
    pass


def _num(v, what):
    if isinstance(v, bool) or v is None:
        raise _Bad(f"{what} is missing or not a number")
    try:
        return float(str(v).replace(",", "").strip()) if isinstance(v, str) else float(v)
    except ValueError:
        raise _Bad(f"{what} is not a number: {v!r}")


def _err(msg, warnings=None):
    return H.result("error", warnings=(warnings or []) + [msg])


def solve(data):
    try:
        return _solve(data)
    except _Bad as e:
        return _err(str(e))


def _solve(data):
    opts = data.get("options") or {}
    warnings, assumptions = [], []
    arcs_in, coms_in = data.get("arcs"), data.get("commodities")
    if not arcs_in or not coms_in:
        return _err("Need non-empty 'arcs' and 'commodities'.")
    cnames = []
    for c in coms_in:
        n = str(c.get("name"))
        if n in cnames:
            raise _Bad(f"Duplicate commodity name {n!r}")
        cnames.append(n)

    arcs, seen = [], {}
    for i, a in enumerate(arcs_in):
        u, v = str(a.get("from")), str(a.get("to"))
        if "from" not in a or "to" not in a:
            raise _Bad(f"Arc #{i+1} needs 'from' and 'to'")
        base = f"{u} -> {v}"
        seen[base] = seen.get(base, 0) + 1
        name = base if seen[base] == 1 else f"{base} #{seen[base]}"
        if "capacity" not in a:
            raise _Bad(f"Arc {name}: capacity missing (use null for unlimited)")
        cap = None if a["capacity"] is None else _num(a["capacity"], f"Arc {name} capacity")
        if cap is not None and cap < 0:
            raise _Bad(f"Arc {name}: capacity is negative")
        if "cost" not in a:
            raise _Bad(f"Arc {name}: cost missing")
        raw = a["cost"]
        cost = {}
        for k in cnames:
            if isinstance(raw, dict):
                if k not in raw:
                    raise _Bad(f"Arc {name}: no cost given for commodity {k}")
                cost[k] = _num(raw[k], f"Arc {name} cost for {k}")
            else:
                cost[k] = _num(raw, f"Arc {name} cost")
            if cost[k] < 0:
                warnings.append(f"Arc {name} has a negative cost for {k}; cycles of negative cost may make the model unbounded.")
        arcs.append((name, u, v, cap, cost))

    coms = []
    for c, k in zip(coms_in, cnames):
        for key in ("origin", "destination"):
            if key not in c:
                raise _Bad(f"Commodity {k}: {key} missing")
        d = _num(c.get("demand"), f"Commodity {k} demand")
        if d < 0:
            raise _Bad(f"Commodity {k}: demand is negative")
        o, t = str(c["origin"]), str(c["destination"])
        if o == t:
            raise _Bad(f"Commodity {k}: origin and destination are the same node")
        coms.append((k, o, t, d))

    nodes = []
    for _, u, v, _, _ in arcs:
        for n in (u, v):
            if n not in nodes:
                nodes.append(n)
    for k, o, t, d in coms:
        for n in (o, t):
            if n not in nodes:
                raise _Bad(f"Commodity {k}: node {n!r} does not appear on any arc")

    # pre-solve checks: reachability and origin / destination capacity
    adj = {}
    for _, u, v, _, _ in arcs:
        adj.setdefault(u, []).append(v)
    for k, o, t, d in coms:
        stack, seen_n = [o], {o}
        while stack:
            for w in adj.get(stack.pop(), []):
                if w not in seen_n:
                    seen_n.add(w); stack.append(w)
        if t not in seen_n and d > 0:
            warnings.append(f"Commodity {k}: no route at all from {o} to {t}.")
    for node in nodes:
        out_cap = [a[3] for a in arcs if a[1] == node]
        need = sum(d for k, o, t, d in coms if o == node)
        if out_cap and None not in out_cap and need > sum(out_cap) + 1e-9:
            warnings.append(f"Node {node}: demand leaving it ({need:g}) exceeds total outgoing capacity ({sum(out_cap):g}).")
        in_cap = [a[3] for a in arcs if a[2] == node]
        need = sum(d for k, o, t, d in coms if t == node)
        if in_cap and None not in in_cap and need > sum(in_cap) + 1e-9:
            warnings.append(f"Node {node}: demand arriving ({need:g}) exceeds total incoming capacity ({sum(in_cap):g}).")
    assumptions.append({"text": "Arcs are directed; each commodity's flow is continuous (splitting over several paths is allowed); costs are per unit of flow per arc.", "affects_answer": True})

    elastic = bool(data.get("elastic"))
    m = H.Model(time_limit=float(opts.get("time_limit", 30)), mip_rel_gap=float(opts.get("mip_rel_gap", 1e-4)))
    x = {}
    for k, *_ in coms:
        for name, u, v, cap, cost in arcs:
            x[k, name] = m.var(f"x[{k},{name}]")
    unmet = {}
    obj = H.qsum(cost[k] * x[k, name] for name, u, v, cap, cost in arcs for k, *_ in coms)
    if elastic:
        maxc = sum(max(a[4].values()) for a in arcs)
        pen = float(opts.get("penalty", 10 * (1 + maxc)))
        assumptions.append({"text": f"Elastic mode: each unit of demand left undelivered costs {pen:g}; demand is only shortchanged if it cannot be met.", "affects_answer": True})
        for k, o, t, d in coms:
            unmet[k] = m.var(f"unmet[{k}]", ub=d, slack=True)
            obj = obj + pen * unmet[k]
    for k, o, t, d in coms:
        for n in nodes:
            out = H.qsum(x[k, a[0]] for a in arcs if a[1] == n)
            inn = H.qsum(x[k, a[0]] for a in arcs if a[2] == n)
            if n == o:
                expr = out - inn + (unmet[k] if elastic else 0) == d
            elif n == t:
                expr = out - inn - (unmet[k] if elastic else 0) == -d
            else:
                expr = out - inn == 0
            m.con(f"balance[{k} @ {n}]", expr)
    for name, u, v, cap, cost in arcs:
        if cap is not None:
            m.con(f"capacity[{name}]", H.qsum(x[k, name] for k, *_ in coms) <= cap)

    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    flow = {}
    for (k, name), var in x.items():
        val = m.value(var)
        if H.nz(val):
            flow[f"{k}: {name}"] = round(val, 9)
    sol = {"flow": flow}
    if elastic:
        um = {k: round(m.value(v), 9) for k, v in unmet.items() if H.nz(m.value(v))}
        if um:
            sol["unmet_demand"] = um
            warnings.append("Demand could not be fully met; shortfall per commodity is in solution.unmet_demand.")
    binding, duals = m.binding_and_duals()
    binding = [b for b in binding if b.startswith("capacity[")]
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="cost")
