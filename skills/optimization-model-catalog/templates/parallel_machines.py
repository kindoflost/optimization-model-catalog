"""Parallel-machine scheduling with CP-SAT: each job runs once, on ONE of
several machines (identical, or unrelated = duration depends on the machine);
pick machine and order. Objectives: makespan (default without due dates),
weighted tardiness (default with due dates), weighted completion, max lateness,
late jobs. Optional release, deadline, eligible machines.
solve(data) -> contract dict (_highs.result)."""
from ortools.sat.python import cp_model
import _highs as H
import _sched_common as S


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    machines = [mm.get("name") if isinstance(mm, dict) else mm for mm in (data.get("machines") or [])]
    machines = [str(x) for x in machines]
    raw = data.get("jobs") or []
    if not machines or not raw:
        return H.result("error", warnings=["Need machines (list of names) and jobs: [{name, duration (number, or {machine: duration}), due?, weight?, release?, deadline?, machines?}]."])
    if len(set(machines)) != len(machines):
        return H.result("error", warnings=["Machine names must be unique."])
    jobs, no_w = S.parse_jobs(raw, missing, assumptions)
    P = {}
    unrelated = False
    n_forbid = 0
    for j in jobs:
        n, d = j["name"], j["raw"].get("duration")
        elig = j["raw"].get("machines")
        if elig is not None:
            bad = [x for x in elig if str(x) not in machines]
            if bad:
                missing.append("job '%s' lists unknown machine(s) %s" % (n, ", ".join(map(str, bad))))
            elig = [str(x) for x in elig]
        if isinstance(d, dict):
            unrelated = True
            for mm in machines:
                if elig is not None and mm not in elig:
                    continue
                v = d.get(mm)
                if v in (None, ""):
                    n_forbid += 1
                    continue
                P[n, mm] = S.whole(v, "duration of '%s' on '%s'" % (n, mm), missing, positive=True)
        else:
            v = S.whole(d, "duration of '%s'" % n, missing, positive=True)
            for mm in machines:
                if elig is None or mm in elig:
                    P[n, mm] = v
        if not any(k[0] == n for k in P) and not any(n in x for x in missing):
            missing.append("job '%s' has no machine it can run on" % n)
    if n_forbid:
        assumptions.append({"text": "%d job-machine pairs have no duration: that job can NOT run on that machine." % n_forbid, "affects_answer": True})
    obj = S.pick_objective(data, jobs, "makespan", missing, assumptions, no_w)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    elastic, pen = S.common_prep(data, jobs, missing, assumptions)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(jobs) * len(machines) > 600:
        warnings.append("%d jobs x %d machines: CP-SAT may not prove optimality within the time limit." % (len(jobs), len(machines)))
    names = [j["name"] for j in jobs]
    horizon = max(j["release"] for j in jobs) + sum(max(P[k] for k in P if k[0] == n) for n in names)
    m = cp_model.CpModel()
    st_, en, pres = {}, {}, {}
    per_m = {mm: [] for mm in machines}
    for j in jobs:
        n = j["name"]
        st_[n] = m.new_int_var(j["release"], horizon, "s_" + n)
        en[n] = m.new_int_var(0, horizon, "c_" + n)
        lits = []
        for mm in machines:
            if (n, mm) not in P:
                continue
            lit = m.new_bool_var("x_%s_%s" % (n, mm))
            per_m[mm].append(m.new_optional_interval_var(st_[n], P[n, mm], en[n], lit, "i_%s_%s" % (n, mm)))
            pres[n, mm] = lit
            lits.append(lit)
        m.add_exactly_one(lits)
    for mm in machines:
        m.add_no_overlap(per_m[mm])
    S.add_objective(m, jobs, en, horizon, obj, elastic, pen)
    s, st = S.run(m, opts)
    ok = st in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    C = {n: s.value(en[n]) for n in names} if ok else {}
    sol, extra = {}, []
    if ok:
        assign = {n: mm for (n, mm), lit in pres.items() if s.value(lit)}
        sol["assign"] = assign
        sched = {}
        for mm in machines:
            rows = sorted(({"job": n, "start": s.value(st_[n]), "end": C[n]} for n in names if assign[n] == mm),
                          key=lambda r: r["start"])
            sched[mm] = rows
        sol["schedule"] = sched
        sol["load"] = {mm: sum(r["end"] - r["start"] for r in sched[mm]) for mm in machines}
        sol["finish"] = {mm: (sched[mm][-1]["end"] if sched[mm] else 0) for mm in machines}
        cmax = max(C.values())
        if obj == "makespan":
            extra = ["machine[%s] ends at makespan" % mm for mm in machines if sol["finish"][mm] == cmax]
        sol["machine_type"] = "unrelated" if unrelated else "identical"
    return S.finish(s, st, jobs, C, obj, elastic, sol, warnings, assumptions, extra)
