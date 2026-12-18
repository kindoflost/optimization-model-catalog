# Which projects to fund within yearly budgets

## 1. Id / engines / redirect
- Id: `fund-projects-yearly-budgets`  Engines: `knapsack` (multi-budget form with `budgets`, `requires`, `mutually_exclusive`, `fixed`)
- Hosted-tool redirect: none (scheduling the chosen projects with task dependencies and people: Project Scheduler https://gantt.kindoflost.com)

## 2. In their words
- "We have 500k dollars this year and 400k dollars next year; which capital projects do we approve?"
- "Phase 2 only makes sense if we do phase 1."
- "We'll buy one forklift, A or B, not both."
- "The roof is non-negotiable; what else fits?"
- "Rank these initiatives by NPV and tell me what makes the cut."
Looks like but isn't:
- Money can go partly into a project (any amount) -> `product-mix` (LP).
- Several teams/budgets and each project goes to one of them -> `multiple-knapsack` / `generalized-assignment`.
- When each project starts, with crews and dependencies over time -> Project Scheduler (hosted).
- Value depends on combinations (synergy, diminishing returns) -> out of scope unless listed as pair items (section 3).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Spend spread over years | `budgets` [{name, limit}] + per-item `use` {year: amount} | template field |
| Other limits (engineer-months, headcount) | extra entry in `budgets`, item `use` in that unit | template field |
| Must-do / must-not projects | `fixed` {name: 1 or 0} | template field |
| B only if A | `requires` [["B","A"]] | template field |
| At most one of a group | `mutually_exclusive` [["A","B"]] | template field |
| Want to see how far over budget a must-do list goes | `elastic: true` (reports `over_budget`) | template field |
| Exactly one of a group (must pick one) | sum x = 1 over the group | custom model (send the extended model to `solve` as algebraic text) |
| Unspent money carries over to next year | carry variable c_t >= 0: spend_t + c_t = limit_t + c_{t-1} | custom model |
| Synergy: A and B together worth extra | pair item x_AB <= x_A, x_AB <= x_B with value = the extra | custom model |
| Minimum share per department / at least k projects | sum over group x >= k | custom model |
| Start year is a choice (do it in 2027 or 2028) | one item per start-year version + `mutually_exclusive` on the versions | data prep |
| Values are risky / uncertain | use expected NPV, or re-solve under low/high values | data prep; stochastic model out of scope |
| NPV in different years' dollars | discount everything to one base year first | data prep |

## 4. Data to collect
- Project list with value in one currency (NPV, savings, score) (must ask; never invent).
- Spend per project per year (or per budget type) (must ask).
- Budget per year / per resource (must ask).
- Rules: must-do, dependencies, either/or groups.
- Whether carry-over is allowed.

## 5. Mapping to the engine input
- Year -> entry in `budgets`; project -> item {name, value, use {year: spend}}; rules -> `fixed`, `requires`, `mutually_exclusive`.
Example (thousand dollars):
```json
{"budgets":[{"name":"2027","limit":500},{"name":"2028","limit":400}],
 "items":[{"name":"New roof","value":300,"use":{"2027":250,"2028":0}},
  {"name":"ERP phase 1","value":220,"use":{"2027":150,"2028":100}},
  {"name":"ERP phase 2","value":260,"use":{"2027":0,"2028":200}},
  {"name":"Forklift A","value":90,"use":{"2027":80,"2028":0}},
  {"name":"Forklift B","value":110,"use":{"2027":120,"2028":0}},
  {"name":"Solar","value":150,"use":{"2027":100,"2028":150}}],
 "fixed":{"New roof":1},"requires":[["ERP phase 2","ERP phase 1"]],"mutually_exclusive":[["Forklift A","Forklift B"]]}
```
Runs: status optimal, objective 870 (roof, ERP 1 and 2, Forklift A; 2027 used 480 of 500, 2028 used 300 of 400).

## 6. Check back with the person
- Are values comparable (same base year, same measure)?
- Can unspent money roll over?
- Are the dependencies and either/or groups complete?
- Is any project "nice to have" that should be forced in for politics (`fixed`)?

## 7. Report in their terms
- Approved list, total value, spend vs budget each year.
- Binding budgets (`binding`) limit the choice; value more budget by re-solving at +10% ("another 50k dollars in 2027 adds X dollars NPV").
- Near-misses: projects cut by a rule rather than money (here Forklift B lost to A on the either/or rule, Solar on money).
- No shadow prices (MILP): what-ifs come from re-solves.

## 8. When to switch
- Scale (knapsack card): a few hundred items with up to about 5 budgets within 60 s on the small server; real project lists (tens) are instant.
- Timing and crews matter -> Project Scheduler. Fractional funding -> `product-mix`. Risk/portfolio variance -> out of scope (nonlinear/stochastic).
