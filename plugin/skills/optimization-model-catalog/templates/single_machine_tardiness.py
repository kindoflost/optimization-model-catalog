"""Single-machine sequencing with CP-SAT: one resource (machine, oven, person,
crew) does jobs one at a time; pick the order. Objectives: weighted tardiness
(default when due dates are given), weighted completion, max lateness, number
of late jobs, makespan. Optional release times, hard deadlines and
sequence-dependent setup times. solve(data) -> contract dict (_highs.result)."""
from ortools.sat.python import cp_model
import _highs as H
import _sched_common as S


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    raw = data.get("jobs") or []
    if not raw:
        return H.result("error", warnings=["Need jobs: [{name, duration, due?, weight?, release?, deadline?}]."])
    jobs, no_w = S.parse_jobs(raw, missing, assumptions)
    for j in jobs:
        j["p"] = S.whole(j["raw"].get("duration"), "duration of '%s'" % j["name"], missing)
    obj = S.pick_objective(data, jobs, "weighted_completion", missing, assumptions, no_w)
    setup = data.get("setup") or {}
    names = [j["name"] for j in jobs]
    ST = {}
    if setup:
        for a in names:
            for b in names:
                if a != b:
                    v = (setup.get(a) or {}).get(b)
                    ST[a, b] = 0 if v in (None, "") else S.whole(v, "setup[%s][%s]" % (a, b), missing)
        if any((setup.get(a) or {}).get(b) in (None, "") for a in names for b in names if a != b):
            assumptions.append({"text": "Setup pairs not listed are 0 (no changeover time).", "affects_answer": True})
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if obj == "makespan" and not setup and not any(j["release"] for j in jobs):
        warnings.append("Makespan on one machine without release or setup times is just the total duration; any order is optimal.")
    elastic, pen = S.common_prep(data, jobs, missing, assumptions)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(jobs) > 60:
        warnings.append("%d jobs: CP-SAT may not prove optimality within the time limit." % len(jobs))
    horizon = max(j["release"] for j in jobs) + sum(j["p"] for j in jobs) + \
        (sum(max([ST.get((a, b), 0) for b in names if b != a] or [0]) for a in names) if ST else 0)
    m = cp_model.CpModel()
    st_, en, iv = {}, {}, []
    for j in jobs:
        n = j["name"]
        st_[n] = m.new_int_var(j["release"], horizon, "s_" + n)
        en[n] = m.new_int_var(0, horizon, "c_" + n)
        iv.append(m.new_interval_var(st_[n], j["p"], en[n], "i_" + n))
    m.add_no_overlap(iv)
    if ST:
        # circuit over jobs + dummy node 0 gives the order; arc a->b forces start_b >= end_a + setup
        idx = {n: k + 1 for k, n in enumerate(names)}
        arcs = []
        for n in names:
            arcs.append((0, idx[n], m.new_bool_var("first_" + n)))
            arcs.append((idx[n], 0, m.new_bool_var("last_" + n)))
        for a in names:
            for b in names:
                if a != b:
                    lit = m.new_bool_var("%s>%s" % (a, b))
                    arcs.append((idx[a], idx[b], lit))
                    m.add(st_[b] >= en[a] + ST[a, b]).only_enforce_if(lit)
        m.add_circuit(arcs)
    S.add_objective(m, jobs, en, horizon, obj, elastic, pen)
    s, st = S.run(m, opts)
    C = {n: s.value(en[n]) for n in names} if st in (cp_model.OPTIMAL, cp_model.FEASIBLE) else {}
    sol = {}
    if C:
        order = sorted(names, key=lambda n: s.value(st_[n]))
        sol["sequence"] = order
        sol["schedule"] = [{"job": n, "start": s.value(st_[n]), "end": C[n]} for n in order]
        idle = []
        t = 0
        for r in sol["schedule"]:
            if r["start"] > t:
                idle.append({"from": t, "to": r["start"]})
            t = r["end"]
        if idle:
            sol["idle"] = idle
    return S.finish(s, st, jobs, C, obj, elastic, sol, warnings, assumptions)
