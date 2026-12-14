# Bin packing, 1-D (MILP)

## 1. Id / family / solver / redirect
- Id: `bin-packing`  Family: packing  Solver: HiGHS MILP, with first-fit-decreasing start and fallback
- Hosted-tool redirect: none

## 2. Recognition cues
- "What is the fewest boxes / trucks / pallets I need for all these items?"
- "Fit these files onto the fewest drives / these jobs into the fewest 8-hour days."
- "Each container holds 100 kg; how do I split the load?"
- "How many rolls/bars do I need" (only when every piece is a separate item; with long piece lists use `cutting-stock`).
- "Minimize the number of trips."
Looks like but isn't:
- Not everything has to go, maximize value: `knapsack` / `multiple-knapsack`.
- Many pieces of a few lengths cut from bars or rolls: `cutting-stock` (same problem, much faster formulation).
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
- B = bins used by first-fit-decreasing (an upper bound); LB = ceil(total size / capacity).
- Variables: y_b binary (bin b used), x_ib integer 0..min(q_i, floor(C/s_i)) copies of item i in bin b.
- Objective: minimise sum_b y_b.
- all[i]: sum_b x_ib = q_i.
- capacity[b]: sum_i s_i x_ib <= C y_b.
- order[b]: y_b <= y_{b-1} (symmetry breaking); lower_bound: sum_b y_b >= LB.
- If first-fit-decreasing already reaches LB, it is returned as optimal without solving.

## 5. Template
`templates/bin_packing.py`, `solve(data)`. Solution keys: `bins` {"Bin 1": {item: count}}, `fill`, `bins_used`, `lower_bound`. Objective = bins used. No binding/duals. Time limit default 30 s, cap 60; at the limit returns the best packing (or the first-fit-decreasing one if the solver found nothing better) and the proven minimum.

## 6. Pre-solve checks
- Error on missing size or capacity, non-positive size/capacity, non-whole quantity, duplicate names.
- An item bigger than a bin returns `infeasible` naming it.
- Records: size is the only dimension (no shape, weight or stacking rules).

## 7. Test instance
`tests/bin-packing.json`: 12 items (sizes 17–57), capacity 100. Optimum 5 bins (= ceil(494/100)); first-fit-decreasing needs 6, so the MILP path is tested. SOURCE: exact subset dynamic program in plain Python. Random illustrative sizes.

## 8. Scale
Measured on Mario's PC (Linux VM), not on the server: 12–30 items under 3 s; 60 random items hit 10 s with 25 bins vs a bound of 24; 200 items (10 sizes x 20) hit 30 s at 62 vs 60. The assignment formulation is weak on big lists: for more than ~40 items, especially with repeated sizes, solve it as `cutting-stock` (stock_length = bin capacity), which is much tighter.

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
- Many repeated sizes: `cutting-stock`.
- 2-D shapes: `rectangle-packing`.
