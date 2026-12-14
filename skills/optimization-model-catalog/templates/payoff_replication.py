"""Static replication of a target payoff with underlying, bond, calls and puts.

data = {
  "grid": [0, 80, 90, 95, 100, 105, 110, 120, 150],     # terminal prices (ascending, should start at 0)
  "instruments": [
     {"name": "Bond", "type": "bond", "price": 1.0, "face": 1},   # face default 1
     {"name": "Stock", "type": "underlying", "price": 100},
     {"name": "C95", "type": "call", "strike": 95, "price": 8.0},
     {"name": "P95", "type": "put",  "strike": 95, "price": 2.0, "bid": 1.9, "ask": 2.1}],
  "target": [payoff at each grid point]  |  {"type": "call|put|digital_call|digital_put|straddle|forward|constant",
                                             "strike": K, "scale": 1},
  "mode": "match" | "super" | "sub",        # equal / at least (min cost) / at most (max value)
  "tail_slope": s,                          # optional: target slope beyond the last grid point
  "position_limit": 1000,                   # optional per-instrument cap on long and on short
  "elastic": false, "options": {"time_limit": 30, "penalty": 1000}
}
price is used for both buying and selling unless bid/ask given (buy at ask, sell short at bid).
Calculation tool only, not investment advice.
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


def solve(data):
    try:
        return _solve(data)
    except _Bad as e:
        return H.result("error", warnings=[str(e)])


def _spec_fn(t):
    kind = str(t.get("type", "")).lower()
    K = _num(t["strike"], "target strike") if "strike" in t else None
    sc = _num(t.get("scale", 1), "target scale")
    if kind in ("call", "put", "digital_call", "digital_put", "straddle") and K is None:
        raise _Bad(f"Target type {kind} needs a strike")
    fns = {
        "call": lambda s: max(s - K, 0.0),
        "put": lambda s: max(K - s, 0.0),
        "digital_call": lambda s: 1.0 if s >= K else 0.0,
        "digital_put": lambda s: 1.0 if s < K else 0.0,
        "straddle": lambda s: abs(s - K),
        "forward": lambda s: s - (K or 0.0),
        "constant": lambda s: (K if K is not None else 1.0),
    }
    if kind not in fns:
        raise _Bad(f"Unknown target type {kind!r}; use one of {sorted(fns)} or give a list of payoffs")
    return (lambda s: sc * fns[kind](s))


def _solve(data):
    opts = data.get("options") or {}
    warnings, assumptions = [], []
    grid = [_num(g, "grid point") for g in (data.get("grid") or [])]
    if len(grid) < 2:
        raise _Bad("Need a 'grid' of at least two terminal prices")
    if grid != sorted(grid):
        warnings.append("Grid was not ascending; it was sorted (target list, if given, is assumed to follow the sorted order is NOT guaranteed - give it ascending).")
        grid = sorted(grid)
    if len(set(grid)) != len(grid):
        raise _Bad("Grid has duplicate prices")
    if grid[0] < 0:
        raise _Bad("Grid contains a negative terminal price")
    if grid[0] > 0:
        warnings.append("Grid does not start at 0; payoffs for terminal prices below the first point are not controlled.")

    tgt = data.get("target")
    tail_given = data.get("tail_slope")
    if isinstance(tgt, dict):
        f = _spec_fn(tgt)
        target = [f(s) for s in grid]
        sl_default = (f(grid[-1] + 1.0) - f(grid[-1]))
    elif isinstance(tgt, list):
        if len(tgt) != len(grid):
            raise _Bad(f"Target has {len(tgt)} values but the grid has {len(grid)} points")
        target = [_num(v, "target payoff") for v in tgt]
        sl_default = (target[-1] - target[-2]) / (grid[-1] - grid[-2])
        if tail_given is None:
            assumptions.append({"text": f"Target slope beyond the last grid point assumed equal to the slope of its last segment ({sl_default:g}).", "affects_answer": True})
    else:
        raise _Bad("'target' must be a list of payoffs or a dict with a 'type'")
    tail = _num(tail_given, "tail_slope") if tail_given is not None else sl_default

    mode = str(data.get("mode", "match")).lower()
    if mode not in ("match", "super", "sub"):
        raise _Bad("mode must be 'match', 'super' or 'sub'")
    if "mode" not in data:
        assumptions.append({"text": "Mode not given: payoff must match the target exactly at every grid point.", "affects_answer": True})

    ins = []
    for i, d in enumerate(data.get("instruments") or []):
        name = str(d.get("name", f"Instrument {i+1}"))
        typ = str(d.get("type", "")).lower()
        if typ not in ("underlying", "bond", "call", "put"):
            raise _Bad(f"{name}: type must be underlying, bond, call or put")
        if "price" in d:
            ask = bid = _num(d["price"], f"{name} price")
        else:
            ask, bid = _num(d.get("ask"), f"{name} ask (or give price)"), _num(d.get("bid"), f"{name} bid (or give price)")
        if "ask" in d and "price" in d:
            ask = _num(d["ask"], f"{name} ask")
        if "bid" in d and "price" in d:
            bid = _num(d["bid"], f"{name} bid")
        if bid > ask + 1e-12:
            raise _Bad(f"{name}: bid is above ask")
        K = None
        if typ in ("call", "put"):
            K = _num(d.get("strike"), f"{name} strike")
            if K <= 0:
                raise _Bad(f"{name}: strike must be positive")
            if all(abs(K - g) > 1e-12 for g in grid):
                warnings.append(f"{name}: strike {K:g} is not a grid point, so the match between grid points is not checked there; add it to the grid.")
        face = _num(d.get("face", 1.0), f"{name} face") if typ == "bond" else None
        if typ == "bond" and "face" not in d:
            assumptions.append({"text": f"{name}: bond face (payoff per unit) not given, assumed 1.", "affects_answer": True})
        if min(ask, bid) < 0:
            raise _Bad(f"{name}: negative price")
        pay = []
        for s in grid:
            pay.append({"underlying": s, "bond": face, "call": max(s - (K or 0), 0.0), "put": max((K or 0) - s, 0.0)}[typ])
        slope = 1.0 if typ in ("underlying", "call") else 0.0
        label = name
        ins.append({"name": label, "ask": ask, "bid": bid, "pay": pay, "slope": slope})
    if not ins:
        raise _Bad("Need a non-empty 'instruments' list")
    if len({i["name"] for i in ins}) != len(ins):
        raise _Bad("Instrument names must be unique")
    assumptions.append({"text": "Positions may be long or short (short sold at bid, long bought at ask); no margin, financing or dividends; the portfolio is held to the terminal date.", "affects_answer": True})
    assumptions.append({"text": "Calculation tool only: a minimum-cost replication under the listed prices, not investment advice or a recommendation to trade.", "affects_answer": False})
    if mode == "match" and not any(i["slope"] for i in ins) and abs(tail) > 1e-12:
        warnings.append("No underlying or call is available, so the portfolio payoff is flat beyond the last grid point and cannot follow a rising target.")

    lim = data.get("position_limit")
    ub = _num(lim, "position_limit") if lim is not None else H.INF
    elastic = bool(data.get("elastic"))
    pen = float(opts.get("penalty", 1000.0))
    m = H.Model(time_limit=float(opts.get("time_limit", 30)), mip_rel_gap=float(opts.get("mip_rel_gap", 1e-4)))
    lo = {i["name"]: m.var(f"long[{i['name']}]", ub=ub) for i in ins}
    sh = {i["name"]: m.var(f"short[{i['name']}]", ub=ub) for i in ins}
    cost = H.qsum(i["ask"] * lo[i["name"]] - i["bid"] * sh[i["name"]] for i in ins)
    obj = cost
    sgn = 1 if mode != "sub" else -1       # penalties push against the objective sense
    gaps = []
    for k, s in enumerate(grid):
        port = H.qsum(i["pay"][k] * (lo[i["name"]] - sh[i["name"]]) for i in ins)
        nm = f"payoff[S={s:g}]"
        if elastic:
            e1, e2 = m.var(f"over[{s:g}]", slack=True), m.var(f"under[{s:g}]", slack=True)
            gaps.append((s, e1, e2))
            obj = obj + sgn * pen * (e1 + e2)
            port = port + e2 - e1
        if mode == "match":
            m.con(nm, port == target[k])
        elif mode == "super":
            m.con(nm, port >= target[k])
        else:
            m.con(nm, port <= target[k])
    pslope = H.qsum(i["slope"] * (lo[i["name"]] - sh[i["name"]]) for i in ins)
    if elastic:
        t1, t2 = m.var("tail_over", slack=True), m.var("tail_under", slack=True)
        obj = obj + sgn * pen * (t1 + t2)
        pslope = pslope + t2 - t1
    if mode == "match":
        m.con("tail_slope", pslope == tail)
    elif mode == "super":
        m.con("tail_slope", pslope >= tail)
    else:
        m.con("tail_slope", pslope <= tail)

    status = m.solve(obj, "max" if mode == "sub" else "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    pos = {}
    for i in ins:
        net = m.value(lo[i["name"]]) - m.value(sh[i["name"]])
        if H.nz(net, 1e-9):
            pos[i["name"]] = round(net, 9)
    gap = {}
    for k, s in enumerate(grid):
        port = sum(i["pay"][k] * (m.value(lo[i["name"]]) - m.value(sh[i["name"]])) for i in ins)
        if H.nz(port - target[k], 1e-7):
            gap[f"S={s:g}"] = round(port - target[k], 9)
    sol = {"position": pos}
    if gap:
        sol["portfolio_minus_target"] = gap
        if mode == "match":
            warnings.append("Portfolio does not match the target exactly at some grid points (elastic mode); see solution.portfolio_minus_target.")
    if elastic:
        if H.nz(m.value(t1) + m.value(t2), 1e-7):
            warnings.append("The portfolio's slope beyond the last grid point differs from the target's.")
    portfolio_cost = sum(i["ask"] * m.value(lo[i["name"]]) - i["bid"] * m.value(sh[i["name"]]) for i in ins)
    sol["portfolio_cost"] = round(portfolio_cost, 9)
    binding, duals = m.binding_and_duals()
    return H.result(status, m.objective() if not elastic else portfolio_cost, sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="portfolio cost")
