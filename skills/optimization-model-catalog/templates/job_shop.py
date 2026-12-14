"""Job-shop scheduling with CP-SAT: each job is a list of operations in a
fixed order, each on a named machine with a duration; routes differ by job.
Objectives: makespan (default without due dates), weighted tardiness (default
with due dates), weighted completion, max lateness, late jobs. Optional release,
deadline. solve(data) -> contract dict (_highs.result)."""
from ortools.sat.python import cp_model
import _highs as H
import _sched_common as S


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    raw = data.get("jobs") or []
    if not raw:
        return H.result("error", warnings=["Need jobs: [{name, operations: [{machine, duration}, ...] in route order, due?, weight?, release?, deadline?}]."])
    jobs, no_w = S.parse_jobs(raw, missing, assumptions)
    OPS = {}
    machines = []
    for j in jobs:
        n, ops = j["name"], j["raw"].get("operations")
        if not ops:
            missing.append("operations of '%s' (list of {machine, duration} in route order)" % n)
            continue
        lst = []
        for k, o in enumerate(ops):
            if isinstance(o, (list, tuple)) and len(o) == 2:
                o = {"machine": o[0], "duration": o[1]}
            if not isinstance(o, dict) or o.get("machine") in (None, ""):
                missing.append("machine of operation %d of '%s'" % (k + 1, n))
                continue
            mm = str(o["machine"])
            p = S.whole(o.get("duration"), "duration of operation %d of '%s'" % (k + 1, n), missing)
            lst.append((mm, p))
            if mm not in machines:
                machines.append(mm)
        OPS[n] = lst
    listed = data.get("machines")
    if listed:
        unknown = [mm for mm in machines if mm not in [str(x) for x in listed]]
        if unknown:
            missing.append("operations use machine(s) not in the machines list: %s" % ", ".join(unknown))
    obj = S.pick_objective(data, jobs, "makespan", missing, assumptions, no_w)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    elastic, pen = S.common_prep(data, jobs, missing, assumptions)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    names = [j["name"] for j in jobs]
    nops = sum(len(v) for v in OPS.values())
    if nops > 300:
        warnings.append("%d operations: CP-SAT may not prove optimality within the time limit." % nops)
    horizon = max(j["release"] for j in jobs) + sum(p for v in OPS.values() for _, p in v)
    m = cp_model.CpModel()
    per_m = {mm: [] for mm in machines}
    VS, VE = {}, {}
    for j in jobs:
        n = j["name"]
        prev = None
        for k, (mm, p) in enumerate(OPS[n]):
            s = m.new_int_var(j["release"], horizon, "s_%s_%d" % (n, k))
            e = m.new_int_var(0, horizon, "e_%s_%d" % (n, k))
            iv = m.new_interval_var(s, p, e, "i_%s_%d" % (n, k))
            per_m[mm].append(iv)
            if prev is not None:
                m.add(s >= prev)
            prev = e
            VS[n, k], VE[n, k] = s, e
    for mm in machines:
        m.add_no_overlap(per_m[mm])
    end = {n: VE[n, len(OPS[n]) - 1] for n in names}
    S.add_objective(m, jobs, end, horizon, obj, elastic, pen)
    s, st = S.run(m, opts)
    ok = st in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    C = {n: s.value(end[n]) for n in names} if ok else {}
    sol, extra = {}, []
    if ok:
        sched = {mm: [] for mm in machines}
        for n in names:
            for k, (mm, p) in enumerate(OPS[n]):
                sched[mm].append({"job": n, "op": k + 1, "start": s.value(VS[n, k]), "end": s.value(VE[n, k])})
        for mm in machines:
            sched[mm].sort(key=lambda r: r["start"])
        sol["schedule"] = sched
        sol["sequence"] = {mm: [r["job"] for r in sched[mm]] for mm in machines}
        cmax = max(C.values())
        sol["busy"] = {mm: sum(r["end"] - r["start"] for r in sched[mm]) for mm in machines}
        sol["utilisation_pct"] = {mm: (100.0 * sol["busy"][mm] / cmax if cmax else None) for mm in machines}
        if obj == "makespan":
            extra = ["machine[%s] ends at makespan" % mm for mm in machines if sched[mm] and sched[mm][-1]["end"] == cmax]
    return S.finish(s, st, jobs, C, obj, elastic, sol, warnings, assumptions, extra)
