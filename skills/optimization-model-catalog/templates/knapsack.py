"""0-1 knapsack / capital budgeting MILP: pick items (projects) to maximise total
value within one capacity or several budgets (e.g. one per year), with optional
fixed choices, 'A requires B' and 'at most one of' rules.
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
    items = data.get("items") or []
    if not items:
        return H.result("error", warnings=["Need items, each with a name, value and weight (or use per budget)."])
    budgets = data.get("budgets")
    single = budgets in (None, "", [])
    if single:
        cap = data.get("capacity")
        if cap in (None, ""):
            return H.result("error", warnings=["Missing input: capacity (one limit) or budgets (list of {name, limit})."])
        budgets = [{"name": "capacity", "limit": cap}]
    R = {}
    for b in budgets:
        R[b.get("name")] = _f(b.get("limit"), "limit of budget '%s'" % b.get("name"), missing)
    if len(R) != len(budgets):
        return H.result("error", warnings=["Budget names must be unique."])
    V, U, zero_use = {}, {}, []
    for it in items:
        n = it.get("name")
        V[n] = _f(it.get("value"), "value of '%s'" % n, missing)
        U[n] = {}
        if single:
            U[n]["capacity"] = _f(it.get("weight", (it.get("use") or {}).get("capacity")), "weight of '%s'" % n, missing)
        else:
            use = it.get("use") or {}
            for r in R:
                if use.get(r) in (None, ""):
                    U[n][r] = 0.0
                    zero_use.append("%s/%s" % (n, r))
                else:
                    U[n][r] = _f(use[r], "use of budget '%s' by '%s'" % (r, n), missing)
            extra = set(use) - set(R)
            if extra:
                warnings.append("Item '%s' names unknown budget(s) %s: ignored." % (n, ", ".join(sorted(map(str, extra)))))
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(V) != len(items):
        return H.result("error", warnings=["Item names must be unique."])
    if zero_use:
        assumptions.append({"text": "No amount given for %s: taken as 0 (the item uses none of that budget)." % ", ".join(zero_use), "affects_answer": True})
    fixed = data.get("fixed") or {}
    requires = data.get("requires") or []
    excl = data.get("mutually_exclusive") or []
    unknown = [n for n in fixed if n not in V] + [n for pair in requires for n in pair if n not in V] + \
              [n for grp in excl for n in grp if n not in V]
    if unknown:
        return H.result("error", warnings=["Rules name unknown item(s): " + ", ".join(sorted(set(map(str, unknown)))) + "."])
    if any(len(p) != 2 for p in requires):
        return H.result("error", warnings=["Each 'requires' rule must be [item, item it needs]."])
    for n in V:
        if V[n] < 0 or any(u < 0 for u in U[n].values()):
            warnings.append("Item '%s' has a negative value or use; check the data." % n)
        for r, u in U[n].items():
            if u > R[r] + 1e-9:
                warnings.append("Item '%s' alone uses %g of '%s' (limit %g): it can never be picked%s." % (n, u, r, R[r], " unless elastic" if fixed.get(n) else ""))
    for r in R:
        if sum(U[n][r] for n in V) <= R[r] + 1e-9:
            warnings.append("Everything fits in '%s' (total use %g <= %g): that limit does not matter." % (r, sum(U[n][r] for n in V), R[r]))
    assumptions.append({"text": "Each item is all-or-nothing and can be picked at most once; values simply add up (no synergies).", "affects_answer": True})

    elastic = bool(data.get("elastic", False))
    pen = None
    if elastic:
        pen = opts.get("penalty")
        if pen in (None, ""):
            pen = 1000.0 * max([abs(v) for v in V.values()] + [1.0])
            assumptions.append({"text": "Elastic: going over a budget costs %g per unit (1000 x the largest item value)." % pen, "affects_answer": True})
        pen = float(pen)
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = {n: m.var("pick[%s]" % n, binary=True) for n in V}
    over = {}
    obj = H.qsum(V[n] * x[n] for n in V)
    for r in R:
        lhs = H.qsum(U[n][r] * x[n] for n in V)
        if elastic:
            over[r] = m.var("over[%s]" % r)
            lhs = lhs - over[r]
            obj = obj - pen * over[r]
        m.con("budget[%s]" % r, lhs <= R[r])
    for n, v in fixed.items():
        m.con("fixed[%s]" % n, x[n] == (1 if v in (1, True, "1", "yes", "in") else 0))
    for a, b in requires:
        m.con("requires[%s needs %s]" % (a, b), x[a] - x[b] <= 0)
    for k, grp in enumerate(excl):
        m.con("at_most_one[%d: %s]" % (k + 1, ", ".join(grp)), H.qsum(x[n] for n in grp) <= 1)
    status = m.solve(obj, "max")
    if status not in ("optimal", "time_limit"):
        if status == "infeasible":
            warnings.append("Infeasible: the fixed items and rules cannot all hold within the budgets. Set elastic: true to see which budget must stretch.")
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    pick = [n for n in V if m.value(x[n]) > 0.5]
    used = {r: sum(U[n][r] for n in pick) for r in R}
    sol = {"selected": pick, "not_selected": [n for n in V if n not in pick],
           "budget_used": used, "budget_left": {r: R[r] - used[r] for r in R},
           "total_value": sum(V[n] for n in pick)}
    if elastic:
        ov = {r: m.value(over[r]) for r in R if H.nz(m.value(over[r]), 1e-6)}
        if ov:
            sol["over_budget"] = ov
            warnings.append("Budgets exceeded: " + ", ".join("%s by %g" % kv for kv in ov.items()) + ".")
    if status == "time_limit":
        warnings.append("Time limit reached: this is the best selection found, not proven optimal; the best possible is at most %g." % m.h.getInfo().mip_dual_bound)
    binding = [b for b in m.binding_and_duals()[0] if b.startswith("budget")]
    return H.result(status, sol["total_value"], sol, binding, {}, warnings, assumptions, model=m, options=opts)
