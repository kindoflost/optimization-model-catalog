"""Capacitated lot sizing MILP (multi-item, multi-period, big-bucket):
setup cost + setup time, shared capacity per period, holding cost, no backorders.
solve(data) -> contract dict (see _highs.py)."""
import _highs as H


def _f(v, what, missing, optional=False, default=None):
    if v is None or v == "":
        if not optional:
            missing.append(what)
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        missing.append(what + " (not a number: %r)" % (v,))
        return default


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    prods = data.get("products") or []
    periods = data.get("periods") or []
    dem = data.get("demand") or {}
    if not prods or not periods:
        return H.result("error", warnings=["Need products, periods and demand."])
    T = len(periods)
    cap = data.get("capacity")
    if cap is None or cap == "" or cap == []:
        return H.result("error", warnings=["Missing input: capacity (time available per period, one number or one per period)."])
    if not isinstance(cap, list):
        cap = [cap] * T
    if len(cap) != T:
        return H.result("error", warnings=["capacity has %d values but there are %d periods." % (len(cap), T)])
    cap = [_f(c, "capacity", missing) for c in cap]
    N, K = {}, {}
    zero_setup_time, zero_i0 = [], []
    for p in prods:
        n = p.get("name")
        sc = _f(p.get("setup_cost"), "setup_cost of '%s'" % n, missing)
        ut = _f(p.get("unit_time"), "unit_time of '%s' (capacity used per unit)" % n, missing)
        hc = _f(p.get("holding_cost"), "holding_cost of '%s'" % n, missing)
        st = _f(p.get("setup_time"), "setup_time of '%s'" % n, missing, optional=True)
        if st is None:
            st = 0.0
            zero_setup_time.append(n)
        pc = _f(p.get("unit_cost"), "unit_cost of '%s'" % n, missing, optional=True, default=0.0)
        i0 = _f(p.get("initial_inventory"), "initial_inventory of '%s'" % n, missing, optional=True)
        if i0 is None:
            i0 = 0.0
            zero_i0.append(n)
        d = dem.get(n)
        if not isinstance(d, list) or len(d) != T:
            missing.append("demand for '%s' (need %d numbers)" % (n, T))
            continue
        d = [_f(v, "demand of '%s'" % n, missing) for v in d]
        N[n] = dict(sc=sc, ut=ut, hc=hc, st=st, pc=pc, i0=i0, d=d)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(N) != len(prods):
        return H.result("error", warnings=["Product names must be unique."])
    if zero_setup_time:
        assumptions.append({"text": "Setup time not given for %s: taken as 0." % ", ".join(zero_setup_time), "affects_answer": True})
    if any(p.get("unit_cost") in (None, "") for p in prods):
        assumptions.append({"text": "Unit production cost not given for some products: taken as 0 (it only matters if it differs between products or periods).", "affects_answer": False})
    if zero_i0:
        assumptions.append({"text": "Initial inventory not given for %s: taken as 0." % ", ".join(zero_i0), "affects_answer": True})
    assumptions.append({"text": "Backorders are not allowed and ending inventory may be anything >= 0; a setup is paid once per product per period in which it is made.", "affects_answer": True})
    for n, g in N.items():
        if g["ut"] <= 0:
            return H.result("error", warnings=["unit_time of '%s' must be positive." % n])
        if any(v < 0 for v in g["d"]) or g["sc"] < 0 or g["hc"] < 0 or g["st"] < 0 or g["i0"] < 0:
            warnings.append("Product '%s' has a negative number in its data." % n)
    if any(c < 0 for c in cap):
        warnings.append("A capacity is negative.")
    # necessary condition: by period t, time needed for net cumulative demand <= cumulative capacity
    for t in range(T):
        need = 0.0
        for n, g in N.items():
            net = max(0.0, sum(g["d"][:t + 1]) - g["i0"])
            if net > 1e-9:
                need += net * g["ut"] + g["st"]
        if need > sum(cap[:t + 1]) + 1e-9:
            warnings.append("By %s the work needed (%.4g incl. one setup per product) exceeds cumulative capacity (%.4g): infeasible without overtime or backorders." % (periods[t], need, sum(cap[:t + 1])))
            break
    elastic = bool(data.get("elastic", False))
    pen = None
    if elastic:
        pen = data.get("penalty")
        if pen is None or pen == "":
            big = max([g["sc"] for g in N.values()] + [g["hc"] for g in N.values()] + [g["pc"] for g in N.values()] + [1.0])
            pen = 1000.0 * big
            assumptions.append({"text": "Elastic penalty %g per unit of unmet demand (1000 x largest setup, holding or unit cost)." % pen, "affects_answer": True})
        pen = float(pen)

    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x, I, y, u = {}, {}, {}, {}
    obj = 0
    for n, g in N.items():
        for t in range(T):
            rem = sum(g["d"][t:])
            room = (cap[t] - g["st"]) / g["ut"]
            bigM = max(0.0, min(room, rem if not elastic else rem))
            key = "%s @ %s" % (n, periods[t])
            x[n, t] = m.var("make[%s]" % key, ub=bigM)
            y[n, t] = m.var("setup[%s]" % key, binary=True)
            I[n, t] = m.var("inv[%s]" % key)
            m.con("link[%s]" % key, x[n, t] - bigM * y[n, t] <= 0)
            obj = obj + g["sc"] * y[n, t] + g["hc"] * I[n, t] + g["pc"] * x[n, t]
            pi = I[n, t - 1] if t else g["i0"]
            lhs = pi + x[n, t]
            if elastic:
                u[n, t] = m.var("unmet[%s]" % key)
                lhs = lhs + u[n, t]
                obj = obj + pen * u[n, t]
            m.con("balance[%s]" % key, lhs - g["d"][t] == I[n, t])
    for t in range(T):
        m.con("capacity[%s]" % periods[t],
              H.qsum(N[n]["ut"] * x[n, t] + N[n]["st"] * y[n, t] for n in N) <= cap[t])
    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    k = lambda n, t: "%s @ %s" % (n, periods[t])
    sol = {"make": {k(n, t): m.value(x[n, t]) for n in N for t in range(T) if H.nz(m.value(x[n, t]))},
           "setup": {k(n, t): 1 for n in N for t in range(T) if m.value(y[n, t]) > 0.5},
           "end_inventory": {k(n, t): m.value(I[n, t]) for n in N for t in range(T) if H.nz(m.value(I[n, t]))},
           "capacity_used": {periods[t]: sum(N[n]["ut"] * m.value(x[n, t]) + N[n]["st"] * (m.value(y[n, t]) > 0.5) for n in N) for t in range(T)}}
    if elastic:
        um = {k(n, t): m.value(u[n, t]) for n in N for t in range(T) if H.nz(m.value(u[n, t]), 1e-6)}
        if um:
            sol["unmet_demand"] = um
            warnings.append("Not all demand can be met; short: " + ", ".join("%s %.4g" % kv for kv in um.items()) + ".")
    if status == "time_limit":
        warnings.append("Time limit reached: this is the best plan found, not proven optimal.")
    binding = [b for b in m.binding_and_duals()[0] if b.startswith("capacity")]
    return H.result(status, m.objective(), sol, binding, {}, warnings, assumptions, model=m, options=opts)
