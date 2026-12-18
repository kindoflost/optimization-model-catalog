# Machine shop: what order to run the orders so the fewest are late

## 1. Id / engines / redirect
- Id: `shop-order-sequence`  Engines: `single-machine-tardiness` (one bottleneck machine), `parallel-machines` (several machines that can each do the order), `job-shop` (each order visits several machines in its own route)  Hosted-tool redirect: none (projects with task dependencies and people: Project Scheduler - https://gantt.kindoflost.com)

## 2. In their words
- "I have 12 orders on the CNC this week, which do I run first so I don't miss ship dates?"
- "A rush order just came in for Thursday, where do I slot it without blowing up everything else?"
- "Mill 2 broke down until noon tomorrow, re-plan the rest."
- "Big customer orders matter more than the small ones; changeovers between materials eat an hour."
- "Each part goes lathe, then mill, then deburr, but not all parts need all three."
Looks like but isn't:
- Same route for every order (cut -> weld -> paint): `flow-shop`.
- How many to make per week and how much stock to carry: `lot-sizing` / `multi-period-production`.
- Project with task dependencies and crew counts (Gantt): Project Scheduler (hosted).
- Live re-dispatch every few minutes from the shop floor: out of scope (dispatch rule / rules engine).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Ship dates | `jobs[].due` (whole time units, e.g. hours from now) | template field |
| Some customers matter more | `jobs[].weight` | template field |
| Promised "must ship by" | `jobs[].deadline` (hard); `elastic: true` shows what slips | template field |
| Rush order arrives later | new job with `release` = arrival time, high `weight` | template field |
| Changeover depends on previous part | `setup` {a: {b: time}} (single machine only) | template field |
| Changeovers on parallel machines / job shop | add circuit per machine as in single-machine card | custom model: per machine m, AddCircuit over its jobs with s_b >= C_a + setup_ab when arc a->b on m; send the extended model to `solve` as algebraic text |
| Machine down from t1 to t2 | add a dummy job "DOWN" with duration t2-t1, `release` t1, `deadline` t2, `due` t2, `weight` 0 (`machines`: [that machine] in parallel-machines; one operation on that machine in job-shop) | data prep |
| Re-plan mid-week | drop finished jobs; reset time 0 = now; in-progress job: remaining duration with `deadline` = remaining duration (forces it first on its machine) | data prep |
| Order can only run on some machines | `jobs[].machines` (parallel-machines) | template field |
| Machine speeds differ | `duration` as {machine: time} (parallel-machines) | template field |
| An operation may use any of several machines (flexible job shop) | optional intervals per alternative machine | custom model: x_om binary, sum_m x_om = 1, optional interval per (o,m) in that machine's NoOverlap; send the extended model to `solve` as algebraic text |
| Operator needed, fewer operators than machines | cumulative over operations | custom model: AddCumulative(intervals, demand 1, capacity = operators); send the extended model to `solve` as algebraic text |
| Overtime / shift calendar | treat non-working hours as dummy DOWN jobs, or count only working hours in the time unit | data prep |
| Early finish penalty (just-in-time) | E_j >= d_j - C_j added to objective | custom model; send the extended model to `solve` as algebraic text |

## 4. Data to collect
- Per order: name, run time (whole units, e.g. hours or minutes), ship date as time from now. MUST ask; never invent.
- Which orders are hard deadlines vs "try to". Must ask.
- Importance weights (or "all equal"). Changes the answer: ask.
- Changeover times between part families, if any. Ask.
- Machines each order can use, and route per order (job shop). Ask.
- Breakdowns / blocked windows, and what is already running now.

## 5. Mapping to the engine input
Orders -> `jobs`; run time -> `duration`; ship date -> `due`; promise -> `deadline`; rush arrival -> `release`; changeovers -> `setup`. Breakdown -> dummy job. Example (`single-machine-tardiness`, hours from Monday 7:00; machine down hours 10-14; rush pump arrives at hour 2):
```json
{"jobs": [
 {"name": "Hydraulic-fitting", "duration": 3, "due": 6, "weight": 1, "deadline": 3},
 {"name": "Bracket-500", "duration": 4, "due": 10, "weight": 1},
 {"name": "Shaft-20", "duration": 6, "due": 12, "weight": 2},
 {"name": "Flange-80", "duration": 2, "due": 8, "weight": 1},
 {"name": "RUSH-pump", "duration": 3, "due": 9, "weight": 5, "release": 2},
 {"name": "DOWN-maintenance", "duration": 4, "due": 14, "weight": 0, "release": 10, "deadline": 14}
], "objective": "weighted_tardiness",
 "setup": {"Shaft-20": {"Flange-80": 1}, "Flange-80": {"Shaft-20": 1}}}
```
Runs: status optimal, objective 30 (order Hydraulic-fitting, RUSH-pump, Bracket-500, DOWN, Flange-80, Shaft-20; Flange 8 h late, Shaft 11 h late x weight 2).

## 6. Check back with the person
- Is the ship date a promise (deadline) or a target (due)?
- Are the weights right: is the rush order really worth 5 normal orders?
- Can an order be split or run on another machine?
- Does a changeover happen after a breakdown (re-setup)? The dummy job assumes changeover 0 around it.
- Time unit and "now": all times counted from the same start?

## 7. Report in their terms
- Run list with start/finish clock times; late orders and by how many hours; total weighted lateness.
- `binding` deadlines = promises with zero slack: any delay breaks them.
- What-if by re-solving: "if the rush order waits until tomorrow, lateness drops from X to Y"; "one more hour of overtime is worth ...". No shadow prices (CP).

## 8. When to switch
- Engine card scale: single machine proven to about 15 jobs ("20, 40, 80 jobs hit the 30 s limit"); parallel makespan "60x5 6.4 s (proven)"; job shop "10x10 0.6 s", "15x15 hit 30 s". Beyond: report "good, not proven best".
- Same route for all orders: `flow-shop`. Task networks with crews: Project Scheduler. Batch sizes and stock: `lot-sizing`. Minute-by-minute dispatch: out of scope.
