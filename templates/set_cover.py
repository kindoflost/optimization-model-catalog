"""Weighted set cover (MILP): pick the cheapest sets so every element is covered
at least k times (k = 1 unless given). solve(data) -> contract dict (_highs.py)."""
import _highs as H
from _cover_common import parse_sets, num


def solve(data):
    opts = data.get("options", {}) or {}
    els, S, _, warnings, assumptions, err = parse_sets(data, "cover")
    if err:
        return H.result("error", warnings=[err], assumptions=assumptions)
    missing = []
    req = {}
    rawreq = data.get("required_times") or {}
    for e in els:
        req[e] = num(rawreq.get(e), "required_times of '%s'" % e, missing, optional=True, default=1.0)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if not rawreq:
        assumptions.append({"text": "Each element must be covered at least once (no 'required_times' given).", "affects_answer": True})
    cnt = {e: sum(1 for _, cov in S.values() if e in cov) for e in els}
    short = [e for e in els if cnt[e] < req[e]]
    elastic = bool(data.get("elastic", False))
    if short and not elastic:
        warnings.append("Not enough sets cover: %s (infeasible; rerun with elastic: true to see what is left uncovered)." % ", ".join(short[:20]))
    pen = None
    if elastic:
        pen = data.get("penalty")
        if pen in (None, ""):
            pen = 1000.0 * max([abs(c) for c, _ in S.values()] + [1.0])
            assumptions.append({"text": "Elastic penalty %g per missing cover (1000 x largest set cost)." % pen, "affects_answer": True})
        pen = float(pen)
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = {n: m.var("pick[%s]" % n, binary=True) for n in S}
    u = {}
    obj = H.qsum(S[n][0] * x[n] for n in S)
    for e in els:
        lhs = H.qsum(x[n] for n in S if e in S[n][1]) if cnt[e] else None
        if elastic:
            u[e] = m.var("uncovered[%s]" % e, ub=req[e])
            lhs = u[e] if lhs is None else lhs + u[e]
            obj = obj + pen * u[e]
        if lhs is None:
            continue  # infeasible element, already warned
        m.con("cover[%s]" % e, lhs >= req[e])
    if short and not elastic:
        return H.result("infeasible", warnings=warnings, assumptions=assumptions)
    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    picked = [n for n in S if m.value(x[n]) > 0.5]
    times = {e: sum(1 for n in picked if e in S[n][1]) for e in els}
    sol = {"picked": picked, "cost": sum(S[n][0] for n in picked),
           "times_covered": times,
           "over_covered": [e for e in els if times[e] > req[e]]}
    if elastic:
        um = {e: m.value(u[e]) for e in els if m.value(u[e]) > 1e-6}
        if um:
            sol["uncovered"] = um
            warnings.append("Not everything can be covered: " + ", ".join(sorted(um)) + ".")
    if status == "time_limit":
        warnings.append("Time limit reached: best selection found, not proven cheapest.")
    binding = [b for b in m.binding_and_duals()[0] if b.startswith("cover")]
    return H.result(status, m.objective(), sol, binding, {}, warnings, assumptions, model=m, options=opts)
