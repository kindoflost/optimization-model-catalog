# Parallel-machine scheduling

## 1. Id / family / solver / redirect
- Id: `parallel-machines`  Family: scheduling, one stage, several machines  Solver: OR-Tools CP-SAT (optional intervals, NoOverlap per machine)
- Hosted-tool redirect: none (people on shifts over days: Shift Scheduler; balanced teams: Balanced Group Maker)

## 2. Recognition cues
- "Spread these jobs over 3 machines / lines / ovens / crews so everything is done as early as possible."
- "Some machines are faster for some jobs" (unrelated machines) or "this job can only run on line 2" (eligibility).
- "Which printer gets which order, and in what order, to minimise late orders?"
- "Balance the load across servers / workers / docks."
Looks like but isn't:
- One machine only: `single-machine-tardiness`.
- Jobs go through several stages in order: `flow-shop` / `job-shop`.
- Only capacity matters, no times or order (fill machines with jobs, value per pair): `generalized-assignment`.
- Fewest machines to hold all jobs under a time cap: `bin-packing`.
- Staff shifts with rest rules: Shift Scheduler.

## 3. Data schema
```json
{"machines": ["M1", "M2", "M3"],
 "jobs": [{"name": "J1", "duration": 7, "due": 20, "weight": 1, "release": 0, "deadline": null, "machines": ["M1", "M2"]},
          {"name": "J2", "duration": {"M1": 5, "M2": 9}}],
 "objective": "makespan", "elastic": false, "options": {"time_limit": 30, "workers": 8}}
```
- `duration`: one number (identical machines) or {machine: time} (unrelated; a machine left out = not allowed, recorded). Positive WHOLE numbers; strings accepted.
- `jobs[].machines`: optional list of machines the job may use.
- `objective`: `makespan` (default without due dates), `weighted_tardiness` (default with due dates), `weighted_completion`, `max_lateness`, `late_jobs`.

## 4. Formulation
- Per job: start s_j >= r_j, end C_j; per allowed (job, machine): presence x_jm and optional interval [s_j, s_j + p_jm).
- sum_m x_jm = 1; NoOverlap of the optional intervals on each machine.
- Objective as in `single-machine-tardiness` (Cmax >= C_j for makespan). Deadlines hard or elastic.

## 5. Template
`templates/parallel_machines.py` (helpers `_sched_common.py`). Solution: `assign` {job: machine}, `schedule` {machine: [{job, start, end}]}, `load` (busy time) and `finish` per machine, `machine_type`, `jobs`, `summary`. `binding` = machines that end at the makespan (makespan objective) and deadlines met with zero slack. No duals.

## 6. Pre-solve checks
- Error: missing/invalid durations, unknown machine names in `machines` or `duration`, a job with no machine it can run on, repeated names, due missing when the objective needs it.
- Warns: over 600 jobxmachine pairs (may not prove optimal).
- Records: forbidden pairs, objective default, weight 1, release 0, elastic penalty.

## 7. Test instance
- `tests/parallel-machines.json`: 9 jobs x 3 unrelated machines (J4 not allowed on M3), min makespan 20. SOURCE: brute force over all 3 to the power 9 = 19,683 assignments (makespan = largest load).
- `tests/parallel-machines-tardiness.json`: 7 jobs, 2 identical machines, min weighted tardiness 3. SOURCE: brute force over all 2 to the power 7 splits x every order on each machine.
Illustrative numbers.

## 8. Scale
Mario's PC Linux VM (4 cores, 8 workers), NOT Render, makespan: unrelated 30x3 0.7 s, 60x5 6.4 s (proven); 100x10 hit 30 s (good schedule, not proven); identical 50x5 1.7 s. Tardiness objectives are harder (see `single-machine-tardiness`). On the 0.5 CPU server expect proven answers to about 50 jobs x 5 machines for makespan.

## 9. Infeasibility
Only hard deadlines (plus releases/eligibility) can cause it. Elastic: `"elastic": true`, each unit past a deadline costs 1000 x largest weight (recorded); `jobs[].over_deadline` shows which slip. A job no machine can run is an input error, not infeasibility.

## 10. Report
- Per machine: job list with times, busy time vs finish; the makespan or lateness totals; late jobs.
- Value of one more machine or a faster machine: re-solve and quote the change.
- `time_limit`: valid plan, not proven best.

## 11. Variants
- Machine-dependent setups: add a circuit per machine (see `single-machine-tardiness`; not in template).
- Machine available from a time: fixed interval at the start of that machine (not in template).
- Job splitting across machines (preemptive): an LP lower bound; not in template.
- Cost per machine-hour: minimise sum cost_m p_jm x_jm instead (not in template).
