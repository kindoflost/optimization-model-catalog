# Generalized assignment (MILP)

## 1. Id / family / solver / redirect
- Id: `generalized-assignment`  Family: assignment with capacities (MILP)  Solver: HiGHS MILP
- Hosted-tool redirect: none

## 2. Recognition cues
- "Give each job to one machine / person / truck; each has limited hours or space."
- "Assign orders to warehouses, each with a capacity, cost depends on the pair."
- "Which card slots to sell to which broker this cycle; each broker takes at most N" (tradeline payouts, situation card `situations/tradeline-payouts.md`).
- "Split clients among advisors by workload, each advisor has max hours."
- "Assign courses to rooms / tasks to developers with capacity, pick best value."
Looks like but isn't:
- One job per agent exactly: `assignment` (LP, faster).
- Jobs can be split across agents: `transportation`.
- All agents identical, minimise the number used: `bin-packing`.
- One knapsack, pick a subset: `knapsack`; several identical-value knapsacks: `multiple-knapsack`.

## 3. Data schema
```json
{"agents": [{"name": "BrokerA", "capacity": 4}], "jobs": ["Card1", "Card2"],
 "profit": {"BrokerA": {"Card1": 120}}, "size": {"Card1": 1, "Card2": 2},
 "sense": "max", "assign_all": false, "elastic": false, "options": {"time_limit": 30}}
```
- `cost` (minimise) or `profit` (maximise) [agent][job]; missing pair = not allowed. `sense` default: min with cost, max with profit (recorded).
- `size`: per job (`{"Card1": 1}`) or per agent and job (`{"BrokerA": {"Card1": 1}}`). Same unit as `capacity`.
- `assign_all`: true = every job must be placed; false = jobs may be skipped. Missing = true (recorded, affects answer).

## 4. Formulation
- Variables: x_aj binary.
- Objective: min (or max) sum_aj v_aj x_aj.
- job[j]: sum_a x_aj = 1 (assign_all) or <= 1.
- capacity[a]: sum_j s_aj x_aj <= Cap_a.
- Elastic (assign_all only): job[j] gets unassigned_j binary with penalty.

## 5. Template
`templates/generalized_assignment.py`, `solve(data)`. Solution keys: `assign` {job: agent}, `load` per agent, `unassigned`. Objective = sum of values (penalties excluded). `binding` = full agents. No duals (MILP). If the time limit hits before any plan exists, returns `time_limit` with a warning and no plan.

## 6. Pre-solve checks
- Error if capacity, size or values missing / non-numeric, names repeat; (assign_all, non-elastic) a job no allowed agent can fit.
- Warns if total job size above total capacity with assign_all (size per job only).
- Records: missing pairs forbidden; sense and assign_all defaults.

## 7. Test instance
`tests/generalized-assignment.json`: 3 brokers (capacity 4/3/3) x 7 cards (size 1-2), one forbidden pair, maximise payout, skipping allowed. Optimum 958 (Card7 skipped). SOURCE: brute force over all 4 to the power 7 = 16,384 choices (each card to one broker or skipped), capacity checked. Random illustrative numbers, tradeline-style framing.

## 8. Scale
Measured on Mario's PC (Linux VM), not Render (allow a few times longer). Random cost 10-50, size 5-25, capacity 80% of average load (tight), 30 s limit, 3 seeds: 20 x 100 1-7 s proven; 20 x 200 2 of 3 hit 30 s with gap 0.2%; 30 x 300 2 of 3 hit 30 s with gap 0.1%. So "hit the limit" here means within about 0.2% of optimal, not a poor plan. Speed-ups tried in 1.4b and rejected: CP-SAT (1 and 4 workers) was worse than HiGHS on every size (e.g. 20 x 200: 2,457 vs 2,426); a regret-greedy + swap warm start gave identical results (HiGHS finds as good quickly). Estimate for the small server: about 20 x 100 proven; bigger ones return a plan within a fraction of a percent.

## 9. Infeasibility
Causes (assign_all): total size above total capacity; a big job that fits no allowed agent; forbidden pairs. Elastic: each unplaced job costs 1000 x largest value (recorded); or set assign_all false (no penalty, skips whatever doesn't pay). Report which jobs didn't fit and which agents are full.

## 10. Report
- Job -> agent list, each agent's load vs capacity, total cost/profit, skipped jobs.
- Value of capacity: re-solve with one more unit at a full agent and quote the change (no shadow prices for MILP).
- Tradelines: say the payouts are the person's own broker numbers; this is a calculation, not advice.
- `time_limit`: good plan, not proven best.

## 11. Variants
- Several capacity resources per agent (hours and money): one capacity row per resource.
- Minimum load per agent: sum_j s_aj x_aj >= Min_a.
- Conflicts (two jobs not with the same agent): x_aj + x_ak <= 1.
- Multi-cycle (tradelines over cycles): index agents by cycle.
