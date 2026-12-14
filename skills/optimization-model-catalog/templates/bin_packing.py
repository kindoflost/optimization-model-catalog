"""Bin packing MILP: fewest bins (boxes, trucks, pallets, disks, time slots) of
one capacity that hold all items, by size only (1-D). Items can have a
quantity. First-fit-decreasing gives the starting bound and a fallback.
solve(data) -> contract dict (see _highs.py)."""
import math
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


def _ffd(S, Q, cap):
    units = sorted(((S[n], n) for n in S for _ in range(int(Q[n]))), reverse=True)
    bins = []  # [used, {name: count}]
    for s, n in units:
        for b in bins:
            if b[0] + s <= cap + 1e-9:
                b[0] += s
                b[1][n] = b[1].get(n, 0) + 1
                break
        else:
            bins.append([s, {n: 1}])
    return bins


def _pack(bins):
    return {"bins": {"Bin %d" % (k + 1): b[1] for k, b in enumerate(bins)},
            "fill": {"Bin %d" % (k + 1): b[0] for k, b in enumerate(bins)},
            "bins_used": len(bins)}


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    items = data.get("items") or []
    cap = _f(data.get("bin_capacity", data.get("capacity")), "bin_capacity", missing)
    if not items:
        return H.result("error", warnings=["Need items (name, size, optional quantity) and bin_capacity."])
    S, Q = {}, {}
    for it in items:
        n = it.get("name")
        S[n] = _f(it.get("size"), "size of '%s'" % n, missing)
        Q[n] = _f(it.get("quantity"), "quantity of '%s'" % n, missing, optional=True, default=1.0)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(S) != len(items):
        return H.result("error", warnings=["Item names must be unique."])
    if cap <= 0:
        return H.result("error", warnings=["bin_capacity must be positive."])
    for n in S:
        if S[n] <= 0 or Q[n] < 0 or Q[n] != int(Q[n]):
            return H.result("error", warnings=["Item '%s' needs a positive size and a whole, non-negative quantity." % n])
        if S[n] > cap + 1e-9:
            return H.result("infeasible", warnings=["Item '%s' (size %g) is bigger than a bin (%g): it can never be packed. Split it or use bigger bins." % (n, S[n], cap)])
    S = {n: S[n] for n in S if Q[n] > 0}
    if not S:
        return H.result("optimal", 0.0, {"bins": {}, "fill": {}, "bins_used": 0, "lower_bound": 0}, warnings=warnings)
    assumptions.append({"text": "Only size counts (one dimension): items fit if their sizes add up to the bin capacity; shape, weight limits and stacking are ignored.", "affects_answer": True})
    lb = math.ceil(sum(S[n] * Q[n] for n in S) / cap - 1e-9)
    ffd = _ffd(S, Q, cap)
    B = len(ffd)
    if B == lb:
        sol = _pack(ffd)
        sol["lower_bound"] = lb
        return H.result("optimal", float(B), sol, [], {}, warnings + ["First-fit-decreasing already reaches the lower bound (total size / capacity), so it is optimal."], assumptions)
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    y = [m.var("use[Bin %d]" % (b + 1), binary=True) for b in range(B)]
    x = {(n, b): m.var("put[%s in Bin %d]" % (n, b + 1), ub=min(Q[n], math.floor(cap / S[n] + 1e-9)), integer=True)
         for n in S for b in range(B)}
    for n in S:
        m.con("all[%s]" % n, H.qsum(x[n, b] for b in range(B)) == Q[n])
    for b in range(B):
        m.con("capacity[Bin %d]" % (b + 1), H.qsum(S[n] * x[n, b] for n in S) - cap * y[b] <= 0)
        if b:
            m.con("order[Bin %d]" % (b + 1), y[b] - y[b - 1] <= 0)
    m.con("lower_bound", H.qsum(y) >= lb)
    status = m.solve(H.qsum(y), "min")
    if status == "time_limit" and m.h.getInfo().primal_solution_status != 2:
        sol = _pack(ffd)
        sol["lower_bound"] = lb
        return H.result("time_limit", float(B), sol, [], {}, warnings + ["Time limit reached before the solver beat first-fit-decreasing; showing that packing (%d bins, at least %d needed)." % (B, lb)], assumptions)
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions)
    bins = []
    for b in range(B):
        if m.value(y[b]) > 0.5:
            cont = {n: int(round(m.value(x[n, b]))) for n in S if m.value(x[n, b]) > 0.5}
            if cont:
                bins.append([sum(S[n] * c for n, c in cont.items()), cont])
    sol = _pack(bins)
    sol["lower_bound"] = lb
    if status == "time_limit":
        warnings.append("Time limit reached: %d bins found, at least %d needed; not proven optimal." % (len(bins), max(lb, math.ceil(m.h.getInfo().mip_dual_bound - 1e-6))))
    return H.result(status, float(len(bins)), sol, [], {}, warnings, assumptions)
