"""p-median MILP: choose exactly p sites, assign each customer to one open
site, minimise total demand-weighted distance (or travel time / cost).
solve(data) -> contract dict (see _highs.py)."""
import time
import numpy as np
import highspy
import _highs as H


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return "bad"


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    sites = data.get("sites") or []
    custs = data.get("customers") or []
    dist = data.get("distance") or {}
    p = _num(data.get("p"))
    if not sites or not custs or not dist:
        return H.result("error", warnings=["Need sites (names), customers (name, weight), distance[site][customer] and p (how many sites to open)."])
    if p in (None, "bad"):
        return H.result("error", warnings=["Missing input: p (how many sites to open)."])
    if p != int(p) or p < 1 or p > len(sites):
        return H.result("error", warnings=["p must be a whole number between 1 and the number of sites (%d); got %r." % (len(sites), data.get("p"))])
    p = int(p)
    S = [s.get("name") if isinstance(s, dict) else s for s in sites]
    W, no_w = {}, []
    for c in custs:
        n = c.get("name") if isinstance(c, dict) else c
        w = _num(c.get("weight", c.get("demand"))) if isinstance(c, dict) else None
        if w == "bad":
            missing.append("weight of customer '%s'" % n)
        if w is None:
            w = 1.0
            no_w.append(n)
        W[n] = w
    if missing:
        return H.result("error", warnings=["Invalid input: " + "; ".join(missing)])
    if len(set(S)) != len(S) or len(W) != len(custs):
        return H.result("error", warnings=["Site and customer names must be unique."])
    if no_w:
        assumptions.append({"text": "Weight (demand / population) not given for %d customer(s): each counts as 1." % len(no_w), "affects_answer": True})
    A, bad, n_forbid = {}, [], 0
    for s in S:
        row = dist.get(s) or {}
        for c in W:
            v = _num(row.get(c))
            if v == "bad":
                bad.append("distance[%s][%s]" % (s, c))
            elif v is None:
                n_forbid += 1
            else:
                A[s, c] = v
    if bad:
        return H.result("error", warnings=["Distance is not a number: " + ", ".join(bad)])
    if n_forbid:
        assumptions.append({"text": "%d site-customer pairs have no distance: treated as NOT allowed." % n_forbid, "affects_answer": True})
    fixed = set(data.get("must_open") or [])
    if any(s not in S for s in fixed):
        return H.result("error", warnings=["must_open names unknown sites."])
    if len(fixed) > p:
        return H.result("error", warnings=["must_open has %d sites but p = %d." % (len(fixed), p)])
    orph = [c for c in W if not any((s, c) in A for s in S)]
    if orph:
        return H.result("error", warnings=["No site has a distance to: " + ", ".join(map(str, orph))])
    if any(v < 0 for v in list(A.values()) + list(W.values())):
        warnings.append("Some distances or weights are negative.")
    # Classic strong model, built in bulk with numpy (one addCols/addRows call):
    # building ~n^2 rows one by one in Python took longer than the solve itself.
    Sc = {c: [s for s in S if (s, c) in A] for c in W}
    ws = _swap_heuristic(S, W, A, Sc, p, fixed, float(opts.get("time_limit", 30)))
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    h = m.h
    nS = len(S)
    si = {s: k for k, s in enumerate(S)}
    pairs = list(A)
    nP = len(pairs)
    cost = np.concatenate([np.zeros(nS), np.array([W[c] * A[s, c] for (s, c) in pairs], dtype=float)])
    lb = np.array([1.0 if s in fixed else 0.0 for s in S] + [0.0] * nP)
    ub = np.ones(nS + nP)
    h.addCols(nS + nP, cost, lb, ub, 0, np.zeros(0, np.int32), np.zeros(0, np.int32), np.zeros(0))
    h.changeColsIntegrality(nS, np.arange(nS, dtype=np.int32), np.ones(nS, dtype=np.uint8))
    m.is_mip = True
    xi = {k: nS + j for j, k in enumerate(pairs)}
    # rows: p | assign per customer | link per pair
    starts, idx, val, lo, up = [0], list(range(nS)), [1.0] * nS, [p], [p]
    starts.append(len(idx))
    byc = {c: [] for c in W}
    for k in pairs:
        byc[k[1]].append(xi[k])
    for c in W:
        idx.extend(byc[c]); val.extend([1.0] * len(byc[c])); lo.append(1.0); up.append(1.0)
        starts.append(len(idx))
    starts.pop()
    link_start = len(starts)
    sx = np.fromiter((xi[k] for k in pairs), dtype=np.int32, count=nP)
    sy = np.fromiter((si[k[0]] for k in pairs), dtype=np.int32, count=nP)
    head = np.array(idx, dtype=np.int32)
    li = np.empty(2 * nP, dtype=np.int32); li[0::2] = sx; li[1::2] = sy
    lv = np.empty(2 * nP); lv[0::2] = 1.0; lv[1::2] = -1.0
    all_starts = np.concatenate([np.array(starts, dtype=np.int32), len(head) + 2 * np.arange(nP, dtype=np.int32)])
    all_idx = np.concatenate([head, li])
    all_val = np.concatenate([np.array(val), lv])
    all_lo = np.concatenate([np.array(lo, dtype=float), np.full(nP, -H.INF)])
    all_up = np.concatenate([np.array(up, dtype=float), np.zeros(nP)])
    h.addRows(len(all_lo), all_lo, all_up, len(all_idx), all_starts, all_idx, all_val)
    if ws is not None:
        h.setSolution(nS, np.arange(nS, dtype=np.int32), np.array([1.0 if s in ws else 0.0 for s in S]))
    h.changeObjectiveSense(highspy.ObjSense.kMinimize)
    h.run()
    st = h.modelStatusToString(h.getModelStatus())
    status = H._STATUS.get(st, "error")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    if status == "time_limit" and h.getInfo().primal_solution_status != 2:
        return H.result("time_limit", warnings=warnings + ["Time limit reached before any plan was found."], assumptions=assumptions)
    colv = np.array(h.getSolution().col_value)
    opened = [s for s in S if colv[si[s]] > 0.5]
    oset = set(opened)
    assign = {c: min((s for s in Sc[c] if s in oset), key=lambda s: A[s, c]) for c in W}
    d = [A[assign[c], c] for c in W]
    tw = sum(W.values())
    sol = {"open": opened, "assign": assign,
           "average_distance": (sum(W[c] * A[assign[c], c] for c in W) / tw) if tw else None,
           "max_distance": max(d)}
    if status == "time_limit":
        warnings.append("Time limit reached: best plan found, not proven optimal.")
    return H.result(status, sum(W[c] * A[assign[c], c] for c in W), sol, [], {}, warnings, assumptions)


def _swap_heuristic(S, W, A, Sc, p, fixed, time_limit):
    """Greedy add + best-improvement swaps (Teitz-Bart style) for a warm start.
    Uses at most ~10% of the time limit. Returns a set of p sites or None."""
    t0 = time.time()
    budget = max(0.5, 0.1 * time_limit)
    cs = list(W)
    si = {s: k for k, s in enumerate(S)}
    big = 1e18
    d = np.full((len(S), len(cs)), big)
    for j, c in enumerate(cs):
        for s in Sc[c]:
            d[si[s], j] = A[s, c]
    w = np.array([W[c] for c in cs], dtype=float)
    if np.any(w < 0) or np.any(d[d < big] < 0):
        return None
    open_ = [si[s] for s in fixed]
    cur = d[open_].min(axis=0) if open_ else np.full(len(cs), big)
    while len(open_) < p:
        cand = [k for k in range(len(S)) if k not in open_]
        costs = (np.minimum(d[cand], cur) * w).sum(axis=1)
        k = cand[int(np.argmin(costs))]
        open_.append(k)
        cur = np.minimum(cur, d[k])
    fixed_i = {si[s] for s in fixed}
    def total(o):
        return float((d[o].min(axis=0) * w).sum())
    best = total(open_)
    improved = True
    while improved and time.time() - t0 < budget:
        improved = False
        o = np.array(open_)
        sub = d[o]
        order = np.argsort(sub, axis=0)
        b1 = sub[order[0], np.arange(len(cs))]
        b2 = sub[order[1], np.arange(len(cs))] if len(o) > 1 else np.full(len(cs), big)
        n1 = o[order[0]]
        closed = [k for k in range(len(S)) if k not in set(open_)]
        bestmove = None
        for t in closed:
            dt = d[t]
            for pos, s in enumerate(open_):
                if s in fixed_i:
                    continue
                rest = np.where(n1 == s, b2, b1)
                c = float((np.minimum(dt, rest) * w).sum())
                if c < best - 1e-9:
                    best, bestmove = c, (pos, t)
            if time.time() - t0 > budget:
                break
        if bestmove:
            open_[bestmove[0]] = bestmove[1]
            improved = True
    if best >= big:
        return None
    return {S[k] for k in open_}
