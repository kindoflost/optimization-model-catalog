# Weighted set cover (MILP)

## 1. Id / family / solver / redirect
- Id: `set-cover`  Family: covering (pure 0-1)  Solver: HiGHS MILP
- Hosted-tool redirect: none (24/7 staff coverage by shift: Shift Scheduler)

## 2. Recognition cues
- "Cheapest set of options so every X is covered at least once."
- "Which suppliers / tests / sensors / crews do we need so nothing is left out?"
- "Pick the fewest stations/servers so every area/client is served."
- "Each package/course/plan covers some requirements; cover them all for least cost."
- "Every item needs at least 2 of these" (multi-cover via `required_times`).
Looks like but isn't:
- Each element must be covered EXACTLY once (no double cover allowed): `set-partitioning`.
- Only p sites allowed, cover as much as possible: `maximal-covering`.
- Sites defined by distance and you pay per site with demand weights to serve (assign each customer): `facility-location` / `p-median`.
- Staff per shift against hourly demand: `shift-pattern-cover` or Shift Scheduler.

## 3. Data schema
```json
{"elements": ["1","2","3"],
 "sets": [{"name": "A", "cost": 4, "covers": ["1","2"]}],
 "required_times": {"1": 2}, "elastic": false, "options": {"time_limit": 30}}
```
- `elements` optional (default: every element named in some set, recorded). `required_times` optional per element (default 1, recorded).
- `cost` required per set (use 1 for "fewest sets").

## 4. Formulation
- Variables: x_s binary (pick set s).
- Objective: minimise sum_s c_s x_s.
- cover[e]: sum_{s contains e} x_s >= k_e.
- Elastic: u_e in [0, k_e] added to cover[e], penalised.

## 5. Template
`templates/set_cover.py` (parsing shared with set-partitioning in `templates/_cover_common.py`), `solve(data)`. Solution: `picked`, `cost`, `times_covered`, `over_covered`, `uncovered` (elastic). `binding` = elements covered exactly the required number of times. No duals (MILP).

## 6. Pre-solve checks
- Error if any set lacks a name, cost or covers list, or names repeat.
- Elements in sets but not in `elements` are ignored with a warning.
- Elements that fewer sets cover than required: status infeasible with the list (unless elastic).
- Negative costs warned.

## 7. Test instance
`tests/set-cover.json`: 10 elements, 8 sets. Optimum 15 (A, D, E, F). SOURCE: hand-checked by brute force over all 2 to the power 8 subsets in plain Python. Illustrative numbers.

## 8. Scale
Measured on Mario's PC (Linux VM inside the Claude desktop app), not on the 0.5 CPU server, random sets of 3-15 elements, costs 1-20: 100 elements x 500 sets 0.1 s; 200 x 1,000 10 s; 300 x 1,500 10 s; 500 x 3,000 hit 60 s with a gap. Random instances are the hard case; real ones with structure (sites near each other) usually solve faster. Estimate for the server: a few hundred elements and about 1,000 sets.

## 9. Infeasibility
Causes: an element no set covers (or fewer sets than `required_times`); an element name spelled differently in different sets. Elastic: uncovered amount per element, penalised at 1000 x largest set cost (recorded); report lists what stays uncovered.

## 10. Report
- The picked sets and total cost; elements covered more than needed (slack you pay for).
- Elements that force a particular set (covered by only one set) - those sets are unavoidable.
- No shadow prices (MILP); to value dropping a requirement, re-solve without it and report the saving.

## 11. Variants
- Fewest sets: all costs 1.
- Multi-cover: `required_times`.
- Budget instead of full cover: `maximal-covering`.
- Partial cover target ("cover 95%"): add sum_e u_e <= 5% of elements (not in template).
- Conflicts between sets: x_a + x_b <= 1 (not in template).
