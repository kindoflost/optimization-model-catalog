"""Shift-pattern (days-off / tour) cover MILP: how many people on each work
pattern so every day (or period) has enough staff, at least cost.
Patterns are given, or generated as cyclic 'N days on, rest off' blocks.
solve(data) -> contract dict (see _highs.py)."""
import _highs as H
from _timetable_common import num, whole


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    periods = [str(p) for p in (data.get("periods") or data.get("days") or [])]
    dem_in = data.get("demand") or {}
    if not periods:
        return H.result("error", warnings=["Need periods (e.g. days Mon..Sun) and demand per period (people needed)."])
    if len(set(periods)) != len(periods):
        return H.result("error", warnings=["Period names must be unique."])
    D = {}
    for p in periods:
        d = num(dem_in.get(p))
        if d in (None, "bad") or d < 0:
            missing.append("demand for '%s'" % p)
        D[p] = d
    pats = []
    if data.get("patterns"):
        for k, pt in enumerate(data["patterns"]):
            n = str(pt.get("name", "P%d" % (k + 1)))
            work = [str(w) for w in (pt.get("works") or [])]
            unk = [w for w in work if w not in periods]
            if unk:
                missing.append("pattern '%s' names unknown periods %s" % (n, unk))
            c = num(pt.get("cost"))
            if c == "bad":
                missing.append("cost of pattern '%s'" % n)
            pats.append([n, set(work), c])
        if any(p[2] is None for p in pats):
            if all(p[2] is None for p in pats):
                for p in pats:
                    p[2] = 1.0
                assumptions.append({"text": "No pattern costs given: minimise the number of people (cost 1 each).", "affects_answer": True})
            else:
                missing.append("cost for patterns " + ", ".join(p[0] for p in pats if p[2] is None) + " (give all or none)")
    else:
        on = data.get("days_on")
        if on is None:
            missing.append("patterns (list of {name, works:[periods], cost}) or days_on (consecutive periods worked, e.g. 5 for '5 on, 2 off')")
        else:
            on = whole(on, "days_on", missing, 1)
            if on is not None and on > len(periods):
                missing.append("days_on (%d) is longer than the cycle (%d periods)" % (on, len(periods)))
        if not missing:
            cyc = data.get("cyclic")
            if cyc is None:
                cyc = True
                assumptions.append({"text": "Cycle wraps around (a Sat-Sun-Mon block is allowed, the same pattern repeats every cycle).", "affects_answer": True})
            c = num(data.get("cost_per_person"))
            if c in (None,):
                c = 1.0
                assumptions.append({"text": "No cost per person: minimise the number of people.", "affects_answer": False})
            elif c == "bad":
                missing.append("cost_per_person")
            P = len(periods)
            starts = range(P) if cyc else range(P - on + 1)
            for s in starts:
                work = {periods[(s + t) % P] for t in range(on)}
                pats.append(["start %s" % periods[s], work, c])
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len({p[0] for p in pats}) != len(pats):
        return H.result("error", warnings=["Pattern names must be unique."])
    integer = data.get("integer")
    if integer is None:
        integer = True
        assumptions.append({"text": "Whole people (integer counts).", "affects_answer": False})
    mx = data.get("max_people")
    mx = num(mx)
    if mx == "bad":
        return H.result("error", warnings=["max_people is not a number."])
    elastic = bool(data.get("elastic", False))
    uncovered = [p for p in periods if D[p] > 0 and not any(p in w for _, w, _ in pats)]
    if uncovered and not elastic:
        return H.result("infeasible", warnings=["No pattern works period(s) " + ", ".join(uncovered) + " but demand is above 0."], assumptions=assumptions)
    pen = None
    if elastic:
        pen = num(data.get("penalty"))
        if pen in (None, "bad"):
            pen = 1000.0 * max([abs(c) for _, _, c in pats] + [1.0])
            assumptions.append({"text": "Elastic: each person short in a period costs %g (1000 x largest pattern cost)." % pen, "affects_answer": True})
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    y = {n: m.var("people[%s]" % n, integer=bool(integer)) for n, _, _ in pats}
    obj = H.qsum(c * y[n] for n, _, c in pats)
    short = {}
    for p in periods:
        e = H.qsum(y[n] for n, w, _ in pats if p in w) if any(p in w for _, w, _ in pats) else None
        if elastic:
            short[p] = m.var("short[%s]" % p, slack=True)
            obj = obj + pen * short[p]
            e = short[p] if e is None else e + short[p]
        if e is None:
            continue
        m.con("cover[%s]" % p, e >= D[p])
    if mx is not None:
        m.con("max_people", H.qsum(y.values()) <= mx)
    status = m.solve(obj)
    if status not in ("optimal", "time_limit"):
        if status == "infeasible" and mx is not None:
            warnings.append("max_people (%g) is too low to cover the busiest periods; try elastic: true." % mx)
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    cnt = {n: m.value(y[n]) for n, _, _ in pats}
    if integer:
        cnt = {n: round(v) for n, v in cnt.items()}
    on_duty = {p: sum(cnt[n] for n, w, _ in pats if p in w) for p in periods}
    sol = {"people_per_pattern": {n: v for n, v in cnt.items() if H.nz(v)},
           "total_people": sum(cnt.values()),
           "on_duty": on_duty,
           "surplus": {p: on_duty[p] - D[p] for p in periods if on_duty[p] - D[p] > 1e-6}}
    objv = sum(c * cnt[n] for n, _, c in pats)
    if elastic:
        sh = {p: m.value(short[p]) for p in periods if m.value(short[p]) > 1e-6}
        sol["short"] = sh
        if sh:
            warnings.append("Elastic: short " + ", ".join("%s by %g" % kv for kv in sh.items()) + ".")
    if status == "time_limit":
        warnings.append("Time limit reached: best plan found, not proven optimal.")
    binding, duals = m.binding_and_duals()
    return H.result(status, objv, sol, [b for b in binding if b.startswith("cover") or b == "max_people"], duals, warnings, assumptions, model=m, options=opts, objective_label="cost")
