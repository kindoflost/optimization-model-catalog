"""Maximal covering location (MCLP, MILP): open p sites to maximise the demand
that lies within a service distance/time of an open site.
solve(data) -> contract dict (_highs.py)."""
import numpy as np
import _highs as H


def _f(v, what, missing, optional=False, default=None):
    if v is None or v == "":
        if not optional:
            missing.append(what)
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        missing.append("%s (not a number: %r)" % (what, v))
        return default


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    pts = data.get("demand_points") or []
    sites = data.get("sites") or []
    if not pts or not sites:
        return H.result("error", warnings=["Need demand_points [{name, demand}] and sites [names or {name}]."])
    D = {}
    for q in pts:
        n = str(q.get("name"))
        if n in D:
            return H.result("error", warnings=["Demand point names must be unique ('%s')." % n])
        D[n] = _f(q.get("demand"), "demand of point '%s' (people, calls or sales to weigh it)" % n, missing)
    J = [str(s.get("name") if isinstance(s, dict) else s) for s in sites]
    if len(set(J)) != len(J):
        return H.result("error", warnings=["Site names must be unique."])
    must = [str(s.get("name")) for s in sites if isinstance(s, dict) and s.get("open")]
    p = data.get("p")
    budget = data.get("budget")
    cost = {}
    if budget not in (None, ""):
        budget = _f(budget, "budget", missing)
        for s in sites:
            n = str(s.get("name") if isinstance(s, dict) else s)
            cost[n] = _f(s.get("cost") if isinstance(s, dict) else None, "cost of site '%s' (budget given)" % n, missing)
    elif p in (None, ""):
        missing.append("p (how many sites to open) or budget with a cost per site")
    else:
        p = _f(p, "p", missing)
    # coverage: explicit lists, or distance matrix + max_distance
    cov = {}
    if data.get("covers"):
        for j in J:
            cov[j] = set(str(i) for i in (data["covers"].get(j) or []))
        assumptions.append({"text": "Coverage taken as given in 'covers' (which points each site reaches).", "affects_answer": False})
    else:
        dist = data.get("distance")
        S = data.get("max_distance")
        if not isinstance(dist, dict):
            missing.append("distance {site: {point: distance or time}} (or a 'covers' list per site)")
        S = _f(S, "max_distance (service standard, same unit as distance)", missing)
        if isinstance(dist, dict) and S is not None:
            nodist = []
            for j in J:
                row = dist.get(j) or {}
                cov[j] = set()
                for i in D:
                    d = row.get(i)
                    if d in (None, ""):
                        nodist.append("%s-%s" % (j, i))
                        continue
                    try:
                        if float(d) <= S:
                            cov[j].add(i)
                    except (TypeError, ValueError):
                        missing.append("distance %s-%s (not a number: %r)" % (j, i, d))
            if nodist:
                assumptions.append({"text": "No distance given for %d site-point pairs (e.g. %s): treated as NOT covered." % (len(nodist), ", ".join(nodist[:5])), "affects_answer": True})
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    for j in J:
        extra = cov[j] - set(D)
        if extra:
            warnings.append("Site '%s' lists unknown points (ignored): %s." % (j, ", ".join(sorted(extra)[:10])))
            cov[j] &= set(D)
    if any(v < 0 for v in D.values()):
        warnings.append("Some demands are negative.")
    if budget in (None, "") and p is not None:
        if p != int(p) or p < 0:
            return H.result("error", warnings=["p must be a whole number >= 0."])
        if p > len(J):
            warnings.append("p = %d but only %d sites: all sites can open." % (p, len(J)))
        if len(must) > p:
            return H.result("infeasible", warnings=warnings + ["%d sites are marked open but p = %d." % (len(must), p)], assumptions=assumptions)
    exact = bool(data.get("exactly_p", False))
    if budget in (None, ""):
        assumptions.append({"text": "At most p sites open (extra sites never hurt coverage, so this equals 'exactly p' unless noted)." if not exact else "Exactly p sites open.", "affects_answer": False})
    assumptions.append({"text": "A point counts as covered only if within max_distance of an open site; partial coverage counts as zero; site capacity is not limited.", "affects_answer": True})
    if must:
        assumptions.append({"text": "Sites kept open as given: %s." % ", ".join(must), "affects_answer": True})
    uncoverable = [i for i in D if not any(i in cov[j] for j in J)]
    if uncoverable:
        warnings.append("%d point(s) no site can reach (demand %.4g): %s." % (len(uncoverable), sum(D[i] for i in uncoverable), ", ".join(uncoverable[:10])))

    # Exact reduction: points reached by exactly the same sites are merged into
    # one weighted point (same optimum, fewer rows). Unreachable points drop out.
    reach = {}
    for j in J:
        for i in cov[j]:
            reach.setdefault(i, []).append(j)
    groups = {}
    for i in D:
        if i in reach:
            key = frozenset(reach[i])
            groups[key] = groups.get(key, 0.0) + D[i]
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = {j: m.var("open[%s]" % j, binary=True) for j in J}
    z = []
    for g, (key, dem) in enumerate(groups.items()):
        zg = m.var("covered[group %d]" % g, ub=1)  # integrality of x forces 0/1 at optimum
        m.con("reach[group %d]" % g, zg - H.qsum(x[j] for j in key) <= 0)
        z.append((dem, zg))
    if budget not in (None, ""):
        m.con("budget", H.qsum(cost[j] * x[j] for j in J) <= budget)
    elif exact:
        m.con("open_sites", H.qsum(x[j] for j in J) == min(p, len(J)))
    else:
        m.con("open_sites", H.qsum(x[j] for j in J) <= p)
    for j in must:
        if j in x:
            m.con("keep_open[%s]" % j, x[j] >= 1)
    ws = _greedy(J, groups, must, None if budget not in (None, "") else int(min(p, len(J))), cost if budget not in (None, "") else None, budget, exact)
    if ws is not None:
        idx = [x[j].index for j in J]
        m.h.setSolution(len(idx), np.array(idx, dtype=np.int32), np.array([1.0 if j in ws else 0.0 for j in J]))
    status = m.solve(H.qsum(dem * zg for dem, zg in z) if z else H.qsum(x.values()) * 0, "max")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    opened = [j for j in J if m.value(x[j]) > 0.5]
    covered = [i for i in D if any(i in cov[j] for j in opened)]
    tot = sum(D.values())
    obj = sum(D[i] for i in covered)
    sol = {"open_sites": opened, "covered_points": covered,
           "uncovered_points": [i for i in D if i not in covered],
           "covered_demand": obj, "total_demand": tot,
           "coverage_pct": 100.0 * obj / tot if tot else None}
    if status == "time_limit":
        warnings.append("Time limit reached: best sites found, not proven optimal.")
    binding = [b for b in m.binding_and_duals()[0] if b in ("open_sites", "budget")]
    return H.result(status, obj, sol, binding, {}, warnings, assumptions, model=m, options=opts)


def _greedy(J, groups, must, p, cost, budget, exact):
    """Greedy warm start: open the site adding the most newly covered demand
    (per unit cost under a budget) until p sites or the budget is used."""
    if any(d < 0 for d in groups.values()):
        return None
    by_site = {j: [] for j in J}
    for key, dem in groups.items():
        for j in key:
            by_site[j].append(key)
    opened = list(dict.fromkeys(j for j in must if j in by_site))
    done = set(k for j in opened for k in by_site[j])
    spent = sum(cost[j] for j in opened) if cost else 0.0
    if cost and spent > float(budget) + 1e-9:
        return None
    if p is not None and len(opened) > p:
        return None
    while p is None or len(opened) < p:
        best, bv = None, 0.0
        for j in J:
            if j in opened:
                continue
            if cost and spent + cost[j] > float(budget) + 1e-9:
                continue
            g = sum(groups[k] for k in by_site[j] if k not in done)
            v = g / cost[j] if cost and cost[j] > 0 else g
            if best is None or v > bv:
                best, bv = j, v
        if best is None or (bv <= 0 and not (exact and p is not None)):
            break
        opened.append(best)
        done.update(by_site[best])
        if cost:
            spent += cost[best]
    return set(opened)
