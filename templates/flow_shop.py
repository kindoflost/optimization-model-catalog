"""Flow-shop scheduling with CP-SAT: every job visits the same machines in the
same order (cut -> weld -> paint). Default = permutation flow shop (same job
order on every machine, as most shops run); permutation: false allows passing.
Objectives: makespan (default without due dates), weighted tardiness (default
with due dates), weighted completion, max lateness, late jobs. Optional release,
deadline. A duration of 0 = the job skips that machine.
solve(data) -> contract dict (_highs.result)."""
from ortools.sat.python import cp_model
import _highs as H
import _sched_common as S


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    machines = [str(mm.get("name") if isinstance(mm, dict) else mm) for mm in (data.get("machines") or [])]
    raw = data.get("jobs") or []
    if not machines or not raw:
        return H.result("error", warnings=["Need machines (in processing order) and jobs: [{name, durations ({machine: time} or list in machine order), due?, weight?, release?, deadline?}]."])
    if len(set(machines)) != len(machines):
        return H.result("error", warnings=["Machine names must be unique."])
    jobs, no_w = S.parse_jobs(raw, missing, assumptions)
    P = {}
    for j in jobs:
        n, d = j["name"], j["raw"].get("durations")
        if isinstance(d, list):
            if len(d) != len(machines):
                missing.append("durations of '%s' (list has %d values, there are %d machines)" % (n, len(d), len(machines)))
                continue
            d = dict(zip(machines, d))
        if not isinstance(d, dict):
            missing.append("durations of '%s' ({machine: time} or a list in machine order)" % n)
            continue
        for mm in machines:
            P[n, mm] = S.whole(d.get(mm), "duration of '%s' on '%s' (0 if it skips that machine)" % (n, mm), missing)
    obj = S.pick_objective(data, jobs, "makespan", missing, assumptions, no_w)
    perm = data.get("permutation")
    if perm is None:
        perm = True
        assumptions.append({"text": "Jobs keep the same order on every machine (permutation flow shop; no passing between machines). Set permutation: false to allow passing.", "affects_answer": True})
    perm = bool(perm)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    elastic, pen = S.common_prep(data, jobs, missing, assumptions)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    names = [j["name"] for j in jobs]
    if len(jobs) > 30:
        warnings.append("%d jobs: CP-SAT may not prove optimality within the time limit." % len(jobs))
    horizon = max(j["release"] for j in jobs) + sum(P.values())
    m = cp_model.CpModel()
    S_, E_ = {}, {}
    per_m = {mm: [] for mm in machines}
    for j in jobs:
        n = j["name"]
        prev = None
        for mm in machines:
            s = m.new_int_var(j["release"], horizon, "s_%s_%s" % (n, mm))
            e = m.new_int_var(0, horizon, "e_%s_%s" % (n, mm))
            iv = m.new_interval_var(s, P[n, mm], e, "i_%s_%s" % (n, mm))
            if P[n, mm] > 0:
                per_m[mm].append(iv)
            if prev is not None:
                m.add(s >= prev)
            prev = e
            S_[n, mm], E_[n, mm] = s, e
    for mm in machines:
        m.add_no_overlap(per_m[mm])
    if perm and len(names) > 1:
        for a in range(len(names)):
            for b in range(a + 1, len(names)):
                x, y = names[a], names[b]
                before = m.new_bool_var("%s<%s" % (x, y))
                for mm in machines:
                    if P[x, mm] > 0 and P[y, mm] > 0:
                        m.add(E_[x, mm] <= S_[y, mm]).only_enforce_if(before)
                        m.add(E_[y, mm] <= S_[x, mm]).only_enforce_if(before.Not())
    end = {n: E_[n, machines[-1]] for n in names}
    S.add_objective(m, jobs, end, horizon, obj, elastic, pen)
    s, st = S.run(m, opts)
    ok = st in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    C = {n: s.value(end[n]) for n in names} if ok else {}
    sol, extra = {}, []
    if ok:
        sched = {mm: sorted(({"job": n, "start": s.value(S_[n, mm]), "end": s.value(E_[n, mm])}
                             for n in names if P[n, mm] > 0), key=lambda r: r["start"]) for mm in machines}
        sol["schedule"] = sched
        sol["sequence"] = {mm: [r["job"] for r in sched[mm]] for mm in machines}
        if perm:
            sol["job_order"] = sol["sequence"][machines[0]] if sched[machines[0]] else sorted(names, key=lambda n: C[n])
        sol["busy"] = {mm: sum(P[n, mm] for n in names) for mm in machines}
        cmax = max(C.values())
        sol["utilisation_pct"] = {mm: (100.0 * sol["busy"][mm] / cmax if cmax else None) for mm in machines}
        if obj == "makespan":
            b = max(sol["busy"].values())
            extra = ["machine[%s] is the busiest (bottleneck)" % mm for mm in machines if sol["busy"][mm] == b]
    return S.finish(s, st, jobs, C, obj, elastic, sol, warnings, assumptions, extra)
