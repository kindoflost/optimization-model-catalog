"""Transportation problem: sources with supply, destinations with demand, unit costs."""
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
    src, dst = {}, {}
    for label, raw, out in (("supply", data.get("sources"), src), ("demand", data.get("destinations"), dst)):
        if not isinstance(raw, dict) or not raw:
            return _err(f"Missing or empty '{'sources' if label == 'supply' else 'destinations'}' (name -> {label}).")
        for k, v in raw.items():
            x = _num(v)
            if x is None:
                return _err(f"{label} for '{k}' is missing or not a number: {v!r}.")
            if x < 0:
                return _err(f"{label} for '{k}' is negative ({x}). Supply and demand must be zero or more.")
            out[str(k)] = x
    cost_in = data.get("cost")
    if not isinstance(cost_in, dict):
        return _err("Missing 'cost' (source -> destination -> unit cost).")
    forbidden = {(str(a), str(b)) for a, b in (data.get("forbidden") or [])}
    for a, b in forbidden:
        if a not in src or b not in dst:
            warnings.append(f"Forbidden route {a} -> {b} names an unknown source or destination; ignored.")
    cost, missing = {}, []
    for s in src:
        for d in dst:
            if (s, d) in forbidden:
                continue
            raw = (cost_in.get(s) or {}).get(d)
            c = _num(raw) if raw is not None else None
            if c is None:
                missing.append(f"{s} -> {d}")
            else:
                cost[(s, d)] = c
    if missing:
        shown = ", ".join(missing[:10]) + (" ..." if len(missing) > 10 else "")
        return _err(f"No unit cost given for route(s): {shown}. Give a cost or list them under 'forbidden'.")
    if any(c < 0 for c in cost.values()):
        warnings.append("Some unit costs are negative; treated as credits.")
    ts, td = sum(src.values()), sum(dst.values())
    if ts > td + 1e-9:
        assumptions.append({"text": f"Supply ({ts:g}) exceeds demand ({td:g}): every destination is filled exactly and the cheapest sources are used; unused supply stays at the source.", "affects_answer": False})
    elif ts < td - 1e-9:
        warnings.append(f"Total supply ({ts:g}) is less than total demand ({td:g}); demand cannot be fully met" + ("" if elastic else " (will be infeasible unless elastic is on)."))
    if len(src) * len(dst) > 40000:
        warnings.append("Large instance; may exceed the time budget.")
    big = max([abs(c) for c in cost.values()] + [1.0])
    penalty = _num(opts.get("penalty")) or 1000.0 * big
    if elastic:
        assumptions.append({"text": f"Elastic mode: unmet demand is allowed at a penalty of {penalty:g} per unit (far above any route cost).", "affects_answer": True})

    m = H.Model(time_limit=_num(opts.get("time_limit")) or 30, mip_rel_gap=_num(opts.get("mip_rel_gap")) or 1e-4)
    x = {r: m.var(f"x{i}", label="ship %s -> %s" % (r[0], r[1])) for i, r in enumerate(cost)}
    short = {d: m.var(f"short{j}", slack=True) for j, d in enumerate(dst)} if elastic else {}
    for s in src:
        m.con(f"supply[{s}]", H.qsum(x[r] for r in x if r[0] == s) <= src[s])
    for d in dst:
        lhs = H.qsum(x[r] for r in x if r[1] == d)
        if elastic:
            lhs = lhs + short[d]
        m.con(f"demand[{d}]", lhs == dst[d])
    obj = H.qsum(cost[r] * x[r] for r in x)
    if elastic:
        obj = obj + H.qsum(penalty * short[d] for d in dst)
    status = m.solve(obj)
    if status not in ("optimal", "time_limit"):
        w = list(warnings)
        if status == "infeasible":
            w.append("Infeasible: total supply cannot cover demand, or forbidden routes cut a destination off from enough supply. Set elastic: true to see the shortfall.")
        return H.result(status, warnings=w, assumptions=assumptions, options=opts)
    ship = {f"{s} -> {d}": round(m.value(x[(s, d)]), 9) for (s, d) in x if H.nz(m.value(x[(s, d)]))}
    sol = {"ship": ship}
    if elastic:
        un = {d: round(m.value(short[d]), 9) for d in dst if H.nz(m.value(short[d]))}
        if un:
            sol["unmet_demand"] = un
            warnings.append("Demand could not be fully met; shortfall reported in solution.unmet_demand and priced into the objective.")
    unused = {s: round(src[s] - sum(m.value(x[r]) for r in x if r[0] == s), 9) for s in src}
    unused = {s: v for s, v in unused.items() if H.nz(v)}
    if unused:
        sol["unused_supply"] = unused
    binding, duals = m.binding_and_duals()
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="cost")
