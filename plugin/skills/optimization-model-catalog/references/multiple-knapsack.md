# Multiple knapsack (MILP)

## 1. Id / family / solver / redirect
- Id: `multiple-knapsack`  Family: selection + assignment to containers  Solver: HiGHS MILP
- Hosted-tool redirect: none (delivery routes: Fleet Route Optimizer https://routing.kindoflost.com)

## 2. Recognition cues
- "I have 3 trucks with different capacities; which orders go on which truck to ship the most value?"
- "Several budgets/teams/machines, each with a limit; pick and place jobs to earn the most."
- "Not everything fits; what do we leave behind and where does the rest go?"
- "Load these containers so the most valuable cargo goes out today."
- "Order I1 can only go on Truck 1 or 2."
Looks like but isn't:
- One container: `knapsack`.
- Everything must go, use the fewest containers: `bin-packing`.
- Cost/value depends on which container (person-to-task with costs): `generalized-assignment`.
- The truck then drives stops in order: Fleet Route Optimizer.
- Shapes matter (boxes on a pallet floor): `rectangle-packing`.

## 3. Data schema
```json
{"items": [{"name": "I1", "value": 48, "weight": 30}],
 "knapsacks": [{"name": "Truck 1", "capacity": 50}],
 "allowed": {"I1": ["Truck 1", "Truck 2"]},
 "assign_all": false, "elastic": false, "options": {"time_limit": 30}}
```
- `weight` and `capacity` in one unit. `value` in one currency (may be omitted only when `assign_all` is true).
- `allowed` optional: item -> list of knapsacks it may use (default all). `assign_all`: every item must be placed.

## 4. Formulation
- Variables: x_ij binary, item i in knapsack j (only allowed pairs where w_i <= c_j).
- Objective: maximise sum_ij v_i x_ij.
- once[i]: sum_j x_ij <= 1 (= 1 with assign_all).
- capacity[j]: sum_i w_i x_ij <= c_j.
- Elastic (only with assign_all): once[i] gets left_out_i, penalised.

## 5. Template
`templates/multiple_knapsack.py`, `solve(data)`. Solution keys: `assignment` {knapsack: [items]}, `unassigned`, `load`, `total_value`. Objective = total value placed. `binding` = full knapsacks. No duals. Time limit default 30 s, cap 60; at the limit returns the best packing and the upper bound on value.

## 6. Pre-solve checks
- Error on missing weight/capacity, missing value (unless assign_all), duplicate names, `allowed` naming unknown items or knapsacks.
- Warns: negative data; an item that fits in no allowed knapsack; with assign_all, total weight above total capacity.
- Records: whole items, at most one knapsack, value independent of knapsack, items may be left out (or not, with assign_all).

## 7. Test instance
`tests/multiple-knapsack.json`: 9 items, 3 trucks (50, 45, 30), I1 only on Truck 1 or 2. Optimum 211. SOURCE: hand-checked by brute force over all 4 to the power 9 placements in plain Python. Illustrative numbers.

## 8. Scale
Measured on Mario's PC (Linux VM), not on the server: 20 items x 3 knapsacks 0.1 s; 30 x 3 between 0.3 s and the 30 s limit depending on the data (identical knapsacks make the proof slow: many equivalent solutions); 60 x 5 and 100 x 10 hit the 30 s limit with a good plan. Estimate for the small server: proven optimal up to about 30 items; beyond, expect a good plan plus a bound. Dec 14 speed-up test (18 fixed-seed cases, 30x3 to 100x10, identical and mixed containers): at the 30 s limit the plan is already within 0.1-0.8% of the proven bound. Symmetry breaking for identical containers (load ordering, item-index ordering), a greedy warm start and CP-SAT (1 worker) gave no reliable gain (plans within run-to-run noise, load ordering worse on 100x10), so none was kept. Quote the gap rather than waiting longer.

## 9. Infeasibility
Only with `assign_all`: total weight above total capacity, an item that fits nowhere it is allowed, or items too lumpy to fit even if total weight is fine. Elastic: items may be left out at a penalty (default 1000 x largest value, recorded); report which.

## 10. Report
- A table per knapsack: items, load / capacity; what was left out and why (too heavy for any allowed knapsack, or lower value per unit of space).
- Total value placed. To value more capacity in one knapsack, re-solve with it raised and report the change (no shadow prices in a MILP).
- If `time_limit`, give the value found and the upper bound.

## 11. Variants
- Value or cost depends on the knapsack: `generalized-assignment`.
- Several limits per knapsack (weight and volume): add a second capacity row.
- Item may be split across knapsacks: LP (transportation-like).
- Fixed cost to use a knapsack (truck): add a binary per knapsack.
- Identical knapsacks: add ordering constraints to break symmetry.
