"""Shared CP-SAT helpers for the scheduling cards (single-machine-tardiness,
parallel-machines, flow-shop, job-shop). Times are whole numbers in one unit.
Objectives: makespan, weighted_tardiness, weighted_completion, max_lateness,
late_jobs (weighted count). Optional per-job release, due, deadline, weight."""
from ortools.sat.python import cp_model
import _highs as H

OBJECTIVES = ("makespan", "weighted_tardiness", "weighted_completion", "max_lateness", "late_jobs")
NEEDS_DUE = ("weighted_tardiness", "max_lateness", "late_jobs")


def whole(v, what, missing, positive=False):
    """Whole number >= 0 (> 0 if positive); strings accepted. None if bad."""
    if v is None or v == "":
        missing.append(what)
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        missing.append("%s (not a number: %r)" % (what, v))
        return None
    if f != int(f) or f < 0 or (positive and f == 0):
        missing.append("%s (must be a %s whole number; rescale, e.g. to minutes: %r)"
                       % (what, "positive" if positive else "non-negative", v))
        return None
    return int(f)


def parse_jobs(raw, missing, assumptions):
    """Common per-job fields. Returns list of dicts (name, release, due, deadline, weight)."""
    jobs, names = [], set()
    no_rel = no_w = 0
    for k, j in enumerate(raw or []):
        if not isinstance(j, dict):
            missing.append("job #%d must be an object with a name and times" % (k + 1))
            continue
        n = str(j.get("name", "job%d" % (k + 1)))
        if n in names:
            missing.append("job name '%s' repeats (names must be unique)" % n)
        names.add(n)
        r = j.get("release")
        if r in (None, ""):
            no_rel += 1
            r = 0
        else:
            r = whole(r, "release of '%s'" % n, missing)
        d = j.get("due")
        d = None if d in (None, "") else whole(d, "due of '%s'" % n, missing)
        dl = j.get("deadline")
        dl = None if dl in (None, "") else whole(dl, "deadline of '%s'" % n, missing)
        w = j.get("weight")
        if w in (None, ""):
            no_w += 1
            w = 1.0
        else:
            try:
                w = float(w)
                if w < 0:
                    raise ValueError
            except (TypeError, ValueError):
                missing.append("weight of '%s' (non-negative number: %r)" % (n, w))
                w = 1.0
        jobs.append({"name": n, "release": r, "due": d, "deadline": dl, "weight": w, "raw": j})
    if jobs and no_rel == len(jobs):
        assumptions.append({"text": "No release times: every job can start at time 0.", "affects_answer": True})
    elif no_rel:
        assumptions.append({"text": "%d job(s) without a release time can start at time 0." % no_rel, "affects_answer": True})
    jobs_ = jobs
    return jobs_, no_w


def pick_objective(data, jobs, default, missing, assumptions, no_w):
    obj = str(data.get("objective") or "").lower().strip()
    has_due = any(j["due"] is not None for j in jobs)
    if not obj:
        obj = "weighted_tardiness" if has_due else default
        assumptions.append({"text": "Objective not stated: minimise %s%s." % (
            obj.replace("_", " "), " (due dates were given)" if has_due else ""), "affects_answer": True})
    aliases = {"cmax": "makespan", "tardiness": "weighted_tardiness", "total_tardiness": "weighted_tardiness",
               "completion": "weighted_completion", "flow_time": "weighted_completion",
               "lateness": "max_lateness", "lmax": "max_lateness", "late": "late_jobs", "tardy_jobs": "late_jobs"}
    obj = aliases.get(obj, obj)
    if obj not in OBJECTIVES:
        missing.append("objective must be one of %s (got %r)" % (", ".join(OBJECTIVES), obj))
        return obj
    if obj in NEEDS_DUE:
        nd = [j["name"] for j in jobs if j["due"] is None]
        if nd:
            missing.append("due date for job(s) %s (needed for %s; give every job a due date or choose objective makespan or weighted_completion)" % (", ".join(nd), obj))
    if no_w and obj in ("weighted_tardiness", "weighted_completion", "late_jobs"):
        assumptions.append({"text": "%d job(s) without a weight count as weight 1 (all equally important)." % no_w,
                            "affects_answer": True})
    return obj


def weight_scale(jobs, assumptions):
    if all(float(j["weight"]) == int(j["weight"]) for j in jobs):
        return 1
    assumptions.append({"text": "Weights rounded to 3 decimals for the solver.", "affects_answer": False})
    return 1000


def add_objective(m, jobs, end, horizon, obj, elastic, penalty):
    """end: {job name: completion IntVar}. Adds deadlines (hard or soft) and the objective."""
    sc = jobs[0]["_scale"] if jobs else 1
    terms = []
    if obj == "makespan":
        cmax = m.new_int_var(0, horizon, "makespan")
        for j in jobs:
            m.add(cmax >= end[j["name"]])
        terms.append(cmax)
    elif obj == "weighted_tardiness":
        for j in jobs:
            t = m.new_int_var(0, horizon, "T_" + j["name"])
            m.add(t >= end[j["name"]] - j["due"])
            terms.append(int(round(j["weight"] * sc)) * t)
    elif obj == "weighted_completion":
        for j in jobs:
            terms.append(int(round(j["weight"] * sc)) * end[j["name"]])
    elif obj == "max_lateness":
        lmax = m.new_int_var(-max(j["due"] for j in jobs), horizon, "Lmax")
        for j in jobs:
            m.add(lmax >= end[j["name"]] - j["due"])
        terms.append(lmax)
    elif obj == "late_jobs":
        for j in jobs:
            u = m.new_bool_var("U_" + j["name"])
            m.add(end[j["name"]] <= j["due"]).only_enforce_if(u.Not())
            terms.append(int(round(j["weight"] * sc)) * u)
    for j in jobs:
        if j["deadline"] is None:
            continue
        if elastic:
            e = m.new_int_var(0, horizon, "over_" + j["name"])
            m.add(e >= end[j["name"]] - j["deadline"])
            terms.append(int(penalty) * e)
        else:
            m.add(end[j["name"]] <= j["deadline"])
    m.minimize(sum(terms))


def run(m, opts):
    s = cp_model.CpSolver()
    try:
        tl = float(opts.get("time_limit", 30))
    except (TypeError, ValueError):
        tl = 30.0
    s.parameters.max_time_in_seconds = max(0.1, min(tl, 60.0))
    s.parameters.num_workers = int(opts.get("workers", 8))
    st = s.solve(m)
    return s, st


def status_of(st):
    if st == cp_model.OPTIMAL:
        return "optimal"
    if st == cp_model.FEASIBLE:
        return "time_limit"
    if st == cp_model.INFEASIBLE:
        return "infeasible"
    if st == cp_model.MODEL_INVALID:
        return "error"
    return "time_limit_none"


def metrics(jobs, C, obj, elastic):
    """Compute every metric from completion times C {name: int}; returns (objective, per_job, summary, binding)."""
    per, tw, wc, lmax, late = [], 0.0, 0.0, None, 0.0
    binding = []
    for j in jobs:
        n = j["name"]
        c = C[n]
        row = {"job": n, "completion": c}
        wc += j["weight"] * c
        if j["due"] is not None:
            L = c - j["due"]
            row["due"] = j["due"]
            row["tardiness"] = max(0, L)
            tw += j["weight"] * max(0, L)
            lmax = L if lmax is None else max(lmax, L)
            if L > 0:
                late += j["weight"]
        if j["deadline"] is not None:
            row["deadline"] = j["deadline"]
            if c > j["deadline"]:
                row["over_deadline"] = c - j["deadline"]
            elif c == j["deadline"]:
                binding.append("deadline[%s]" % n)
        per.append(row)
    cmax = max(C.values()) if C else 0
    summary = {"makespan": cmax, "weighted_completion": wc}
    if lmax is not None:
        summary.update({"weighted_tardiness": tw, "max_lateness": lmax, "late_jobs_weighted": late})
    val = {"makespan": cmax, "weighted_tardiness": tw, "weighted_completion": wc,
           "max_lateness": lmax, "late_jobs": late}[obj]
    return val, per, summary, binding


def finish(s, st, jobs, C, obj, elastic, sol, warnings, assumptions, extra_binding=()):
    status = status_of(st)
    if status == "time_limit_none":
        return H.result("time_limit", warnings=warnings + ["Time limit reached with no schedule found."], assumptions=assumptions)
    if status == "infeasible":
        w = ["No schedule meets every deadline (and release time). Rerun with \"elastic\": true to see which deadlines must slip and by how much."]
        return H.result("infeasible", warnings=warnings + w, assumptions=assumptions)
    if status == "error":
        return H.result("error", warnings=warnings + ["Model invalid (internal)."], assumptions=assumptions)
    val, per, summary, binding = metrics(jobs, C, obj, elastic)
    over = [r["job"] for r in per if r.get("over_deadline")]
    if over:
        warnings.append("Elastic: deadline missed for %s (see over_deadline per job)." % ", ".join(over))
    if status == "time_limit":
        warnings.append("Time limit reached: valid schedule, not proven best (bound on the solver objective %.6g)." % s.best_objective_bound)
    sol["jobs"] = per
    sol["summary"] = summary
    return H.result(status, val, sol, list(extra_binding) + binding, {}, warnings, assumptions)


def common_prep(data, jobs, missing, assumptions):
    """Weights scale, elastic penalty. Returns (elastic, penalty)."""
    sc = weight_scale(jobs, assumptions) if jobs else 1
    for j in jobs:
        j["_scale"] = sc
    elastic = bool(data.get("elastic", False))
    pen = None
    if elastic and any(j["deadline"] is not None for j in jobs):
        p = data.get("penalty")
        if p in (None, ""):
            pen = 1000 * max(1, int(round(max(j["weight"] for j in jobs) * sc)))
            assumptions.append({"text": "Elastic deadlines: each time unit past a deadline costs %d in the solver objective (1000 x largest weight); reported objective excludes it." % pen,
                                "affects_answer": True})
        else:
            pen = whole(p, "penalty (whole number per time unit past a deadline)", missing, positive=True)
            if pen is not None:
                pen *= sc
    return elastic, pen
