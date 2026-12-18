# Assign people to tasks or sales territories with workload limits

## 1. Id / engines / redirect
- Id: `people-to-tasks-territories`  Engines: `assignment` (one task per person), `generalized-assignment` (several tasks per person up to a workload limit)
- Hosted-tool redirect: none (balanced teams: Balanced Group Maker https://group-maker.kindoflost.com; 24/7 shift rosters: Shift Scheduler https://staff-scheduling.kindoflost.com/shift-schedule)

## 2. In their words
- "Split these 5 territories among 3 reps; each rep has at most 40 hours a week of travel and calls."
- "Who should take which client so travel cost is lowest and nobody is overloaded?"
- "Assign each new hire to one mentor."
- "Give each developer tickets up to their capacity, best skill fit."
- "Cara can't cover East (no license there)."
Looks like but isn't:
- People over days and shifts with rest rules -> Shift Scheduler (hosted).
- Teams that mirror the overall mix -> Balanced Group Maker (hosted).
- Draw the territories themselves from zip codes (contiguity, balance) -> custom districting model (out of these templates).
- Order of visits within a territory -> Fleet Route Optimizer.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| One task each | `assignment` with `workers`, `tasks`, `cost` | template field |
| Workload limit per person | `generalized-assignment` agent `capacity` + `size` per job | template field |
| Same task takes different time by person | `size` per agent and job {"Ana": {"North": 18}} | template field |
| Person can't do a task | leave the pair out of `cost`/`profit` | template field |
| Scores instead of costs | `profit` or `sense: "max"` | template field |
| Some tasks may stay unassigned | `assign_all: false` | template field |
| Show who would be overloaded if all must go | `elastic: true` with `assign_all: true` | template field |
| Fairness: minimum load per person | sum_j s_aj x_aj >= Min_a | custom model (send the extended model to `solve` as algebraic text) |
| Balance loads (minimise the max load) | z >= load_a, minimise z (or cost + weight * z) | custom model |
| Two tasks not to the same person | x_aj + x_ak <= 1 | custom model |
| Keep current owner unless big gain | subtract a "stay" bonus from the current pair's cost | data prep |
| Hours and budget both limited | one capacity row per resource | custom model |
| Territory = many accounts | sum account hours per territory first; territory is the job | data prep |

## 4. Data to collect
- People: name, capacity in one unit (hours/week, accounts) (must ask).
- Tasks/territories: name, workload (hours) per task or per person-task (must ask).
- Cost or score per person-task pair (travel cost, skill fit) (must ask what "best" means).
- Forbidden pairs; whether every task must be covered; fairness wishes.

## 5. Mapping to the engine input
- Person -> `agents` [{name, capacity}]; territory -> `jobs`; travel cost -> `cost[person][territory]`; hours -> `size`.
Example (weekly hours; Cara has no East pair):
```json
{"agents":[{"name":"Ana","capacity":40},{"name":"Ben","capacity":40},{"name":"Cara","capacity":30}],
 "jobs":["North","South","East","West","Central"],
 "cost":{"Ana":{"North":10,"South":30,"East":20,"West":25,"Central":12},
         "Ben":{"North":28,"South":8,"East":15,"West":22,"Central":14},
         "Cara":{"North":20,"South":24,"West":6,"Central":11}},
 "size":{"North":18,"South":20,"East":15,"West":22,"Central":16},"sense":"min","assign_all":true}
```
Runs: status optimal, objective 51 (Ana North + Central 34 h, Ben South + East 35 h, Cara West 22 h).

## 6. Check back with the person
- Is the workload limit hard, or can someone go a bit over?
- Must every territory be covered now?
- Should loads be even, or is cheapest fine even if uneven?
- Are the costs per week in the same unit as the capacity period?

## 7. Report in their terms
- Who gets what, each person's hours vs limit, total cost or score.
- Full people (`binding`): re-solve with +1 unit of capacity to value overtime or a hire.
- `assignment` duals: which task is hardest to staff.
- Point out uneven loads if fairness was not modelled.

## 8. When to switch
- Scale (engine cards): assignment about 500 x 500 dense on the small server; generalized-assignment about 20 x 100 proven, bigger returns a plan within a fraction of a percent.
- Shifts over days -> Shift Scheduler; balanced mix -> Balanced Group Maker; drawing territory borders -> custom districting model.
