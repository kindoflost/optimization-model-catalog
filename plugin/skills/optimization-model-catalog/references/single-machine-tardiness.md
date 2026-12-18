# Single-machine sequencing (weighted tardiness)

## 1. Id / family / solver / redirect
- Id: `single-machine-tardiness`  Family: scheduling, one resource  Solver: OR-Tools CP-SAT (NoOverlap, AddCircuit for setups)
- Hosted-tool redirect: none (projects with precedence and Gantt: Kind of Lost project scheduler; 24/7 staff: Shift Scheduler)

## 2. Recognition cues
- "One machine / oven / press / printer / one person; in what order do I do these orders so the fewest are late?"
- "Each job has a due date and some customers matter more; minimise lateness penalties."
- "Changeover time depends on what ran before (colour, flavour, die)" -> `setup`.
- "Jobs arrive during the week (release dates); sequence them."
- "Shortest-processing-time vs earliest-due-date: which order is best?"
Looks like but isn't:
- Several identical or different machines that can each do the job: `parallel-machines`.
- Every job goes through several machines in the same order: `flow-shop`; different routes: `job-shop`.
- How much to make and when (batch sizes, inventory): `lot-sizing`.
- Projects with precedence and many resources (RCPSP / Gantt): hosted project scheduler, not this card.
- Only makespan with no release or setup times: any order is optimal (template warns).

## 3. Data schema
```json
{"jobs": [{"name": "J1", "duration": 5, "due": 12, "weight": 2, "release": 0, "deadline": 30}],
 "objective": "weighted_tardiness", "setup": {"J1": {"J2": 3}},
 "elastic": false, "penalty": null, "options": {"time_limit": 30, "workers": 8}}
```
- Times are non-negative WHOLE numbers in one unit (rescale to minutes); strings accepted.
- `objective`: `weighted_tardiness` (default when due dates given), `weighted_completion` (default otherwise), `max_lateness`, `late_jobs` (weighted count), `makespan`.
- `weight` default 1, `release` default 0 (both recorded). `deadline` = hard latest finish.
- `setup[a][b]`: changeover time when b follows a; unlisted pairs 0 (recorded). No setup before the first job.

## 4. Formulation
- Interval per job [s_j, s_j + p_j), s_j >= r_j; NoOverlap over all jobs.
- Setups: circuit over jobs + dummy start; arc a->b implies s_b >= C_a + setup_ab.
- Tardiness T_j >= C_j - d_j, T_j >= 0; objective min sum_j w_j T_j (or sum w_j C_j, Lmax >= C_j - d_j, U_j with C_j <= d_j unless U_j, Cmax).
- Deadline: C_j <= D_j (hard); elastic: over_j >= C_j - D_j with penalty.

## 5. Template
`templates/single_machine_tardiness.py` (helpers in `templates/_sched_common.py`, shared by the 4 scheduling cards). Solution: `sequence`, `schedule` [{job, start, end}], `idle` gaps (include changeover time), `jobs` [{job, completion, due, tardiness, deadline, over_deadline}], `summary` (makespan, weighted completion, weighted tardiness, max lateness, weighted late count - all objectives computed for the same schedule). `objective` = chosen measure WITHOUT elastic penalty. `binding` = deadlines met with zero slack. No duals (CP).

## 6. Pre-solve checks
- Error naming each missing/invalid duration, due (when the objective needs it), weight, release, deadline, setup value; repeated names; unknown objective.
- Warns: makespan with no release/setup (trivial); over 60 jobs (may not prove optimal).
- Records: objective default, weight 1, release 0, unlisted setups 0, elastic penalty.

## 7. Test instance
- `tests/single-machine-tardiness.json`: 8 jobs, release dates, weights 1-4, min weighted tardiness = 110. SOURCE: brute force over all 8 factorial = 40,320 orders, each scheduled as early as releases allow.
- `tests/single-machine-tardiness-setup.json`: 7 jobs with sequence-dependent setups (0-5), min weighted tardiness = 38. SOURCE: brute force over all 7 factorial = 5,040 orders.
Illustrative numbers.

## 8. Scale
Measured on Mario's PC Linux VM (4 cores, 8 workers), NOT Render: weighted tardiness, random dues: 10 jobs 0.5 s, 15 jobs 4.8 s (both proven); 20, 40, 80 jobs hit the 30 s limit with a schedule (not proven). This problem is NP-hard; beyond about 15 jobs expect "good, not proven best". On the 0.5 CPU server keep to about 10-15 jobs for proven answers.

## 9. Infeasibility
Only hard deadlines (with releases and setups) can make it infeasible: the work before a deadline is more than the time available. Rerun with `"elastic": true`: each unit past a deadline costs 1000 x largest weight (recorded); `jobs[].over_deadline` says which deadline slips and by how much. Due dates never cause infeasibility (they are soft).

## 10. Report
- The order, start/finish per job, which jobs are late and by how much, the chosen total (and the others from `summary` for comparison).
- Compare with the simple rules people use (earliest due date, shortest job first) when helpful: run them as fixed orders by hand from the `jobs` data.
- Value of a change: re-solve (e.g. one job's due date moved, a setup removed) and quote the difference; no shadow prices.
- `time_limit`: valid order, not proven best.

## 11. Variants
- Batch families (setup only when the family changes): put family-to-family values in `setup`.
- Earliness penalties (just-in-time): add E_j >= d_j - C_j to the objective (not in template).
- Machine downtime windows: fixed intervals in the NoOverlap (not in template).
- Precedence between jobs: s_b >= C_a (not in template).
