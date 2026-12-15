"""Set partitioning (MILP): pick sets (columns, e.g. crew pairings, delivery
patterns) so every element is covered EXACTLY once, at least cost (or most value).
solve(data) -> contract dict (_highs.py)."""
import _highs as H
from _cover_common import parse_sets


def solve(data):
    opts = data.get("options", {}) or {}
    els, S, _, warnings, assumptions, err = parse_sets(data, "cover exactly once")
    if err:
        return H.result("error", warnings=[err], assumptions=assumptions)
    sense = str(data.get("objective", "min")).lower()
    sense = "max" if sense.startswith("max") else "min"
    if "objective" not in data:
        assumptions.append({"text": "Objective not stated: minimise total cost of the picked sets.", "affects_answer": True})
    cnt = {e: sum(1 for _, cov in S.values() if e in cov) for e in els}
    zero = [e for e in els if cnt[e] == 0]
    elastic = bool(data.get("elastic", False))
    if zero and not elastic:
        warnings.append("No set contains: %s (infeasible)." % ", ".join(zero[:20]))
        return H.result("infeasible", warnings=warnings, assumptions=assumptions)
    pen = None
    if elastic:
        pen = data.get("penalty")
        if pen in (None, ""):
            pen = 1000.0 * max([abs(c) for c, _ in S.values()] + [1.0])
            assumptions.append({"text": "Elastic penalty %g per element left uncovered or covered twice (1000 x largest set cost)." % pen, "affects_answer": True})
        pen = float(pen)
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = {n: m.var("pick[%s]" % n, binary=True) for n in S}
    obj = H.qsum(S[n][0] * x[n] for n in S)
    sgn = 1.0 if sense == "min" else -1.0
    u, o = {}, {}
    for e in els:
        lhs = H.qsum(x[n] for n in S if e in S[n][1]) if cnt[e] else None
        if elastic:
            u[e] = m.var("uncovered[%s]" % e, ub=1)
            o[e] = m.var("extra[%s]" % e)
            lhs = (u[e] - o[e]) if lhs is None else lhs + u[e] - o[e]
            obj = obj + sgn * pen * (u[e] + o[e])
        m.con("exactly_once[%s]" % e, lhs == 1)
    status = m.solve(obj, sense)
    if status == "infeasible":
        warnings.append("No combination of sets covers every element exactly once; rerun with elastic: true to see which elements clash.")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    picked = [n for n in S if m.value(x[n]) > 0.5]
    sol = {"picked": picked, "total": sum(S[n][0] for n in picked)}
    if elastic:
        uu = [e for e in els if m.value(u[e]) > 0.5]
        oo = {e: m.value(o[e]) for e in els if m.value(o[e]) > 0.5}
        if uu:
            sol["uncovered"] = uu
        if oo:
            sol["covered_more_than_once"] = oo
        if uu or oo:
            warnings.append("Exact partition impossible: %d element(s) uncovered, %d covered twice or more." % (len(uu), len(oo)))
    if status == "time_limit":
        warnings.append("Time limit reached: best selection found, not proven optimal.")
    return H.result(status, m.objective(), sol, [], {}, warnings, assumptions)
