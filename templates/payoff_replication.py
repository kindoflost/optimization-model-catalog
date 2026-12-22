"""Static replication of a target payoff with underlying, bond, calls and puts.

data = {
  "grid": [0, 80, 90, 95, 100, 105, 110, 120, 150],     # terminal prices (ascending, should start at 0);
                                                         # optional with a target dict (built from 0, strikes, target corners, far point)
  "instruments": [
     {"name": "Bond", "type": "bond", "price": 1.0, "face": 1},   # face default 1
     {"name": "Stock", "type": "underlying", "price": 100},
     {"name": "C95", "type": "call", "strike": 95, "price": 8.0},
     {"name": "P95", "type": "put",  "strike": 95, "price": 2.0, "bid": 1.9, "ask": 2.1}],
  "chain": "type,strike,bid,ask\\nC,95,7.9,8.1\\nP,95,1.9,2.1",   # optional pasted option chain (text or list of rows),
                                                         # one option per line: call/put (C/P), strike, bid, ask
  "spot": 100, "spot_bid": 99.98, "spot_ask": 100.02,    # optional: adds the underlying (with a chain)
  "bond_price": 0.99,                                    # optional: price today of 1 paid at expiry (adds a bond with a chain; default 1)
  "target": [payoff at each grid point]  |  {"type": "call|put|digital_call|digital_put|straddle|forward|constant|collar|piecewise",
                                             "strike": K, "scale": 1,
                                             "floor": F, "cap": C,                  # collar: max(F, min(S, C))
                                             "points": [[S, payoff], ...]},         # piecewise linear, flat outside the points unless tail_slope
  "mode": "match" | "super" | "sub",        # equal / at least (min cost to build) / at most (max proceeds selling it: longs at bid, shorts at ask)
  "tail_slope": s,                          # optional: target slope beyond the last grid point
  "position_limit": 1000,                   # optional per-instrument cap on long and on short
  "max_legs": 3,                            # optional: use at most this many instruments besides the bond (MILP)
  "size": 100, "multiplier": 100,           # optional: payoff is for `size` shares; one contract = `multiplier` shares
  "whole_contracts": false,                 # with size: options in whole contracts, stock in whole shares (MILP)
  "elastic": false, "options": {"time_limit": 30, "penalty": 1000}
}
price is used for both buying and selling unless bid/ask given (buy at ask, sell short at bid).
European options at one expiry; no dividends, early exercise, margin or financing.
Calculation tool only, not investment advice.
"""
import math
import re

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


def _fmt(x):
    return f"{x:g}"


# ------------------------------------------------------------------ target
def _piecewise_fn(points, tail_slope):
    if not isinstance(points, list) or len(points) < 2:
        raise _Bad("Target type piecewise needs 'points': at least two [price, payoff] pairs")
    pts = []
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise _Bad(f"Piecewise point {p!r} is not a [price, payoff] pair")
        pts.append((_num(p[0], "piecewise price"), _num(p[1], "piecewise payoff")))
    pts.sort()
    if len({p[0] for p in pts}) != len(pts):
        raise _Bad("Piecewise points repeat a price; give each price once (put a second point just next to it for a jump)")
    if pts[0][0] < 0:
        raise _Bad("Piecewise points contain a negative price")
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    last_sl = 0.0 if tail_slope is None else tail_slope

    def f(s):
        if s <= xs[0]:
            return ys[0]
        if s >= xs[-1]:
            return ys[-1] + last_sl * (s - xs[-1])
        for k in range(1, len(xs)):
            if s <= xs[k]:
                w = (s - xs[k - 1]) / (xs[k] - xs[k - 1])
                return ys[k - 1] + w * (ys[k] - ys[k - 1])
        return ys[-1]
    return f, xs


def _spec_fn(t, tail_slope=None):
    """Return (payoff function, corner prices of the target).
    piecewise: flat beyond the last point unless tail_slope is given."""
    kind = str(t.get("type", "")).lower()
    K = _num(t["strike"], "target strike") if "strike" in t else None
    sc = _num(t.get("scale", 1), "target scale")
    if kind in ("call", "put", "digital_call", "digital_put", "straddle") and K is None:
        raise _Bad(f"Target type {kind} needs a strike")
    if kind == "collar":
        if "floor" not in t or "cap" not in t:
            raise _Bad("Target type collar needs 'floor' and 'cap' (payoff max(floor, min(S, cap)))")
        F, C = _num(t["floor"], "collar floor"), _num(t["cap"], "collar cap")
        if C < F:
            raise _Bad("Collar cap is below the floor")
        return (lambda s: sc * max(F, min(s, C))), [F, C]
    if kind == "piecewise":
        f, xs = _piecewise_fn(t.get("points"), tail_slope)
        return (lambda s: sc * f(s)), xs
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
        raise _Bad(f"Unknown target type {kind!r}; use one of {sorted(list(fns) + ['collar', 'piecewise'])} or give a list of payoffs")
    kinks = [K] if (K is not None and kind not in ("forward", "constant")) else []
    return (lambda s: sc * fns[kind](s)), kinks


# ------------------------------------------------------------------ chain
_TYPE = {"c": "call", "call": "call", "calls": "call", "p": "put", "put": "put", "puts": "put"}


def _parse_chain(chain, warnings):
    """Pasted chain -> list of instrument dicts. Each row: call/put, strike, bid, ask
    (type word anywhere in the row; the numbers in the order strike, bid, ask; extra
    numbers after the ask are ignored). Rows with no number (headers) are skipped."""
    rows = []
    if isinstance(chain, str):
        for ln in chain.replace("\r", "\n").split("\n"):
            if ln.strip():
                rows.append([tok for tok in re.split(r"[,\t;|\s]+", ln.strip()) if tok])
    elif isinstance(chain, list):
        for r in chain:
            if isinstance(r, dict):
                rows.append([r.get("type"), r.get("strike"), r.get("bid"), r.get("ask")])
            elif isinstance(r, (list, tuple)):
                rows.append(list(r))
            else:
                raise _Bad(f"Chain row {r!r} is not a line, list or object")
    else:
        raise _Bad("'chain' must be pasted text (one option per line) or a list of rows")
    out, dropped = [], []
    for r in rows:
        typ, nums = None, []
        for tok in r:
            if tok is None:
                continue
            if isinstance(tok, (int, float)) and not isinstance(tok, bool):
                nums.append(float(tok))
                continue
            s = str(tok).strip().lower()
            if s in _TYPE and typ is None:
                typ = _TYPE[s]
                continue
            try:
                nums.append(float(s.replace("$", "").replace(",", "")))
            except ValueError:
                pass
        if not nums:
            continue                      # header or blank-ish line
        shown = " ".join(str(t) for t in r)
        if typ is None:
            raise _Bad(f"Chain row {shown!r}: say call or put (C or P)")
        if len(nums) < 3:
            raise _Bad(f"Chain row {shown!r}: need strike, bid and ask")
        K, bid, ask = nums[0], nums[1], nums[2]
        name = ("C" if typ == "call" else "P") + _fmt(K)
        if ask <= 0:
            dropped.append(name)
            continue
        out.append({"name": name, "type": typ, "strike": K, "bid": max(bid, 0.0), "ask": ask})
    if dropped:
        warnings.append(f"Left out {len(dropped)} chain row(s) with no ask price (cannot be bought): {', '.join(dropped[:10])}.")
    if not out:
        raise _Bad("The chain has no usable rows (each needs call/put, strike, bid, ask)")
    return out


# ------------------------------------------------------------------ model
def _solve(data):
    opts = data.get("options") or {}
    warnings, assumptions = [], []

    raw = [dict(d) for d in (data.get("instruments") or [])]
    from_chain = data.get("chain") is not None
    if from_chain:
        raw += _parse_chain(data["chain"], warnings)
        have = {str(d.get("type", "")).lower() for d in raw}
        if "bond" not in have:
            if "bond_price" in data:
                bp = _num(data["bond_price"], "bond_price")
            else:
                bp = 1.0
                assumptions.append({"text": "No bond_price given: 1 of cash paid at expiry costs 1 today (zero interest).", "affects_answer": True})
            raw.insert(0, {"name": "Bond", "type": "bond", "price": bp, "face": 1})
        if "underlying" not in have and "spot" in data:
            d = {"name": "Stock", "type": "underlying", "price": _num(data["spot"], "spot")}
            if "spot_bid" in data:
                d["bid"] = data["spot_bid"]
            if "spot_ask" in data:
                d["ask"] = data["spot_ask"]
            raw.insert(1, d)

    tgt = data.get("target")
    tail_given = data.get("tail_slope")
    kinks, f = [], None
    if isinstance(tgt, dict):
        f, kinks = _spec_fn(tgt, _num(tail_given, "tail_slope") if tail_given is not None else None)
        if str(tgt.get("type", "")).lower() == "piecewise":
            if tail_given is None:
                assumptions.append({"text": "Piecewise target: payoff held flat beyond the last point (give tail_slope to change it).", "affects_answer": True})
            if kinks and kinks[0] > 0:
                assumptions.append({"text": f"Piecewise target: payoff held flat below the first point ({_fmt(kinks[0])}).", "affects_answer": True})
    elif not isinstance(tgt, list):
        raise _Bad("'target' must be a list of payoffs or a dict with a 'type'")

    if data.get("grid") is None:
        if f is None:
            raise _Bad("Give a 'grid' (a target list needs one payoff per grid point)")
        strikes = [_num(d.get("strike"), f"{d.get('name', 'option')} strike")
                   for d in raw if str(d.get("type", "")).lower() in ("call", "put")]
        pts = sorted({0.0, *[k for k in kinks if k >= 0], *strikes})
        far = round(max(pts[-1] * 1.5, pts[-1] + 1.0), 2)
        grid = pts + [far]
        assumptions.append({"text": f"Grid built from 0, every strike and the target's corners, plus a far price {far:g}; the payoff is checked at those prices and by its slope above the last one.", "affects_answer": True})
    else:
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

    if f is not None:
        target = [f(s) for s in grid]
        sl_default = (f(grid[-1] + 1.0) - f(grid[-1]))
        missing = [k for k in kinks if k > 0 and all(abs(k - g) > 1e-12 for g in grid)]
        if missing:
            warnings.append(f"Target corner(s) at {', '.join(_fmt(k) for k in missing)} are not grid points, so the payoff there is not checked; add them to the grid.")
    else:
        if len(tgt) != len(grid):
            raise _Bad(f"Target has {len(tgt)} values but the grid has {len(grid)} points")
        target = [_num(v, "target payoff") for v in tgt]
        sl_default = (target[-1] - target[-2]) / (grid[-1] - grid[-2])
        if tail_given is None:
            assumptions.append({"text": f"Target slope beyond the last grid point assumed equal to the slope of its last segment ({sl_default:g}).", "affects_answer": True})
    tail = _num(tail_given, "tail_slope") if tail_given is not None else sl_default

    mode = str(data.get("mode", "match")).lower()
    if mode not in ("match", "super", "sub"):
        raise _Bad("mode must be 'match', 'super' or 'sub'")
    if "mode" not in data:
        assumptions.append({"text": "Mode not given: payoff must match the target exactly at every grid point.", "affects_answer": True})

    size = _num(data["size"], "size") if data.get("size") is not None else None
    if size is not None and size <= 0:
        raise _Bad("size must be positive")
    mult = _num(data.get("multiplier", 100), "multiplier")
    if mult <= 0:
        raise _Bad("multiplier must be positive")
    whole = bool(data.get("whole_contracts"))
    if whole and size is None:
        raise _Bad("whole_contracts needs 'size' (how many shares the payoff is for)")
    if size is not None and "multiplier" not in data:
        assumptions.append({"text": "Contract multiplier not given: one option contract = 100 shares.", "affects_answer": True})

    ins = []
    for i, d in enumerate(raw):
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
        # unit = payoff units (per share of `size`) carried by one unit of the decision variable
        unit, vint = 1.0, False
        if whole and typ in ("call", "put"):
            unit, vint = mult / size, True
        elif whole and typ == "underlying":
            unit, vint = 1.0 / size, True
        ins.append({"name": name, "type": typ, "ask": ask, "bid": bid, "pay": pay,
                    "slope": slope, "unit": unit, "int": vint})
    if not ins:
        raise _Bad("Need a non-empty 'instruments' list or a 'chain'")
    if len({i["name"] for i in ins}) != len(ins):
        raise _Bad("Instrument names must be unique (a chain may repeat a strike)")
    assumptions.append({"text": "Positions may be long or short (short sold at bid, long bought at ask); European options at one expiry; no dividends, early exercise, margin or financing; the portfolio is held to expiry.", "affects_answer": True})
    assumptions.append({"text": "Calculation tool only: a minimum-cost replication under the listed prices, not investment advice or a recommendation to trade.", "affects_answer": False})
    if mode == "match" and not any(i["slope"] for i in ins) and abs(tail) > 1e-12:
        warnings.append("No underlying or call is available, so the portfolio payoff is flat beyond the last grid point and cannot follow a rising target.")

    lim = data.get("position_limit")
    plim = _num(lim, "position_limit") if lim is not None else None
    max_legs = data.get("max_legs")
    if max_legs is not None:
        max_legs = int(_num(max_legs, "max_legs"))
        if max_legs < 0:
            raise _Bad("max_legs must be 0 or more")
        if plim is None:
            assumptions.append({"text": "max_legs without position_limit: no leg may exceed 1000 units per unit of payoff.", "affects_answer": True})
    big = plim if plim is not None else 1000.0

    elastic = bool(data.get("elastic"))
    pen = float(opts.get("penalty", 1000.0))
    m = H.Model(time_limit=float(opts.get("time_limit", 30)), mip_rel_gap=float(opts.get("mip_rel_gap", 1e-4)))
    lo, sh = {}, {}
    for i in ins:
        n, u = i["name"], i["unit"]
        if plim is None:
            ub = H.INF
        else:
            ub = math.floor(plim / u + 1e-9) if i["int"] else plim / u
        lo[n] = m.var(f"long[{n}]", ub=ub, integer=i["int"])
        sh[n] = m.var(f"short[{n}]", ub=ub, integer=i["int"])
    if max_legs is not None:
        legs = [i for i in ins if i["type"] != "bond"]
        use = {}
        for i in legs:
            n = i["name"]
            use[n] = m.var(f"use[{n}]", binary=True)
            m.con(f"leg_link[{n}]", lo[n] + sh[n] <= (big / i["unit"]) * use[n])
        m.con("max_legs", H.qsum(use[i["name"]] for i in legs) <= max_legs)

    def net(i):
        return i["unit"] * (lo[i["name"]] - sh[i["name"]])
    # super/match: you build the portfolio (buy at ask, sell at bid) -> min cost.
    # sub: you hold the target and sell the portfolio against it (sell its longs at bid,
    # buy back its shorts at ask) -> max proceeds = lower bound on the target's value.
    if mode == "sub":
        for i in ins:
            i["ask"], i["bid"] = i["bid"], i["ask"]
    cost = H.qsum(i["unit"] * (i["ask"] * lo[i["name"]] - i["bid"] * sh[i["name"]]) for i in ins)
    obj = cost
    sgn = 1 if mode != "sub" else -1       # penalties push against the objective sense
    for k, s in enumerate(grid):
        port = H.qsum(i["pay"][k] * net(i) for i in ins)
        nm = f"payoff[S={s:g}]"
        if elastic:
            e1, e2 = m.var(f"over[{s:g}]", slack=True), m.var(f"under[{s:g}]", slack=True)
            obj = obj + sgn * pen * (e1 + e2)
            port = port + e2 - e1
        if mode == "match":
            m.con(nm, port == target[k])
        elif mode == "super":
            m.con(nm, port >= target[k])
        else:
            m.con(nm, port <= target[k])
    pslope = H.qsum(i["slope"] * net(i) for i in ins)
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

    def netv(i):
        return i["unit"] * (m.value(lo[i["name"]]) - m.value(sh[i["name"]]))
    pos = {}
    for i in ins:
        v = netv(i)
        if H.nz(v, 1e-9):
            pos[i["name"]] = round(v, 6)
    payoff = [sum(i["pay"][k] * netv(i) for i in ins) for k in range(len(grid))]
    gap = {}
    for k, s in enumerate(grid):
        if H.nz(payoff[k] - target[k], 1e-7):
            gap[f"S={s:g}"] = round(payoff[k] - target[k], 9)
    sol = {"position": pos}
    if gap:
        sol["portfolio_minus_target"] = gap
        if mode == "match":
            warnings.append("Portfolio does not match the target exactly at some grid points (elastic mode); see solution.portfolio_minus_target.")
    if elastic:
        if H.nz(m.value(t1) + m.value(t2), 1e-7):
            warnings.append("The portfolio's slope beyond the last grid point differs from the target's.")
    portfolio_cost = sum(i["unit"] * (i["ask"] * m.value(lo[i["name"]]) - i["bid"] * m.value(sh[i["name"]])) for i in ins)
    sol["portfolio_value" if mode == "sub" else "portfolio_cost"] = round(portfolio_cost, 9)
    sol["payoff_check"] = {f"S={s:g}": {"target": round(target[k], 6), "portfolio": round(payoff[k], 6)}
                           for k, s in enumerate(grid)}
    if size is not None:
        lots = {}
        for i in ins:
            v = netv(i)
            if not H.nz(v, 1e-9):
                continue
            if i["type"] in ("call", "put"):
                lots[i["name"]] = {"contracts": round(v * size / mult, 6)}
            elif i["type"] == "underlying":
                lots[i["name"]] = {"shares": round(v * size, 6)}
            else:
                lots[i["name"]] = {"face_units": round(v * size, 6)}
        sol["trade"] = lots
        sol["total_cost"] = round(portfolio_cost * size, 6)
    binding, duals = m.binding_and_duals()
    return H.result(status, m.objective() if not elastic else portfolio_cost, sol, binding, duals,
                    warnings, assumptions, model=m, options=opts,
                    objective_label="portfolio value" if mode == "sub" else "portfolio cost")
