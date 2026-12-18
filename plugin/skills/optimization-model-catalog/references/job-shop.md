# Job-shop scheduling

## 1. Id / family / solver / redirect
- Id: `job-shop`  Family: scheduling, routes differ by job  Solver: OR-Tools CP-SAT (NoOverlap per machine)
- Hosted-tool redirect: none (projects with precedence networks and resource levelling: Kind of Lost project scheduler)

## 2. Recognition cues
- "Machine shop: each order has its own routing (lathe -> mill -> grind, or mill -> drill); when does each step run?"
- "Shared equipment, each job needs it in a different sequence; finish everything soonest / fewest late orders."
- "Repair shop / lab: samples go through different instruments in different orders."
- Maintenance work orders that each need several crews/bays in sequence (situation card `situations/maintenance-windows.md`).
Looks like but isn't:
- Same route for every job: `flow-shop` (stronger, faster).
- One machine: `single-machine-tardiness`; one stage with alternative machines: `parallel-machines`.
- An operation may use any of several machines (flexible job shop): variant, not in template.
- Activities with precedence networks and resource amounts (RCPSP, Gantt): project scheduler.

## 3. Data schema
```json
{"jobs": [{"name": "J1", "operations": [{"machine": "Lathe", "duration": 3}, {"machine": "Mill", "duration": 5}],
           "due": 20, "weight": 1, "release": 0, "deadline": null}],
 "machines": ["Lathe", "Mill"], "objective": "makespan", "elastic": false,
 "options": {"time_limit": 30, "workers": 8}}
```
- `operations` in route order; also accepted as [machine, duration] pairs. Non-negative WHOLE durations; strings accepted. A job may use a machine twice.
- `machines` optional (inferred); if given, operations must use only those.
- `objective`: `makespan` (default without due dates), `weighted_tardiness` (default with due dates), `weighted_completion`, `max_lateness`, `late_jobs`.

## 4. Formulation
- Interval per operation; start of op k+1 >= end of op k; first op start >= r_j.
- NoOverlap on each machine. C_j = end of last operation.
- Objective and deadlines as in `single-machine-tardiness`.

## 5. Template
`templates/job_shop.py` (helpers `_sched_common.py`). Solution: `schedule` {machine: [{job, op, start, end}]}, `sequence` per machine, `busy` and `utilisation_pct` per machine, `jobs`, `summary`. `binding` = machines whose last operation ends at the makespan, deadlines met with zero slack. No duals.

## 6. Pre-solve checks
- Error: job without operations, operation without machine or with a bad duration, machine not in the given list, repeated job names, due missing when needed.
- Warns: over 300 operations (may not prove optimal).
- Records: objective default, weight 1, release 0, elastic penalty.

## 7. Test instance
- `tests/job-shop.json`: 4 jobs x 3 machines, min makespan 27. SOURCE: brute force over all 6 to the power 3 = 216 machine-order combinations, cyclic ones dropped, earliest-start schedule by longest path.
- `tests/job-shop-ft06.json`: Fisher & Thompson ft06 (6 x 6), published optimum 55 (Muth & Thompson 1963). Data typed from memory of the OR-Library file (download was blocked); CP-SAT proves 55, matching the published value.
Illustrative / textbook numbers.

## 8. Scale
Mario's PC Linux VM (4 cores, 8 workers), NOT Render, makespan, random routes, times 1-99: 6x6 <0.1 s, 10x10 0.6 s, 20x10 5.4 s (proven); 15x15 hit 30 s (good schedule, not proven). On the 0.5 CPU server expect proven answers to about 10x10, good-not-proven up to a few hundred operations.

## 9. Infeasibility
Only hard deadlines (with releases) can cause it. Elastic: `"elastic": true` (each unit past a deadline costs 1000 x largest weight, recorded); `jobs[].over_deadline` shows which slip.

## 10. Report
- Gantt-style table per machine, makespan or lateness totals, late jobs, machine utilisation.
- The machine(s) ending at the makespan are where extra capacity helps; quote the gain by re-solving.
- `time_limit`: valid plan, not proven best.

## 11. Variants
- Flexible job shop (alternative machines per operation): optional intervals as in `parallel-machines` (not in template).
- Transfer/setup times between operations: add a lag to the precedence (not in template).
- Machine calendars/downtime: fixed intervals in each NoOverlap (not in template).
- Operators as a second resource: cumulative constraint over operations (not in template).
