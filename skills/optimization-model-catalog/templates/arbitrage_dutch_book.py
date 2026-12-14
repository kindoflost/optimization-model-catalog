"""Arbitrage / Dutch-book finder over mutually exclusive states.

data = {
  "states": ["A wins", "B wins", "Draw"],
  "contracts": [
    {"name": "AB", "ask": 0.55, "bid": 0.50,          # price == ask if only price given
     "payoff": {"A wins": 1, "B wins": 1},            # or a list in state order, or
                                                      # "pays_in": ["A wins", "B wins"], "amount": 1
     "fee": 0.01,                                     # per contract traded, buy or sell
     "max_size": 100}],                               # per-side size cap for this contract
  "fee": 0.0,                  # default per-contract fee
  "default_max_size": 100,     # used when a contract has no max_size (recorded as an assumption)
  "budget": null,              # optional cap on net cash paid up front
  "allow_short_at_price": false,   # true -> contracts without a bid can be sold at their price
  "options": {"time_limit": 30}
}
Selling a contract is only allowed where a bid exists (or allow_short_at_price).
Calculation tool only, not betting or investment advice.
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


def _solve(data):
    opts = data.get("options") or {}
    warnings, assumptions = [], []
    states = [str(s) for s in (data.get("states") or [])]
    if len(states) < 2 or len(set(states)) != len(states):
        raise _Bad("Need at least two distinct 'states'")
    cons_in = data.get("contracts") or []
    if not cons_in:
        raise _Bad("Need a non-empty 'contracts' list")
    dfee = _num(data["fee"], "fee") if data.get("fee") is not None else 0.0
    if "fee" not in data and not any(isinstance(c, dict) and c.get("fee") is not None for c in (data.get("contracts") or [])):
        assumptions.append({"text": "No fees given: trades are assumed free. Fees and spreads can erase an apparent arbitrage.", "affects_answer": True})
    dmax = None
    short_ok = bool(data.get("allow_short_at_price"))
    cons, defaulted_size, defaulted_pay = [], False, False
    for i, c in enumerate(cons_in):
        name = str(c.get("name", f"Contract {i+1}"))
        if "price" in c:
            ask = _num(c["price"], f"{name} price")
            bid = _num(c["bid"], f"{name} bid") if c.get("bid") is not None else (ask if short_ok else None)
            if c.get("ask") is not None:
                ask = _num(c["ask"], f"{name} ask")
        else:
            ask = _num(c.get("ask"), f"{name} ask (or price)")
            bid = _num(c["bid"], f"{name} bid") if c.get("bid") is not None else (ask if short_ok else None)
        fee = _num(c["fee"], f"{name} fee") if c.get("fee") is not None else dfee
        if min(ask, fee) < 0 or (bid is not None and bid < 0):
            raise _Bad(f"{name}: negative price or fee")
        if bid is not None and bid > ask + 1e-12:
            raise _Bad(f"{name}: bid is above ask (that is itself an arbitrage; check the quotes)")
        pay = c.get("payoff")
        if pay is None and "pays_in" in c:
            amt = _num(c["amount"], f"{name} amount") if "amount" in c else 1.0
            if "amount" not in c:
                defaulted_pay = True
            pay = {str(s): amt for s in c["pays_in"]}
        if pay is None:
            raise _Bad(f"{name}: no payoff given (use 'payoff' or 'pays_in')")
        if isinstance(pay, dict):
            for k in pay:
                if str(k) not in states:
                    raise _Bad(f"{name}: payoff refers to unknown state {k!r}")
            vec = [_num(pay.get(s, 0.0), f"{name} payoff in {s}") for s in states]
        else:
            if len(pay) != len(states):
                raise _Bad(f"{name}: payoff list has {len(pay)} entries for {len(states)} states")
            vec = [_num(v, f"{name} payoff") for v in pay]
        if c.get("max_size") is not None:
            mx = _num(c["max_size"], f"{name} max_size")
        else:
            if dmax is None:
                dmax = _num(data["default_max_size"], "default_max_size") if data.get("default_max_size") is not None else 100.0
            mx = dmax
            defaulted_size = True
        if mx <= 0:
            raise _Bad(f"{name}: max_size must be positive")
        if ask > max(vec) + 1e-12 and max(vec) > 0:
            warnings.append(f"{name}: priced above its best payoff ({ask:g} > {max(vec):g}); never worth buying.")
        cons.append({"name": name, "ask": ask, "bid": bid, "fee": fee, "pay": vec, "max": mx})
    if len({c["name"] for c in cons}) != len(cons):
        raise _Bad("Contract names must be unique")
    if defaulted_size:
        assumptions.append({"text": f"Size cap per contract and side not given for some contracts; assumed {dmax:g}. Profit scales linearly with size, so read it as profit per cap.", "affects_answer": True})
    if defaulted_pay:
        assumptions.append({"text": "'pays_in' contracts without 'amount' pay 1 per contract in each listed state.", "affects_answer": True})
    if not short_ok:
        assumptions.append({"text": "A contract can only be sold where a bid is quoted; otherwise only buying is allowed.", "affects_answer": True})
    assumptions.append({"text": "Fee is a flat amount per contract traded (each buy or sell). Exactly one of the listed states occurs; positions are held to settlement.", "affects_answer": True})
    assumptions.append({"text": "Calculation tool only: it reports a mathematical arbitrage under the quoted prices, not advice. Real-world counterparty, liquidity, settlement-rule and execution risks are ignored.", "affects_answer": False})
    if data.get("elastic"):
        assumptions.append({"text": "elastic has no effect here: the empty portfolio is always feasible, so the model cannot be infeasible.", "affects_answer": False})
    for k, s in enumerate(states):
        if not any(c["pay"][k] != 0 for c in cons):
            warnings.append(f"No contract pays anything in state {s!r}; that state cannot be hedged.")

    m = H.Model(time_limit=float(opts.get("time_limit", 30)), mip_rel_gap=float(opts.get("mip_rel_gap", 1e-4)))
    buy = {c["name"]: m.var(f"buy[{c['name']}]", ub=c["max"]) for c in cons}
    sell = {c["name"]: m.var(f"sell[{c['name']}]", ub=c["max"]) for c in cons if c["bid"] is not None}
    g = m.var("guaranteed_profit", lb=-H.INF)
    terms = [(c["ask"] + c["fee"]) * buy[c["name"]] for c in cons]
    terms += [-(c["bid"] - c["fee"]) * sell[c["name"]] for c in cons if c["name"] in sell]
    cost = H.qsum(terms)
    for k, s in enumerate(states):
        pay = H.qsum(c["pay"][k] * (buy[c["name"]] - (sell[c["name"]] if c["name"] in sell else 0)) for c in cons)
        m.con(f"state[{s}]", pay - cost - g >= 0)
    if data.get("budget") is not None:
        m.con("budget", cost <= _num(data["budget"], "budget"))
    status = m.solve(1 * g, "max")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    profit = m.value(g)
    binding, duals = m.binding_and_duals()
    sol = {}
    if profit > 1e-9:
        b = {n: round(m.value(v), 9) for n, v in buy.items() if H.nz(m.value(v))}
        s_ = {n: round(m.value(v), 9) for n, v in sell.items() if H.nz(m.value(v))}
        cmap = {c["name"]: c for c in cons}
        up = sum((cmap[n]["ask"] + cmap[n]["fee"]) * q for n, q in b.items()) - sum((cmap[n]["bid"] - cmap[n]["fee"]) * q for n, q in s_.items())
        net = {}
        for k, s in enumerate(states):
            net[s] = round(sum(cmap[n]["pay"][k] * q for n, q in b.items()) - sum(cmap[n]["pay"][k] * q for n, q in s_.items()), 9)
        sol = {"arbitrage_found": True, "buy": b, "sell": s_, "upfront_cash_paid": round(up, 9),
               "payoff_by_state": net, "profit_by_state": {s: round(v - up, 9) for s, v in net.items()},
               "at_size_cap": sorted([n for n, q in b.items() if q >= cmap[n]["max"] - 1e-7] + [f"sell {n}" for n, q in s_.items() if q >= cmap[n]["max"] - 1e-7])}
        if data.get("budget") is not None and "budget" in binding:
            warnings.append("The budget limit is binding; a larger budget may allow more profit.")
        if sol["at_size_cap"]:
            warnings.append("Some positions are at their size cap; profit is limited by liquidity/size, not by the prices.")
        binding = [x for x in binding if x.startswith("state[") or x == "budget"]
        return H.result(status, profit, sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="guaranteed profit")
    # no arbitrage: certificate = state probabilities q consistent with every quote
    q = H.Model(time_limit=10)
    qv = {s: q.var(f"q[{s}]") for s in states}
    q.con("sum_to_one", H.qsum(qv.values()) == 1)
    for c in cons:
        e = H.qsum(c["pay"][k] * qv[s] for k, s in enumerate(states))
        q.con(f"buy_not_profitable[{c['name']}]", e <= c["ask"] + c["fee"])
        if c["bid"] is not None:
            q.con(f"sell_not_profitable[{c['name']}]", e >= c["bid"] - c["fee"])
    qs = q.solve(0 * qv[states[0]], "min")
    sol = {"arbitrage_found": False}
    if qs == "optimal":
        sol["implied_probabilities"] = {s: round(q.value(v), 9) for s, v in qv.items()}
        warnings.append("No arbitrage at these quotes and fees. implied_probabilities is a set of state probabilities consistent with every price (proof that none exists).")
    else:
        warnings.append("No guaranteed profit found, but a certificate of probabilities could not be built (numerical issue).")
    return H.result(status, 0.0, sol, [], {}, warnings, assumptions)
