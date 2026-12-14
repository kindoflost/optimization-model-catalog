"""Bin packing MILP: fewest bins (boxes, trucks, pallets, disks, time slots) of
one capacity that hold all items, by size only (1-D). Items can have a
quantity. Steps: first-fit-decreasing (FFD); if FFD is above the lower bound,
column generation over packing patterns (items grouped by size; dynamic-program
pricing when sizes are whole numbers), proven optimal when it reaches its
rounded-up LP bound; otherwise an assignment MILP warm-started
from the best packing found, with the column-generation bound.
solve(data) -> contract dict (see _highs.py)."""
import math, time
import numpy as np
import highspy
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


def _cg(sizes, dem, cap, deadline, start=None):
    """Column generation over bin patterns for size classes. Returns
    (patterns, integer counts, LP bound or None)."""
    K = len(sizes)
    scale = None  # whole-number grid for the DP pricing (sizes with up to 4 decimals)
    for d in range(5):
        f = 10 ** d
        if all(abs(v * f - round(v * f)) < 1e-7 for v in sizes + [cap]):
            scale = f
            break
    copies = sum(min(dem[k], int(cap // sizes[k])) for k in range(K))
    ints = scale is not None and cap * scale * max(copies, 1) <= 5e7
    pats = [[min(dem[k], int(cap // sizes[k])) if j == k else 0 for j in range(K)] for k in range(K)]
    for p in start or []:
        if p not in pats:
            pats.append(p)
    lp, lp_done, bound = None, False, None
    # persistent LP master: rows = size classes (cover demand), columns = patterns
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.addRows(K, np.array(dem, dtype=float), np.full(K, highspy.kHighsInf), 0,
              np.array([], dtype=np.int32), np.array([], dtype=np.int32), np.array([], dtype=float))

    def add(p):
        idx = np.array([k for k in range(K) if p[k]], dtype=np.int32)
        h.addCol(1.0, 0.0, highspy.kHighsInf, len(idx), idx, np.array([float(p[k]) for k in idx]))
    for p in pats:
        add(p)
    while time.time() < deadline:
        h.setOptionValue("time_limit", max(1.0, deadline - time.time()))
        h.run()
        if h.modelStatusToString(h.getModelStatus()) != "Optimal":
            break
        pi = [max(0.0, v) for v in h.getSolution().row_dual]
        lp = h.getInfo().objective_function_value
        if ints:  # bounded knapsack DP (numpy, 0/1 copies) over the scaled capacity
            C = int(round(cap * scale))
            best = np.zeros(C + 1)
            steps = []
            for k in range(K):
                w = int(round(sizes[k] * scale))
                if pi[k] <= 1e-12:
                    continue
                for _ in range(min(dem[k], C // w)):
                    cand = best[:C + 1 - w] + pi[k]
                    mask = cand > best[w:] + 1e-12
                    best[w:][mask] = cand[mask]
                    steps.append((k, w, mask))
            val = float(best[C])
            new = [0] * K
            c = C
            for k, w, mask in reversed(steps):
                if c >= w and mask[c - w]:
                    new[k] += 1
                    c -= w
        else:
            kn = H.Model(max(1.0, deadline - time.time()))
            a = [kn.var("a%d" % k, ub=min(dem[k], int(cap // sizes[k])), integer=True) for k in range(K)]
            kn.con("cap", H.qsum(sizes[k] * a[k] for k in range(K)) <= cap)
            if kn.solve(H.qsum(pi[k] * a[k] for k in range(K)), "max") != "optimal":
                break
            val = kn.objective()
            new = [int(round(kn.value(a[k]))) for k in range(K)]
        if val <= 1 + 1e-9 or new in pats:
            lp_done = True
            break
        if math.ceil(lp / val - 1e-6) >= math.ceil(lp - 1e-6):
            # Farley bound: LP optimum >= lp / val, so its round-up is already known
            bound = math.ceil(lp - 1e-6)
            break
        pats.append(new)
        add(new)
    if lp is not None and lp_done:
        bound = math.ceil(lp - 1e-6)
    m = H.Model(max(1.0, deadline - time.time()))
    x = [m.var("p%d" % i, integer=True) for i in range(len(pats))]
    for k in range(K):
        m.con("d%d" % k, H.qsum(p[k] * x[i] for i, p in enumerate(pats) if p[k]) >= dem[k])
    if m.solve(H.qsum(x), "min") not in ("optimal", "time_limit"):
        return pats, None, bound
    return pats, [int(round(m.value(v))) for v in x], bound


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
    t0 = time.time()
    tl = float(min(float(opts.get("time_limit", 30)), 60.0))
    lb = math.ceil(sum(S[n] * Q[n] for n in S) / cap - 1e-9)
    lb = max(lb, int(sum(Q[n] for n in S if S[n] > cap / 2 + 1e-9)))  # big items need a bin each
    ffd = _ffd(S, Q, cap)
    best = ffd
    if len(ffd) == lb:
        sol = _pack(ffd)
        sol["lower_bound"] = lb
        return H.result("optimal", float(len(ffd)), sol, [], {}, warnings + ["First-fit-decreasing already reaches the lower bound, so it is optimal."], assumptions)
    # column generation over size classes (bins = patterns)
    sizes = sorted(set(S.values()), reverse=True)
    names = {v: [n for n in S if S[n] == v] for v in sizes}
    dem = [int(sum(Q[n] for n in names[v])) for v in sizes]
    cls = {v: k for k, v in enumerate(sizes)}
    start = []
    for _, cont in ffd:
        p = [0] * len(sizes)
        for n, c in cont.items():
            p[cls[S[n]]] += c
        start.append(p)
    pats, cnt, bound = _cg(sizes, dem, cap, t0 + 0.6 * tl, start)
    if cnt is not None:
        if bound:
            lb = max(lb, bound)
        pool = {v: [n for n in names[v] for _ in range(int(Q[n]))] for v in sizes}
        bins = []
        for p, c in zip(pats, cnt):
            for _ in range(c):
                cont = {}
                for k, q in enumerate(p):
                    for _ in range(q):
                        if pool[sizes[k]]:
                            n = pool[sizes[k]].pop()
                            cont[n] = cont.get(n, 0) + 1
                if cont:
                    bins.append([sum(S[n] * c2 for n, c2 in cont.items()), cont])
        if len(bins) < len(best):
            best = bins
        if len(best) <= lb:
            sol = _pack(best)
            sol["lower_bound"] = lb
            return H.result("optimal", float(len(best)), sol, [], {}, warnings + ["Proven optimal: %d bins equals the column-generation lower bound." % len(best)], assumptions)
    B = len(best)
    left = tl - (time.time() - t0)
    if B * len(S) > 30000 or left < 1.0:
        sol = _pack(best)
        sol["lower_bound"] = lb
        return H.result("time_limit", float(B), sol, [], {}, warnings + ["Not proven optimal: %d bins found, at least %d needed (too large or too little time left for the exact check)." % (B, lb)], assumptions)
    m = H.Model(left, opts.get("mip_rel_gap", 1e-4))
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
    # warm start from the best packing found
    start = [0.0] * m.h.getNumCol()
    for b, (_, cont) in enumerate(best):
        start[y[b].index] = 1.0
        for n, c in cont.items():
            start[x[n, b].index] = float(c)
    hs = highspy.HighsSolution()
    hs.col_value = start
    m.h.setSolution(hs)
    status = m.solve(H.qsum(y), "min")
    if status == "time_limit" and m.h.getInfo().primal_solution_status != 2:
        sol = _pack(best)
        sol["lower_bound"] = lb
        return H.result("time_limit", float(B), sol, [], {}, warnings + ["Time limit reached; showing the best packing found (%d bins, at least %d needed)." % (B, lb)], assumptions)
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    bins = []
    for b in range(B):
        if m.value(y[b]) > 0.5:
            cont = {n: int(round(m.value(x[n, b]))) for n in S if m.value(x[n, b]) > 0.5}
            if cont:
                bins.append([sum(S[n] * c for n, c in cont.items()), cont])
    if len(bins) > len(best):
        bins = best
    sol = _pack(bins)
    sol["lower_bound"] = lb
    if status == "time_limit":
        bound = max(lb, math.ceil(m.h.getInfo().mip_dual_bound - 1e-6))
        if len(bins) <= bound:
            status = "optimal"
        else:
            warnings.append("Time limit reached: %d bins found, at least %d needed; not proven optimal." % (len(bins), bound))
    return H.result(status, float(len(bins)), sol, [], {}, warnings, assumptions)
