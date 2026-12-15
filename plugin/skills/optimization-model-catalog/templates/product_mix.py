"""Product mix LP: choose how much of each product to make to maximise profit
subject to resource limits.  solve(data) -> contract dict (see _highs.py)."""
import _highs as H


def _num(v, what, missing):
    if v is None or v == "":
        missing.append(what)
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        missing.append(what + " (not a number: %r)" % (v,))
        return None


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    products = data.get("products") or []
    resources = data.get("resources") or []
    usage = data.get("usage") or {}
    if not products or not resources:
        return H.result("error", warnings=["Need at least one product and one resource."])
    integer = bool(data.get("integer_units", False))
    elastic = bool(data.get("elastic", False))

    P = {}
    for p in products:
        n = p.get("name")
        profit = _num(p.get("profit"), "profit of product '%s'" % n, missing)
        lo = _num(p.get("min", 0) or 0, "min of '%s'" % n, missing)
        hi = p.get("max")
        hi = None if hi in (None, "") else _num(hi, "max of '%s'" % n, missing)
        P[n] = (profit, lo, hi)
    R = {}
    for r in resources:
        R[r.get("name")] = _num(r.get("available"), "available amount of resource '%s'" % r.get("name"), missing)
    A = {}
    for rn in R:
        for pn in P:
            raw = (usage.get(rn) or {}).get(pn)
            if raw is None or raw == "":
                A[rn, pn] = 0.0
            else:
                A[rn, pn] = _num(raw, "usage of '%s' per unit of '%s'" % (rn, pn), missing)
    blanks = [(rn, pn) for rn in R for pn in P if (usage.get(rn) or {}).get(pn) in (None, "")]
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if blanks:
        assumptions.append({"text": "Usage left blank for %d resource/product pairs was taken as 0 (product does not use that resource)." % len(blanks),
                            "affects_answer": True})
    for rn, v in R.items():
        if v < 0:
            warnings.append("Resource '%s' has a negative amount available." % rn)
    for pn, (pr, lo, hi) in P.items():
        if any(A[rn, pn] < 0 for rn in R):
            warnings.append("Product '%s' has a negative usage (it would create a resource)." % pn)
        if hi is not None and hi < lo:
            warnings.append("Product '%s' has max below min." % pn)
        if pr < 0:
            warnings.append("Product '%s' has negative profit; it will be made only if forced by its minimum." % pn)
    if any(w for w in warnings if "max below min" in w):
        return H.result("infeasible", warnings=warnings, assumptions=assumptions)

    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = {pn: m.var("make[%s]" % pn, lb=lo, ub=(hi if hi is not None else H.INF), integer=integer)
         for pn, (pr, lo, hi) in P.items()}
    obj = H.qsum(P[pn][0] * x[pn] for pn in P)
    slack = {}
    if elastic:
        pen = _num(data.get("penalty"), "penalty", [])
        if pen is None:
            pen = 1000.0 * max([abs(P[pn][0]) for pn in P] + [1.0])
            assumptions.append({"text": "Elastic penalty set to %g per unit of resource overrun (1000 x largest profit), so overruns are used only if no plan fits." % pen,
                                "affects_answer": True})
        for rn in R:
            slack[rn] = m.var("over[%s]" % rn, lb=0.0, slack=True)
            obj = obj - pen * slack[rn]
    for rn in R:
        lhs = H.qsum(A[rn, pn] * x[pn] for pn in P)
        if elastic:
            lhs = lhs - slack[rn]
        m.con("capacity[%s]" % rn, lhs <= R[rn])
    status = m.solve(obj, "max")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    sol = {"make": {pn: m.value(x[pn]) for pn in P if H.nz(m.value(x[pn]))}}
    if elastic:
        over = {rn: m.value(slack[rn]) for rn in R if H.nz(m.value(slack[rn]), 1e-7)}
        if over:
            sol["resource_overrun"] = over
            warnings.append("No plan fits the stated limits; the answer exceeds: " +
                            ", ".join("%s by %.4g" % kv for kv in over.items()))
    binding, duals = m.binding_and_duals()
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="profit")
