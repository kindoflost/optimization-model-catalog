# 0-1 knapsack / capital budgeting (MILP)

## 1. Id / family / solver / redirect
- Id: `knapsack`  Family: selection under budgets (binary choice)  Solver: HiGHS MILP
- Hosted-tool redirect: none

## 2. Recognition cues
- "Which projects should we fund with this year's budget?"
- "We have X dollars per year for 3 years; each project needs money in several years."
- "Pick the best set of items that fits in the bag / truck / weight limit."
- "Project C only makes sense if we also do A; we can do at most one of D, E, G."
- "Maximize total NPV / return / score under a budget."
- "Which features go into this release with limited developer days?"
Looks like but isn't:
- Several bags/trucks, each item into one of them: `multiple-knapsack`.
- Fewest boxes to hold everything: `bin-packing`.
- Amounts can be fractional (invest any part): `product-mix` (LP).
- Value depends on combinations (synergies, diminishing returns): out of scope (nonlinear) unless synergies are listed as extra pair items.
- Projects with start dates and resource timing: scheduling (not this card).

## 3. Data schema
```json
{"capacity": 100,
 "items": [{"name": "A", "value": 24, "weight": 12}],
 "elastic": false, "options": {"time_limit": 30}}
```
Several budgets (e.g. per year) instead of `capacity`:
```json
{"budgets": [{"name": "Year 1", "limit": 45}, {"name": "Year 2", "limit": 35}],
 "items": [{"name": "A", "value": 24, "use": {"Year 1": 12, "Year 2": 4}}],
 "fixed": {"A": 1}, "requires": [["C", "A"]], "mutually_exclusive": [["D", "E", "G"]]}
```
- `value`: what the item is worth (NPV, profit, score), one currency. `weight`/`use`: amount of each limit the item consumes, same unit as the limit.
- With `budgets`, a missing `use` for a budget is taken as 0 and recorded. `fixed`: 1 = must take, 0 = must not. `requires` [a, b]: a only if b. `mutually_exclusive`: at most one of the group.

## 4. Formulation
- Variables: x_i binary (1 = pick item i).
- Objective: maximise sum_i v_i x_i.
- budget[r]: sum_i u_ir x_i <= limit_r for every budget r.
- fixed[i]: x_i = 0 or 1. requires[a needs b]: x_a <= x_b. at_most_one[g]: sum_{i in g} x_i <= 1.
- Elastic: budget[r] gets over_r >= 0, penalised in the objective.

## 5. Template
`templates/knapsack.py`, `solve(data)`. Solution keys: `selected`, `not_selected`, `budget_used`, `budget_left`, `total_value`, `over_budget` (elastic). Objective = total value of the selection (penalty not included). `binding` lists budget rows that are fully used. No duals (MILP). Time limit default 30 s, cap 60; at the limit it returns the best selection and the best possible value still open.

## 6. Pre-solve checks
- Error on missing/non-numeric value, weight, limit; duplicate names; rules naming unknown items; `requires` not a pair.
- Warns: negative numbers; an item that alone exceeds a limit (can never be picked); a limit that everything fits in (does not matter).
- Records: zero use where not given; all-or-nothing, at most once, values add up.

## 7. Test instance
`tests/knapsack.json`: 10 projects, two yearly budgets (45, 35), C requires A, at most one of D/E/G. Optimum 95 (A, C, G, I, J). SOURCE: hand-checked by brute force over all 2 to the power 10 selections in plain Python. Illustrative numbers.

## 8. Scale
Measured on Mario's PC (Linux VM), not on the 0.5 CPU server: 200 items x 1 budget 0.1 s; 2,000 items x 3 budgets 5.4 s; 500 items x 5 budgets 23 s (random data; more budgets make it harder). Estimate for the small server: a few hundred items with up to about 5 budgets within 60 s; real project lists (tens of items) are instant.

## 9. Infeasibility
Only possible through rules: fixed "must take" items that together exceed a budget, or `requires`/`fixed`/`mutually_exclusive` that contradict each other (must take D and E, but at most one of them). Elastic: budgets may be exceeded at a penalty (default 1000 x largest value, recorded); report `over_budget`. Contradictory rules stay infeasible: name them.

## 10. Report
- The chosen list and total value; budget used and left per budget/year.
- Binding budgets = the ones that limit the choice. No shadow prices (MILP): to value more budget, re-solve with the limit +10% and report the value change ("another 10k dollars in Year 2 adds 8k dollars NPV").
- Mention near-misses: items left out because of a rule, not money.
- If `time_limit`, give the best value found and the bound.

## 11. Variants
- Several copies of an item (bounded knapsack): make x integer with an upper bound.
- Minimum spend or count of items: add sum x >= k.
- Pairwise synergy: add a pair item with x_ab <= x_a, x_ab <= x_b.
- Fractional projects: LP relaxation (`product-mix`).
- Projects over time with start dates: scheduling, not this card.
