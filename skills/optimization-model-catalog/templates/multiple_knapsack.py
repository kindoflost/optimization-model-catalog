"""Multiple knapsack MILP: put items into several containers (trucks, budgets,
machines) of limited capacity to maximise total value; each item goes into at
most one container (or exactly one with assign_all). Optional allowed
containers per item. solve(data) -> contract dict (see _highs.py)."""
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
    items = data.get("items") or []
    bags = data.get("knapsacks") or data.get("containers") or []
    if not items or not bags:
        return H.result("error", warnings=["Need items (name, value, weight) and knapsacks (name, capacity)."])
    assign_all = bool(data.get("assign_all", False))
    V, W, C = {}, {}, {}
    for it in items:
        n = it.get("name")
        W[n] = _f(it.get("weight"), "weight of '%s'" % n, missing)
        if assign_all and it.get("value") in (None, ""):
            V[n] = 0.0
        else:
            V[n] = _f(it.get("value"), "value of '%s'" % n, missing)
    for b in bags:
        C[b.get("name")] = _f(b.get("capacity"), "capacity of knapsack '%s'" % b.get("name"), missing)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(V) != len(items) or len(C) != len(bags):
        return H.result("error", warnings=["Item names and knapsack names must be unique."])
    allowed = data.get("allowed") or {}
    bad = [n for n in allowed if n not in V] + [b for lst in allowed.values() for b in lst if b not in C]
    if bad:
        return H.result("error", warnings=["'allowed' names unknown item(s) or knapsack(s): " + ", ".join(sorted(set(map(str, bad)))) + "."])
    A = {n: [b for b in C if b in allowed.get(n, C) and W[n] <= C[b] + 1e-9] for n in V}
    for n in V:
        if W[n] < 0 or V[n] < 0:
            warnings.append("Item '%s' has a negative value or weight; check the data." % n)
        if not A[n]:
            warnings.append("Item '%s' (weight %g) fits in no allowed knapsack." % (n, W[n]))
    if assign_all and any(it.get("value") in (None, "") for it in items):
        assumptions.append({"text": "assign_all is on and some items have no value: they count 0 (only fitting everything matters for them).", "affects_answer": False})
    tw, tc = sum(W.values()), sum(C.values())
    if assign_all and tw > tc + 1e-9:
        warnings.append("Total weight %g exceeds total capacity %g: not every item can be placed." % (tw, tc))
    assumptions.append({"text": "Each item is whole (not split) and goes into at most one knapsack; value does not depend on which knapsack." + (" Every item must be placed (assign_all)." if assign_all else " Items may be left out."), "affects_answer": True})

    elastic = bool(data.get("elastic", False)) and assign_all
    pen = None
    if elastic:
        pen = opts.get("penalty")
        if pen in (None, ""):
            pen = 1000.0 * max([abs(v) for v in V.values()] + [1.0])
            assumptions.append({"text": "Elastic: leaving an item out costs %g (1000 x the largest value)." % pen, "affects_answer": True})
        pen = float(pen)
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = {(n, b): m.var("put[%s in %s]" % (n, b), binary=True) for n in V for b in A[n]}
    out = {}
    obj = H.qsum(V[n] * x[n, b] for (n, b) in x)
    for n in V:
        lhs = H.qsum(x[n, b] for b in A[n]) if A[n] else None
        if elastic:
            out[n] = m.var("left_out[%s]" % n, ub=1)
            lhs = out[n] if lhs is None else lhs + out[n]
            obj = obj - pen * out[n]
        if lhs is None:
            if assign_all:
                return H.result("infeasible", warnings=warnings + ["Item '%s' cannot be placed anywhere; set elastic: true to leave it out." % n], assumptions=assumptions)
            continue
        m.con("once[%s]" % n, (lhs == 1) if assign_all else (lhs <= 1))
    for b in C:
        terms = [W[n] * x[n, b] for n in V if (n, b) in x]
        if terms:
            m.con("capacity[%s]" % b, H.qsum(terms) <= C[b])
    status = m.solve(obj, "max")
    if status not in ("optimal", "time_limit"):
        if status == "infeasible":
            warnings.append("Infeasible: not all items fit. Set elastic: true to see which to leave out.")
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    asg = {b: [n for n in V if (n, b) in x and m.value(x[n, b]) > 0.5] for b in C}
    placed = {n for lst in asg.values() for n in lst}
    sol = {"assignment": asg, "unassigned": [n for n in V if n not in placed],
           "load": {b: sum(W[n] for n in asg[b]) for b in C},
           "total_value": sum(V[n] for n in placed)}
    if elastic and sol["unassigned"]:
        warnings.append("Could not place: " + ", ".join(sol["unassigned"]) + ".")
    if status == "time_limit":
        warnings.append("Time limit reached: best packing found (value %g), not proven optimal; the best possible is at most %g." % (sol["total_value"], m.h.getInfo().mip_dual_bound))
    binding = [c for c in m.binding_and_duals()[0] if c.startswith("capacity")]
    return H.result(status, sol["total_value"], sol, binding, {}, warnings, assumptions, model=m, options=opts)
