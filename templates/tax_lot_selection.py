"""Tax-lot selection (MILP): which lots to sell to raise a cash amount with the
least capital-gains tax, with US-style netting of short-term and long-term gains
and losses. Rates, terms (short/long) and bases are the person's own data; never
defaulted. solve(data) -> contract dict (see _highs.py). Calculation aid, not tax
advice."""
import _highs as H


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return "bad"


def _term(v):
    s = str(v or "").strip().lower()
    if s.startswith("s"):
        return "short"
    if s.startswith("l"):
        return "long"
    return None


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    lots = data.get("lots") or []
    cash = _num(data.get("cash_needed"))
    if not lots:
        return H.result("error", warnings=["Need lots (name, shares, basis_per_share or basis, term short/long, price), cash_needed and rates {short, long}."])
    if cash in (None, "bad"):
        return H.result("error", warnings=["Missing input: cash_needed (how much money the sale must raise)."])
    gprice = _num(data.get("price"))
    fee = _num(data.get("fee_per_share"))
    if fee == "bad":
        return H.result("error", warnings=["fee_per_share is not a number."])
    if fee is None:
        fee = 0.0
        assumptions.append({"text": "No selling fee given: fees taken as 0.", "affects_answer": False})
    L = []
    names = set()
    for i, lot in enumerate(lots):
        n = lot.get("name") or "lot%d" % (i + 1)
        if n in names:
            return H.result("error", warnings=["Lot names must be unique ('%s')." % n])
        names.add(n)
        sh = _num(lot.get("shares"))
        p = _num(lot.get("price")) if lot.get("price") not in (None, "") else gprice
        bps = _num(lot.get("basis_per_share"))
        if bps is None and _num(lot.get("basis")) not in (None, "bad") and sh not in (None, "bad", 0):
            bps = _num(lot.get("basis")) / sh
        t = _term(lot.get("term"))
        for lab, v in (("shares", sh), ("price", p), ("basis_per_share (or basis)", bps)):
            if v in (None, "bad"):
                missing.append("%s of lot '%s'" % (lab, n))
        if t is None:
            missing.append("term of lot '%s' (short or long: held one year or less / more than one year)" % n)
        if not missing:
            L.append({"name": n, "shares": sh, "price": p, "bps": bps, "term": t,
                      "gain": p - fee - bps, "net": p - fee})
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    rates = data.get("rates") or {}
    R = {}
    for t in ("short", "long"):
        r = _num(rates.get(t))
        if r == "bad" or (r is None and any(l["term"] == t for l in L)):
            return H.result("error", warnings=["Missing input: rates.%s (your %s-term capital-gains tax rate as a decimal, e.g. 0.24; include state tax if you want it counted)." % (t, t)])
        R[t] = r if r is not None else 0.0
    for t in R:
        if R[t] > 1:
            R[t] /= 100.0
            assumptions.append({"text": "rates.%s above 1 read as a percent (%g%%)." % (t, R[t] * 100), "affects_answer": True})
    ytd = data.get("realized_ytd") or {}
    carry = data.get("carryover_loss") or {}
    base = {}
    for t in ("short", "long"):
        y, c = _num(ytd.get(t)), _num(carry.get(t))
        if y == "bad" or c == "bad":
            return H.result("error", warnings=["realized_ytd / carryover_loss must be numbers."])
        base[t] = (y or 0.0) - abs(c or 0.0)
    if not data.get("realized_ytd"):
        assumptions.append({"text": "No gains or losses already realized this year (realized_ytd) and no loss carryover given: taken as 0. Netting with them changes which lots are best.", "affects_answer": True})
    whole = data.get("whole_shares")
    if whole is None:
        whole = True
        assumptions.append({"text": "Whole shares only (set whole_shares: false for fractional).", "affects_answer": False})
    harvest = bool(data.get("harvest", False))
    if not harvest:
        assumptions.append({"text": "Sell only about the cash needed (harvest: false). With harvest: true the plan may also sell loss lots beyond the need to cut tax.", "affects_answer": True})
    assumptions.append({"text": "Only the rates you gave are used: no $3,000 ordinary-income loss deduction, no loss carryforward value, no NIIT or state rules unless folded into your rates; wash-sale rules not checked.", "affects_answer": True})
    total_net = sum(l["net"] * l["shares"] for l in L)
    elastic = bool(data.get("elastic", False))
    if total_net < cash - 1e-9 and not elastic:
        return H.result("infeasible", warnings=["Selling everything raises %.2f, less than the %.2f needed (short %.2f). Rerun with elastic: true to sell all and report the shortfall." % (total_net, cash, cash - total_net)], assumptions=assumptions)

    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-6))
    q = {l["name"]: m.var("sell[%s]" % l["name"], ub=l["shares"], integer=bool(whole)) for l in L}
    proceeds = H.qsum(l["net"] * q[l["name"]] for l in L)
    short = None
    if elastic:
        short = m.var("shortfall")
        assumptions.append({"text": "Elastic: each dollar of cash not raised costs 10 in the objective (any tax saving is smaller).", "affects_answer": True})
        m.con("cash", proceeds + short >= cash)
    else:
        m.con("cash", proceeds >= cash)
    if not harvest:
        slack = max(l["net"] for l in L) if whole else 0.0
        m.con("cash_cap", proceeds <= cash + slack)
    M = sum(abs(l["gain"]) * l["shares"] for l in L) + abs(base["short"]) + abs(base["long"]) + 1.0
    P, Q, TX = {}, {}, {}
    for t in ("short", "long"):
        N = H.qsum(l["gain"] * q[l["name"]] for l in L if l["term"] == t) if any(l["term"] == t for l in L) else 0
        P[t] = m.var("net_gain[%s]" % t)
        Q[t] = m.var("net_loss[%s]" % t)
        b = m.var("is_gain[%s]" % t, binary=True)
        m.con("net[%s]" % t, N + base[t] - P[t] + Q[t] == 0 if not isinstance(N, (int, float)) else P[t] - Q[t] == base[t] + N)
        m.con("gain_on[%s]" % t, P[t] - M * b <= 0)
        m.con("loss_on[%s]" % t, Q[t] + M * b <= M)
        TX[t] = m.var("taxable[%s]" % t)
    m.con("taxable_short", TX["short"] - P["short"] + Q["long"] >= 0)
    m.con("taxable_long", TX["long"] - P["long"] + Q["short"] >= 0)
    tax = R["short"] * TX["short"] + R["long"] * TX["long"]
    obj = tax + (10.0 * short if short is not None else 0)
    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)

    def tax_of(ns, nl):
        ts = max(0.0, ns + min(0.0, nl))
        tl = max(0.0, nl + min(0.0, ns))
        return R["short"] * ts + R["long"] * tl

    sold = {n: m.value(v) for n, v in q.items() if H.nz(m.value(v), 1e-7)}
    if whole:
        sold = {n: round(v) for n, v in sold.items()}
    ns = base["short"] + sum(l["gain"] * sold.get(l["name"], 0) for l in L if l["term"] == "short")
    nl = base["long"] + sum(l["gain"] * sold.get(l["name"], 0) for l in L if l["term"] == "long")
    t_total = tax_of(ns, nl)
    t_base = tax_of(base["short"], base["long"])
    raised = sum(l["net"] * sold.get(l["name"], 0) for l in L)
    sol = {"sell": sold,
           "proceeds": raised,
           "gain_by_lot": {l["name"]: l["gain"] * sold[l["name"]] for l in L if l["name"] in sold},
           "net_short": ns, "net_long": nl,
           "tax_total_year": t_total, "tax_without_sale": t_base,
           "tax_from_sale": t_total - t_base}
    if short is not None:
        sol["shortfall"] = max(0.0, cash - raised)
        if sol["shortfall"] > 1e-6:
            warnings.append("Elastic: could not raise %.2f of the cash needed." % sol["shortfall"])
    if (ns < 0 and nl <= 0) and (ns + nl) < 0:
        warnings.append("Net capital loss of %.2f this year: its value (ordinary-income deduction, carryforward) is not counted here." % -(ns + nl))
    if status == "time_limit":
        warnings.append("Time limit reached: best plan found, not proven optimal.")
    binding = [b for b in m.binding_and_duals()[0] if b in ("cash", "cash_cap")]
    return H.result(status, t_total - t_base, sol, binding, {}, warnings, assumptions, model=m, options=opts)
