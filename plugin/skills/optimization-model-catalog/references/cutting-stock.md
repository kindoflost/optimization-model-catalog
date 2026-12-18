# 1-D cutting stock (pattern generation)

## 1. Id / family / solver / redirect
- Id: `cutting-stock`  Family: packing / column generation  Solver: HiGHS LP master + HiGHS MILP knapsack pricing, then HiGHS MILP over generated patterns
- Hosted-tool redirect: none

## 2. Recognition cues
- "We buy 6 m bars and need 97 pieces of 45 cm, 610 of 36 cm...; how do we cut with the least waste?"
- "Paper / steel / film rolls of one width slit into customer widths."
- "Lumber, pipe, rebar, cable, extrusions: fewest stock lengths for this cut list."
- "Which cutting patterns should we set on the saw and how many times each?"
- "How many rolls do I need to order?"
Looks like but isn't:
- Few, all-different items: `bin-packing` (same idea).
- Several stock lengths with different prices: variant (not this template).
- 2-D sheets (glass, plywood): `rectangle-packing` / out of scope for guillotine cutting.
- Leftovers kept for later (usable offcuts have value): variant.

## 3. Data schema
```json
{"stock_length": 100, "kerf": 0,
 "pieces": [{"name": "45 cm", "length": 45, "demand": 97}],
 "options": {"time_limit": 30}}
```
- `stock_length`, `length`, `kerf` in one unit. `demand` whole pieces. `kerf` (saw width) optional, default 0 and recorded.

## 4. Formulation
- Pattern p = how many of each piece one bar yields, a_ip, with sum_i (l_i + kerf) a_ip <= L.
- Master: minimise sum_p x_p subject to demand[i]: sum_p a_ip x_p >= d_i; x_p >= 0 (LP) then integer.
- Pricing (column generation): with LP duals pi_i, solve max sum_i pi_i a_i s.t. sum_i (l_i + kerf) a_i <= L, a_i integer, a_i <= d_i. Add the pattern if its value above 1; stop when none is.
- Start: one single-piece pattern per piece.
- LP optimum gives a bound: bars >= ceil(LP). The integer master over the generated patterns is a heuristic; it is proven optimal only when it equals that bound.

## 5. Template
`templates/cutting_stock.py`, `solve(data)`. Solution keys: `patterns` [{cut: {piece: count}, bars, waste_per_bar}], `bars_used`, `lp_bound`, `surplus_pieces`, `waste_total`, `piece_value_in_bars` (LP duals). Status `optimal` when bars = ceil(LP bound), otherwise **`feasible`** (good plan, not proven) - a status the other templates do not use. Half the time limit goes to pattern generation, the rest to the integer step.

## 6. Pre-solve checks
- Error on missing stock length/length/demand, non-positive length, non-whole demand, duplicate names.
- A piece longer than the stock returns `infeasible` naming it.
- Records: kerf default 0, or kerf charged once per piece (slightly conservative); one stock length, unlimited stock; surplus pieces allowed.

## 7. Test instance
`tests/cutting-stock.json`: rolls of 100, pieces 45/36/31/14 with demand 97/610/395/211. LP bound 452.25, optimum 453. SOURCE: Chvátal, Linear Programming (1983), cutting-stock chapter (edition/page not checked); re-checked by enumerating all 37 feasible patterns in plain Python and solving with scipy linprog (452.25) and scipy milp (453).

## 8. Scale
Measured on Mario's PC (Linux VM), not on the server: 4 piece types 0.1 s; 10 types 0.4 s (proven); 30 types 3.9 s (1 bar above the bound, `feasible`); 60 types 30 s (2 bars above the bound). Estimate for the small server: up to about 30 piece types with demand in the hundreds within 60 s. Large demands are fine (counts are integers, not separate items).

## 9. Infeasibility
Only a piece longer than the stock (with kerf). Say which and offer a longer stock or splitting the piece. No elastic mode.

## 10. Report
- The cutting plan: "cut 206 rolls as 36+36+14+14 (no waste), 49 rolls as 45+45 (10 waste)...", bars to buy, total waste and %.
- Lower bound and whether the plan is proven best; if `feasible`, say it is at most N bars above best.
- Surplus pieces. `piece_value_in_bars`: how much stock each piece really costs (a 45 cm piece = 0.5 roll).
- Fewer distinct patterns (fewer saw setups) can matter more than one bar: mention the number of patterns.

## 11. Variants
- Several stock lengths/prices: one pricing problem per stock, cost in the master.
- Limit on number of patterns (setups): add binaries per pattern (harder).
- Exact demand (no surplus): = instead of >=.
- Usable offcuts: value leftovers above a minimum length.
- 2-D: out of scope here.
