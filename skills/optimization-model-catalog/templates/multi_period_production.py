"""Multi-period production + inventory LP (aggregate plan, one product or one
aggregate unit).  Regular and overtime production, holding cost, optional
backorders.  solve(data) -> contract dict (see _highs.py)."""
import _highs as H


def _vec(data, key, T, missing, warnings, required=True, name=None):
    v = data.get(key)
    name = name or key
    if v is None or v == "" or v == []:
        if required:
            missing.append(name)
        return None
    if not isinstance(v, (list, tuple)):
        v = [v] * T
    if len(v) != T:
        warnings.append("%s has %d values but there are %d periods." % (name, len(v), T))
        return None
    out = []
    for e in v:
        try:
            out.append(float(e))
        except (TypeError, ValueError):
            missing.append("%s (not a number: %r)" % (name, e))
            return None
    return out


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    periods = data.get("periods")
    dem = data.get("demand")
    if not dem or not isinstance(dem, list):
        return H.result("error", warnings=["Missing input: demand (a list, one value per period)."])
    T = len(dem)
    if not periods:
        periods = ["P%d" % (t + 1) for t in range(T)]
        assumptions.append({"text": "Periods named P1..P%d." % T, "affects_answer": False})
    if len(periods) != T:
        return H.result("error", warnings=["periods has %d names but demand has %d values." % (len(periods), T)])
    d = _vec(data, "demand", T, missing, warnings)
    cap = _vec(data, "regular_capacity", T, missing, warnings)
    rc = _vec(data, "regular_cost", T, missing, warnings)
    hc = _vec(data, "holding_cost", T, missing, warnings)
    ocap = _vec(data, "overtime_capacity", T, missing, warnings, required=False)
    oc = _vec(data, "overtime_cost", T, missing, warnings, required=False)
    if missing or any("values but" in w for w in warnings):
        return H.result("error", warnings=warnings + (["Missing or invalid input: " + "; ".join(missing)] if missing else []))
    if ocap is None:
        ocap = [0.0] * T
        assumptions.append({"text": "No overtime capacity given: overtime is not available.", "affects_answer": True})
    elif oc is None and any(c > 0 for c in ocap):
        return H.result("error", warnings=["Missing input: overtime_cost (overtime capacity was given)."])
    if oc is None:
        oc = [0.0] * T

    def scalar(key, default, why):
        v = data.get(key)
        if v is None or v == "":
            assumptions.append({"text": why, "affects_answer": True})
            return default
        return float(v)
    i0 = scalar("initial_inventory", 0.0, "Initial inventory not given: assumed 0.")
    ifin = scalar("final_inventory", 0.0, "Final inventory target not given: assumed 0 (ending stock must be at least 0).")
    bo = data.get("backorders") or {}
    allow_bo = bool(bo.get("allowed", False))
    bcost = None
    if allow_bo:
        bcost = bo.get("cost")
        if bcost is None or bcost == "":
            return H.result("error", warnings=["Missing input: backorders.cost (backorders are allowed)."])
        bcost = float(bcost)
        if isinstance(bo.get("cost"), list):
            return H.result("error", warnings=["backorders.cost must be one number per unit per period."])
    else:
        assumptions.append({"text": "Backorders not allowed: all demand is met in the period it occurs.", "affects_answer": True})
    elastic = bool(data.get("elastic", False))
    for name, vals in (("demand", d), ("regular_capacity", cap), ("regular_cost", rc), ("overtime_capacity", ocap), ("overtime_cost", oc), ("holding_cost", hc)):
        if any(v < 0 for v in vals):
            warnings.append("%s has a negative value." % name)
    if i0 < 0 or ifin < 0:
        warnings.append("Initial or final inventory is negative.")
    if oc is not None and any(o < r for o, r in zip(oc, rc)) and any(ocap):
        warnings.append("Overtime is cheaper than regular time in some period; check the costs.")
    tot_cap = i0 + sum(cap) + sum(ocap)
    if tot_cap < sum(d) + ifin - 1e-9:
        warnings.append("Total supply (initial stock + all regular + overtime capacity = %g) is below total demand + final stock (%g): infeasible without outside help." % (tot_cap, sum(d) + ifin))
    if not allow_bo:
        run = i0
        for t in range(T):
            run += cap[t] + ocap[t]
            if run < sum(d[:t + 1]) - 1e-9:
                warnings.append("By %s cumulative capacity (%g) cannot cover cumulative demand (%g) and backorders are not allowed." % (periods[t], run, sum(d[:t + 1])))
                break

    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = [m.var("reg[%s]" % periods[t], ub=cap[t]) for t in range(T)]
    y = [m.var("ot[%s]" % periods[t], ub=ocap[t]) for t in range(T)]
    inv = [m.var("inv[%s]" % periods[t]) for t in range(T)]
    back = [m.var("back[%s]" % periods[t], ub=(H.INF if allow_bo else 0.0)) for t in range(T)]
    obj = H.qsum(rc[t] * x[t] + oc[t] * y[t] + hc[t] * inv[t] for t in range(T))
    if allow_bo:
        obj = obj + H.qsum(bcost * back[t] for t in range(T))
    unmet = [None] * T
    pen = None
    if elastic:
        pen = data.get("penalty")
        if pen is None or pen == "":
            big = max(rc + oc + hc + ([bcost] if bcost else []) + [1.0])
            pen = 1000.0 * big
            assumptions.append({"text": "Elastic penalty %g per unit of unmet demand or missing final stock (1000 x largest unit cost)." % pen, "affects_answer": True})
        pen = float(pen)
    for t in range(T):
        # Variables on the left, constants on the right: with a float constant
        # inside the left side (period 1 initial stock) highspy flipped the row
        # and its dual came back with the wrong sign.
        lhs = x[t] + y[t] - inv[t] + back[t]
        if t:
            lhs = lhs + inv[t - 1] - back[t - 1]
        if elastic:
            unmet[t] = m.var("unmet[%s]" % periods[t], slack=True)
            lhs = lhs + unmet[t]
            obj = obj + pen * unmet[t]
        m.con("balance[%s]" % periods[t], lhs == d[t] - (0.0 if t else i0))
    fin = inv[T - 1]
    if elastic:
        sf = m.var("final_short", slack=True)
        fin = fin + sf
        obj = obj + pen * sf
    m.con("final inventory", fin >= ifin)
    if allow_bo:
        m.con("no backorder at end", back[T - 1] <= 0)
    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    P = periods
    sol = {"regular": {P[t]: m.value(x[t]) for t in range(T) if H.nz(m.value(x[t]))},
           "overtime": {P[t]: m.value(y[t]) for t in range(T) if H.nz(m.value(y[t]))},
           "end_inventory": {P[t]: m.value(inv[t]) for t in range(T) if H.nz(m.value(inv[t]))}}
    if allow_bo:
        sol["backorder"] = {P[t]: m.value(back[t]) for t in range(T) if H.nz(m.value(back[t]))}
    if elastic:
        um = {P[t]: m.value(unmet[t]) for t in range(T) if H.nz(m.value(unmet[t]), 1e-7)}
        if um:
            sol["unmet_demand"] = um
            warnings.append("Demand cannot all be met; short by " + ", ".join("%s: %.4g" % kv for kv in um.items()) + ".")
        if H.nz(m.value(sf), 1e-7):
            sol["final_inventory_shortfall"] = m.value(sf)
            warnings.append("Final inventory target missed by %.4g." % m.value(sf))
    sol = {k: v for k, v in sol.items() if v}
    binding, duals = m.binding_and_duals()
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="cost")
