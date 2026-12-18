# Linear assignment (LP)

## 1. Id / family / solver / redirect
- Id: `assignment`  Family: assignment / matching (LP, totally unimodular)  Solver: HiGHS LP
- Hosted-tool redirect: none (rosters over days: Shift Scheduler; balanced teams: Balanced Group Maker)

## 2. Recognition cues
- "Assign each person to one job / each truck to one route / each salesperson to one territory."
- "One-to-one matching with a cost or score per pair."
- "Who should take which task to minimise total time?"
- "Match mentors to mentees / referees to games / students to projects (one each)."
- "Some people can't do some tasks."
Looks like but isn't:
- A person can take several jobs up to a capacity (hours, slots, budget): `generalized-assignment`.
- Each job needs several people, or schedules over days: Shift Scheduler / `set-partitioning`.
- Pairs within one group (roommates): not bipartite, not this card.
- Balanced groups/teams: Balanced Group Maker.

## 3. Data schema
```json
{"workers": ["W1", "W2"], "tasks": ["J1", "J2"],
 "cost": {"W1": {"J1": 9, "J2": 4}}, "sense": "min",
 "elastic": false, "options": {"time_limit": 30}}
```
- `cost[worker][task]`: cost, time, or score. Missing pair = not allowed.
- `sense`: "min" or "max" (scores/profits). Missing = min (recorded, affects answer).
- Rectangular allowed: the smaller side is fully assigned, the larger side has leftovers (recorded).

## 4. Formulation
- Variables: x_wt in [0,1] (no integrality needed: the constraint matrix is totally unimodular, the LP optimum is whole).
- Objective: min (or max) sum_wt c_wt x_wt.
- worker[w]: sum_t x_wt = 1 if workers <= tasks, else <= 1.
- task[t]: sum_w x_wt = 1 if tasks <= workers, else <= 1.
- Elastic: the "= 1" rows get a penalised slack (free / open).

## 5. Template
`templates/assignment.py`, `solve(data)`. Solution keys: `pairs` {worker: task}, `value` per pair, `unassigned_workers`, `uncovered_tasks`. Objective = sum of pair values (penalties excluded). Duals on worker/task rows (LP).

## 6. Pre-solve checks
- Error if lists or costs missing, names repeat, a cost is not a number, or (non-elastic) a must-assign worker/task has no allowed pair.
- Records: missing pairs forbidden; sense default; which side is left over.

## 7. Test instance
`tests/assignment.json`: 6 workers x 5 tasks, 4 forbidden pairs, minimise. Optimum 46. SOURCE: scipy.optimize.linear_sum_assignment (Hungarian-type, independent of HiGHS) with forbidden pairs priced at 1e6. Random illustrative numbers.

## 8. Scale
Measured on Mario's PC (Linux VM), not Render (allow a few times longer): 200 x 200 0.7 s; 500 x 500 4.8 s (dense). Estimate for the small server: about 500 x 500 dense comfortably; sparse (many forbidden pairs) goes larger.

## 9. Infeasibility
Causes: forbidden pairs leave someone on the must-assign side with no option, or Hall's condition fails (e.g. 3 tasks that only the same 2 workers can do). Elastic: leaving a required worker/task unassigned costs 1000 x largest value (recorded); report who is left out.

## 10. Report
- The pairs, value of each, total; who is left over (rectangular).
- Duals: the dual of task[t] is what one more unit of cost on t would change, roughly the "price" of that task; a worker row dual is how much that worker saves the plan. Quote in words, e.g. "J3 is the hardest to staff".
- Ties: other equally good matchings may exist; say so if asked to explain a choice.

## 11. Variants
- Capacities (a worker takes several tasks): `generalized-assignment` or transportation with supply above 1.
- Bottleneck assignment (minimise the worst pair): add z >= c_wt x_wt, MILP.
- Preferences / ranks (stable matching): different problem, say so.
- Fairness across groups: extra constraints, MILP.
