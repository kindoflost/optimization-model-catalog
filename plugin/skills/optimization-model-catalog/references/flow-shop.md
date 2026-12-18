# Flow-shop scheduling

## 1. Id / family / solver / redirect
- Id: `flow-shop`  Family: scheduling, several stages, same route for every job  Solver: OR-Tools CP-SAT (NoOverlap per machine, order literals for permutation)
- Hosted-tool redirect: none

## 2. Recognition cues
- "Every order goes cut -> weld -> paint (same line); in what order do I release them?"
- "Two-step process (print then bind, wash then dry): finish the batch as early as possible" (2 machines = Johnson's rule).
- "Production line with stations in series; some products skip a station" (duration 0).
- "Minimise late orders on a line with several stations."
Looks like but isn't:
- Jobs visit machines in DIFFERENT orders: `job-shop`.
- One station only: `single-machine-tardiness`; several identical machines at one stage: `parallel-machines`.
- Several parallel machines at each stage (hybrid/flexible flow shop): not in template (variant).
- How much to make per period: `multi-period-production` / `lot-sizing`.

## 3. Data schema
```json
{"machines": ["Cut", "Weld", "Paint"],
 "jobs": [{"name": "J1", "durations": [4, 7, 3], "due": 30, "weight": 1, "release": 0},
          {"name": "J2", "durations": {"Cut": 6, "Weld": 0, "Paint": 5}}],
 "objective": "makespan", "permutation": true, "elastic": false,
 "options": {"time_limit": 30, "workers": 8}}
```
- `machines` in processing order. `durations`: list in that order or {machine: time}; 0 = job skips the machine. Non-negative WHOLE numbers; strings accepted.
- `permutation`: true (default, recorded) = same job order on every machine; false = jobs may pass each other between machines.
- `objective`: `makespan` (default without due dates), `weighted_tardiness` (default with due dates), `weighted_completion`, `max_lateness`, `late_jobs`.

## 4. Formulation
- Interval per (job, machine); start on machine k >= end on machine k-1; start on first machine >= r_j.
- NoOverlap per machine (zero-time operations left out).
- Permutation: one literal y_ab per pair; y_ab implies a before b on every machine both use, not y_ab implies b before a.
- C_j = end on the last machine; objective and deadlines as in `single-machine-tardiness`.

## 5. Template
`templates/flow_shop.py` (helpers `_sched_common.py`). Solution: `schedule` {machine: [{job, start, end}]}, `sequence` per machine, `job_order` (permutation), `busy` time and `utilisation_pct` per machine, `jobs`, `summary`. `binding` = busiest machine(s) (bottleneck, makespan objective) and deadlines met with zero slack. No duals.

## 6. Pre-solve checks
- Error: missing machines/jobs, a durations list of the wrong length, missing/invalid time, repeated names, due missing when needed.
- Warns: over 30 jobs (may not prove optimal).
- Records: permutation default, objective default, weight 1, release 0, elastic penalty.

## 7. Test instance
- `tests/flow-shop.json`: 7 jobs x 3 machines, permutation, min makespan 55. SOURCE: brute force over all 7 factorial = 5,040 orders with the completion recursion; for 3 machines a permutation schedule is optimal for makespan, and the template with permutation false also gives 55.
- `tests/flow-shop-johnson.json`: 10 jobs x 2 machines, min makespan 90. SOURCE: Johnson's rule (Johnson 1954, provably optimal for 2 machines) simulated in plain Python.
Illustrative numbers.

## 8. Scale
Mario's PC Linux VM (4 cores, 8 workers), NOT Render, permutation makespan, times 1-99: 10x5 0.2 s, 20x5 6.1 s (proven); 20x10 and 50x10 hit 30 s (good order, not proven). On the 0.5 CPU server expect proven answers to about 15-20 jobs x 5 machines.

## 9. Infeasibility
Only hard deadlines (with releases) can cause it. Elastic: `"elastic": true` (each unit past a deadline costs 1000 x largest weight, recorded); `jobs[].over_deadline` shows which slip.

## 10. Report
- Job order (and per-machine order if not permutation), Gantt-style table, makespan or lateness totals, late jobs.
- Bottleneck: the busiest machine and its utilisation; speeding it up is the first lever - quote the change by re-solving.
- `time_limit`: valid plan, not proven best.

## 11. Variants
- Buffers limited / no-wait (no waiting between stations): add end_{k} = start_{k+1} (no-wait) - not in template.
- Hybrid flow shop (parallel machines per stage): combine with `parallel-machines` (not in template).
- Setup times per machine depending on the previous job: circuit per machine (not in template).
