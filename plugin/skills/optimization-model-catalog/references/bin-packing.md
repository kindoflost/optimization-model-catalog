# Bin packing, 1-D (MILP)

## 1. Id / family / solver / redirect
- Id: `bin-packing`  Family: packing  Solver: first-fit-decreasing -> column generation (HiGHS LP + knapsack DP pricing) -> HiGHS MILP check only if needed
- Hosted-tool redirect: none

## 2. Recognition cues
- "What is the fewest boxes / trucks / pallets I need for all these items?"
- "Fit these files onto the fewest drives / these jobs into the fewest 8-hour days."
- "Each container holds 100 kg; how do I split the load?"
- "How many rolls/bars do I need" when only the count matters (for cutting plans with saw width and surplus pieces use `cutting-stock`).
- "Minimize the number of trips."
Looks like but isn't:
- Not everything has to go, maximize value: `knapsack` / `multiple-knapsack`.
- Cutting bars or rolls with saw width, surplus pieces allowed, waste reported: `cutting-stock` (same engine idea, cutting-plan output).
- Shapes matter (2-D boxes on a floor): `rectangle-packing`.
- Trips also need a route: Fleet Route Optimizer.
- Two limits (weight and volume): variant below, not this template.

## 3. Data schema
```json
{"bin_capacity": 100,
 "items": [{"name": "Box 52", "size": 52, "quantity": 2}],
 "options": {"time_limit": 30}}
```
- `size` and `bin_capacity` in one unit (kg, GB, hours). `quantity` optional, default 1 (whole number).

## 4. Formulation
Three steps, stopping as soon as the answer is proven:
1. First-fit-decreasing (FFD). LB = max(ceil(total size / capacity), number of items bigger than half a bin). If FFD = LB, done.
2. Column generation: items grouped by size; master LP "cover each size's count with bin patterns, fewest bins"; new patterns from a bounded-knapsack dynamic program on the duals (sizes with up to 4 decimals are scaled to whole numbers; otherwise a HiGHS knapsack MILP). Stops early when the Farley bound (LP / best pattern value) rounds up to the same number. Integer master on the generated patterns; if it equals ceil(LP), proven optimal (this is almost always the case: ceil(LP) is the bin-packing optimum on nearly all practical instances).
3. Only if step 2 is not proven: the assignment MILP below, warm-started from the best packing, with LB raised to ceil(LP). Skipped when bins x items above 30,000 (best packing returned, not proven).
Assignment MILP:
- Variables: y_b binary (bin b used), x_ib integer 0..min(q_i, floor(C/s_i)) copies of item i in bin b.
- Objective: minimise sum_b y_b.
- all[i]: sum_b x_ib = q_i.
- capacity[b]: sum_i s_i x_ib <= C y_b.
- order[b]: y_b <= y_{b-1} (symmetry breaking); lower_bound: sum_b y_b >= LB.

## 5. Template
`templates/bin_packing.py`, `solve(data)`. Solution keys: `bins` {"Bin 1": {item: count}}, `fill`, `bins_used`, `lower_bound`. Objective = bins used. No binding/duals. Time limit default 30 s, cap 60; at the limit returns the best packing found (FFD, column generation or MILP) and the proven minimum. Needs numpy (installed with ortools).

## 6. Pre-solve checks
- Error on missing size or capacity, non-positive size/capacity, non-whole quantity, duplicate names.
- An item bigger than a bin returns `infeasible` naming it.
- Records: size is the only dimension (no shape, weight or stacking rules).

## 7. Test instance
`tests/bin-packing.json`: 12 items (sizes 17-57), capacity 100. Optimum 5 bins (= ceil(494/100)); first-fit-decreasing needs 6, so the column-generation path is tested. SOURCE: exact subset dynamic program in plain Python. Random illustrative sizes.

## 8. Scale
Measured on Mario's PC (Linux VM), not on Render (0.5 CPU, expect a few times slower). Random sizes 20-80, capacity 100, all proven optimal: 40/60/200 items 0.06-0.13 s (before the Dec 14 speed-up: 30 s time limit, not proven); 1,000 items 0.3 s. Sizes with 2 decimals: 200 items about 1 s, 500 items 4-7 s. Sizes with many decimals (not on a 4-decimal grid) fall back to MILP pricing: 50 items hit 30 s at 19 bins vs bound 18 (same as before). Round sizes to the precision that matters (e.g. 0.01 kg) to keep the fast path.

## 9. Infeasibility
Only an item larger than a bin. Say which, and offer: split it, bigger bins, or leave it out. No elastic mode (with enough bins everything else always fits).

## 10. Report
- Number of bins, and the minimum possible (lower bound); if equal, say it is proven best.
- A list per bin: what goes in, fill %. Point out the emptiest bin ("bin 6 is 30% full: three small items could be shipped another way").
- If `time_limit`, give found vs minimum.

## 11. Variants
- Weight and volume limits: second capacity row per bin.
- Bins of several sizes/costs: y per bin type with cost (variable-size bin packing).
- Items that cannot share a bin: x_ib + x_jb <= 1.
- Cutting plan with saw width and waste report: `cutting-stock`.
- 2-D shapes: `rectangle-packing`.
