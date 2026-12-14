"""Workforce planning MILP: how many workers to employ each period (hire/fire),
with overtime and optional inventory of labor-hours (made-ahead work).
Workers are whole people.  solve(data) -> contract dict (see _highs.py)."""
import _highs as H


def _vec(v, T, name, missing, warnings):
    if v is None or v == "" or v == []:
        missing.append(name)
        return None
    if not isinstance(v, (list, tuple)):
        v = [v] * T
    if len(v) != T:
        warnings.append("%s has %d values but there are %d periods." % (name, len(v), T))
        return None
    try:
        return [float(e) for e in v]
    except (TypeError, ValueError):
        missing.append("%s (not all numbers)" % name)
        return None


def _opt(v):
    return None if v is None or v == "" else float(v)


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    dem = data.get("demand_hours")
    if not dem or not isinstance(dem, list):
        return H.result("error", warnings=["Missing input: demand_hours (labor-hours needed, one value per period)."])
    T = len(dem)
    periods = data.get("periods") or ["P%d" % (t + 1) for t in range(T)]
    if len(periods) != T:
        return H.result("error", warnings=["periods has %d names but demand_hours has %d values." % (len(periods), T)])
    if not data.get("periods"):
        assumptions.append({"text": "Periods named P1..P%d." % T, "affects_answer": False})
    D = _vec(dem, T, "demand_hours", missing, warnings)
    hrs = _vec(data.get("hours_per_worker"), T, "hours_per_worker (regular hours one worker gives per period)", missing, warnings)
    wage = _vec(data.get("regular_wage"), T, "regular_wage (cost of one worker per period)", missing, warnings)
    hire = _vec(data.get("hire_cost"), T, "hire_cost", missing, warnings)
    fire = _vec(data.get("fire_cost"), T, "fire_cost", missing, warnings)
    w0 = _opt(data.get("initial_workers"))
    if w0 is None:
        missing.append("initial_workers")
    if missing or any("values but" in w for w in warnings):
        return H.result("error", warnings=warnings + (["Missing or invalid input: " + "; ".join(missing)] if missing else []))
    otw = data.get("overtime_wage")
    otmax = data.get("max_overtime_hours")
    if otw in (None, "") or otmax in (None, ""):
        otw_v, otmax_v = [0.0] * T, [0.0] * T
        if (otw not in (None, "")) != (otmax not in (None, "")):
            warnings.append("Overtime needs both overtime_wage (per hour) and max_overtime_hours (per worker per period); overtime is switched off.")
        assumptions.append({"text": "No overtime available.", "affects_answer": True})
    else:
        otw_v = _vec(otw, T, "overtime_wage", missing, warnings)
        otmax_v = _vec(otmax, T, "max_overtime_hours", missing, warnings)
        if missing or otw_v is None or otmax_v is None:
            return H.result("error", warnings=warnings + ["Missing or invalid input: " + "; ".join(missing)])
    integer = data.get("integer_workers", True)
    integer = bool(integer)
    if not integer:
        assumptions.append({"text": "Fractional workers allowed (integer_workers=false); round the answer for real use.", "affects_answer": True})
    minw, maxw = _opt(data.get("min_workers")), _opt(data.get("max_workers"))
    maxh, maxf = _opt(data.get("max_hire_per_period")), _opt(data.get("max_fire_per_period"))
    wfin = _opt(data.get("final_workers_min"))
    inv = data.get("inventory") or {}
    use_inv = bool(inv.get("allowed", False))
    hold, i0, ifin = None, 0.0, 0.0
    if use_inv:
        hold = _vec(inv.get("holding_cost"), T, "inventory.holding_cost (per labor-hour carried per period)", missing, warnings)
        if missing or hold is None:
            return H.result("error", warnings=warnings + ["Missing or invalid input: " + "; ".join(missing)])
        i0 = _opt(inv.get("initial"))
        ifin = _opt(inv.get("final_min"))
        if i0 is None:
            i0 = 0.0
            assumptions.append({"text": "Initial stock of labor-hours not given: 0.", "affects_answer": True})
        if ifin is None:
            ifin = 0.0
            assumptions.append({"text": "Final stock of labor-hours not required (>= 0).", "affects_answer": True})
    else:
        assumptions.append({"text": "No inventory: each period's work must be done in that period.", "affects_answer": True})
    elastic = bool(data.get("elastic", False))
    for name, vals in (("demand_hours", D), ("hours_per_worker", hrs), ("regular_wage", wage), ("hire_cost", hire), ("fire_cost", fire), ("overtime_wage", otw_v), ("max_overtime_hours", otmax_v)):
        if any(v < 0 for v in vals):
            warnings.append("%s has a negative value." % name)
    if w0 < 0:
        warnings.append("initial_workers is negative.")
    if integer and abs(w0 - round(w0)) > 1e-9:
        warnings.append("initial_workers is not a whole number.")
    if minw is not None and maxw is not None and minw > maxw:
        return H.result("infeasible", warnings=warnings + ["min_workers is above max_workers."])
    if maxw is not None:
        for t in range(T):
            best = maxw * (hrs[t] + otmax_v[t])
            if not use_inv and best < D[t] - 1e-9:
                warnings.append("In %s even %g workers with full overtime give %g hours, below the %g needed." % (periods[t], maxw, best, D[t]))
    if maxh is not None and maxw is None and not use_inv:
        run = w0
        for t in range(T):
            run += maxh
            if run * (hrs[t] + otmax_v[t]) < D[t] - 1e-9:
                warnings.append("In %s hiring limits (%g per period from %g workers) cannot reach the %g hours needed." % (periods[t], maxh, w0, D[t]))
                break
    pen = None
    if elastic:
        pen = _opt(data.get("penalty"))
        if pen is None:
            big = max(otw_v + [w / max(1.0, h) for w, h in zip(wage, hrs)] + [1.0])
            pen = 1000.0 * big
            assumptions.append({"text": "Elastic penalty %g per labor-hour of unmet work (1000 x highest hourly cost)." % pen, "affects_answer": True})

    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    W = [m.var("workers[%s]" % periods[t], lb=(minw or 0.0), ub=(maxw if maxw is not None else H.INF), integer=integer) for t in range(T)]
    Hh = [m.var("hire[%s]" % periods[t], ub=(maxh if maxh is not None else H.INF), integer=integer) for t in range(T)]
    F = [m.var("fire[%s]" % periods[t], ub=(maxf if maxf is not None else H.INF), integer=integer) for t in range(T)]
    OT = [m.var("overtime[%s]" % periods[t]) for t in range(T)]
    obj = H.qsum(wage[t] * W[t] + hire[t] * Hh[t] + fire[t] * F[t] + otw_v[t] * OT[t] for t in range(T))
    if use_inv:
        Iv = [m.var("stock[%s]" % periods[t]) for t in range(T)]
        obj = obj + H.qsum(hold[t] * Iv[t] for t in range(T))
        Pr = [m.var("work_done[%s]" % periods[t]) for t in range(T)]
    unmet = [None] * T
    for t in range(T):
        # Variables left, constants right (a float constant on the left made
        # highspy flip the period-1 row and its dual sign).
        if t:
            m.con("headcount[%s]" % periods[t], W[t - 1] + Hh[t] - F[t] - W[t] == 0)
        else:
            m.con("headcount[%s]" % periods[t], Hh[t] - F[t] - W[t] == -w0)
        m.con("overtime limit[%s]" % periods[t], OT[t] - otmax_v[t] * W[t] <= 0)
        avail = hrs[t] * W[t] + OT[t]
        if use_inv:
            m.con("hours available[%s]" % periods[t], Pr[t] - avail <= 0)
            lhs = Pr[t] - Iv[t]
            if t:
                lhs = lhs + Iv[t - 1]
            if elastic:
                unmet[t] = m.var("unmet[%s]" % periods[t], slack=True)
                lhs = lhs + unmet[t]
                obj = obj + pen * unmet[t]
            m.con("demand[%s]" % periods[t], lhs == D[t] - (0.0 if t else i0))
        else:
            if elastic:
                unmet[t] = m.var("unmet[%s]" % periods[t], slack=True)
                avail = avail + unmet[t]
                obj = obj + pen * unmet[t]
            m.con("demand[%s]" % periods[t], avail >= D[t])
    if use_inv:
        m.con("final stock", Iv[T - 1] >= ifin)
    if wfin is not None:
        m.con("final workers", W[T - 1] >= wfin)
    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        if status == "infeasible":
            warnings.append("No staffing plan meets demand within the worker, hiring/firing and overtime limits; try elastic:true to see the shortfall.")
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    P = periods
    r = lambda v: round(v) if integer else v
    sol = {"workers": {P[t]: r(m.value(W[t])) for t in range(T) if H.nz(m.value(W[t]))},
           "hire": {P[t]: r(m.value(Hh[t])) for t in range(T) if H.nz(m.value(Hh[t]))},
           "fire": {P[t]: r(m.value(F[t])) for t in range(T) if H.nz(m.value(F[t]))},
           "overtime_hours": {P[t]: m.value(OT[t]) for t in range(T) if H.nz(m.value(OT[t]))}}
    if use_inv:
        sol["stock_hours"] = {P[t]: m.value(Iv[t]) for t in range(T) if H.nz(m.value(Iv[t]))}
    if elastic:
        um = {P[t]: m.value(unmet[t]) for t in range(T) if H.nz(m.value(unmet[t]), 1e-6)}
        if um:
            sol["unmet_hours"] = um
            warnings.append("Not all work can be covered; short (labor-hours): " + ", ".join("%s %.4g" % kv for kv in um.items()) + ".")
    if status == "time_limit":
        warnings.append("Time limit reached: best plan found, not proven optimal.")
    binding, duals = m.binding_and_duals()
    binding = [b for b in binding if not b.startswith("headcount")]
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="cost")
