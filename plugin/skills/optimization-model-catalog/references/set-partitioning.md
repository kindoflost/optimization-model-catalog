# Set partitioning (MILP)

## 1. Id / family / solver / redirect
- Id: `set-partitioning`  Family: covering, exact (pure 0-1)  Solver: HiGHS MILP
- Hosted-tool redirect: none (delivery routes: Fleet Route Optimizer)

## 2. Recognition cues
- "Every flight leg / task / customer must be in exactly one pairing / route / package."
- "We have candidate crew pairings (or routes, or bundles) with costs; pick a set with no overlap that covers everything."
- "Split these into teams/groups from a list of allowed groups, each item used once."
- "Choose bundles so each item is sold exactly once, most revenue" (`objective: max`).
Looks like but isn't:
- Covering twice is allowed (just wasteful): `set-cover` (easier, always feasible if every element is covered by something).
- You don't have the candidate columns yet, only the raw people/legs: build columns first (or `assignment`, Balanced Group Maker, Fleet Route Optimizer).
- Balanced groups by category mix: Balanced Group Maker.

## 3. Data schema
```json
{"elements": ["leg1","leg2"],
 "sets": [{"name": "pairing7", "cost": 5, "covers": ["leg1","leg2"]}],
 "objective": "min", "elastic": false, "options": {"time_limit": 30}}
```
- `cost` required per set (cost if `min`, value if `max`). `objective` optional (default `min`, recorded).
- `elements` optional (default: all named in some set, recorded).

## 4. Formulation
- Variables: x_s binary.
- Objective: min (or max) sum_s c_s x_s.
- exactly_once[e]: sum_{s contains e} x_s = 1.
- Elastic: + u_e - o_e (u_e in [0,1] uncovered, o_e >= 0 over-covered), both penalised.

## 5. Template
`templates/set_partitioning.py` (parsing in `templates/_cover_common.py`), `solve(data)`. Solution: `picked`, `total`, and with elastic `uncovered`, `covered_more_than_once`. No binding list (every row is an equality), no duals.

## 6. Pre-solve checks
- Error if a set lacks name, cost or covers, or names repeat.
- Element that no set contains: infeasible straight away with its name (unless elastic).
- Unknown elements in sets ignored with a warning.

## 7. Test instance
`tests/set-partitioning.json`: 8 elements, 10 candidate sets. Optimum 16 (r1, r2, r4, r6). SOURCE: hand-checked by brute force over all 2 to the power 10 subsets in plain Python. Illustrative numbers.

## 8. Scale
Measured on Mario's PC (Linux VM), not on the server, random columns of 1-5 elements plus a single-element column per element (so always feasible): 100 elements x 2,100 columns 0.3 s; 200 x 5,200 1.1 s. Real crew/route columns are often longer and harder. Estimate for the server: several thousand columns over a few hundred elements; keep a fallback single-element column (high cost) to avoid infeasibility.

## 9. Infeasibility
Causes: an element in no set; columns that always overlap (e.g. every set holding leg 3 also holds leg 4, but leg 4 has another mandatory set). Elastic: reports elements left uncovered or covered twice, penalised at 1000 x largest set cost (recorded). Better fix in practice: add high-cost single-element columns ("deadhead"/"outsource").

## 10. Report
- Picked sets and total; which elements each covers.
- If elastic was needed, which elements clash and the cheapest way to fix (missing column).
- No shadow prices (MILP); for "what is this leg costing us", re-solve without it.

## 11. Variants
- Max value bundles: `objective: max`.
- Limit number of sets (crews available): add sum x_s <= K (not in template).
- Column generation for huge column sets: out of scope here.
- Allow over-cover: `set-cover`.
