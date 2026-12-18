# Product mix (profit-maximising LP)

## 1. Id / family / solver / redirect
- Id: `product-mix`  Family: resource allocation (LP)  Solver: HiGHS LP (HiGHS MILP if `integer_units: true`)
- Hosted-tool redirect: none

## 2. Recognition cues
- "How many of each product should we make to earn the most?"
- "We have limited machine hours / labor / material; what is the best mix?"
- "Which products are worth making and which should we drop?"
- "What is one more hour on machine A worth?"
- "We make several items from the same scarce inputs."
- "Which orders/jobs to accept given limited capacity?" (only if quantities can be fractional or large)
Looks like but isn't:
- Fixed setup cost or "make it or don't" decisions: `lot-sizing` (setups) or out of scope for fixed-charge single period.
- Ingredients mixed to meet a recipe/spec at least cost: `blending`.
- Production over several months with stock carried: `multi-period-production`.
- Prices change with volume (discounts, demand curves): out of scope: nonlinear.

## 3. Data schema
```json
{"products": [{"name": "Doors", "profit": 3, "min": 0, "max": null}],
 "resources": [{"name": "Plant 1", "available": 4}],
 "usage": {"Plant 1": {"Doors": 1, "Windows": 0}},
 "integer_units": false, "elastic": false, "penalty": null,
 "options": {"time_limit": 30, "mip_rel_gap": 1e-4}}
```
- `profit` = contribution per unit (price minus variable cost), money per unit. May be a string number.
- `available` and `usage` share one unit per resource (hours, kg, ...). `usage[resource][product]` = resource used per unit made. Blank = 0 (recorded as an assumption).
- `min`/`max` per product: contract minimum, market limit. Both optional.

## 4. Formulation
- Sets: products p, resources r. Parameters: profit c_p, usage a_rp, availability b_r, bounds lo_p, hi_p.
- Variables: x_p >= 0 (units made), lo_p <= x_p <= hi_p; integer if `integer_units`.
- Objective: maximise sum_p c_p x_p.
- Constraints: capacity[r]: sum_p a_rp x_p <= b_r for each resource.
- Elastic: capacity[r]: sum_p a_rp x_p - over_r <= b_r, objective minus penalty * sum over_r.

## 5. Template
`templates/product_mix.py`, `solve(data)`. Pure HiGHS; LP unless `integer_units`. Duals returned only for LP.

## 6. Pre-solve checks
- Error (with names) if a profit, availability, or non-blank usage is missing or non-numeric.
- Warns: negative availability, negative usage, negative profit, max below min (returns infeasible).
- Records: blank usage cells taken as 0; elastic penalty value.

## 7. Test instance
`tests/product-mix.json`: Wyndor Glass Co. (Hillier & Lieberman, Introduction to Operations Research; edition and page not checked). Max 3D+5W, D<=4, 2W<=12, 3D+2W<=18. Optimum 36 at D=2, W=6. Verified independently with scipy.optimize.linprog (36.0) and by hand (corner of the last two constraints).

## 8. Scale
Measured here (unconstrained laptop-class CPU, not the 0.5 CPU server): 2,000 products x 500 resources at 20% density solved in about 6 s. Estimate: a few hundred products x 100 resources is well under 5 s on the small server. With `integer_units` on, expect much less (estimate: a few hundred integer variables, depending on tightness).

## 9. Infeasibility
Causes: a minimum order (`min`) that the resources cannot cover; a resource with negative or zero availability that a forced product needs; max below min.
Elastic: each capacity row gets a penalised overrun `over[r]`. The report lists how far each resource is exceeded. Default penalty = 1000 x largest profit (recorded as an assumption); the objective then includes the penalty, so quote profit from the plan, not the objective.

## 10. Report
- Plan: units of each product made; products at 0 are "not worth making at today's profits".
- Binding resources are the bottlenecks. Shadow price (dual) of `capacity[r]` = profit gained per extra unit of r: "one more hour at Plant 2 is worth 1.5 dollars (in the units of your profit), up to the point where the mix changes." Resources with price 0 have slack: say so.
- Do not quote a shadow price as valid for large changes; recommend re-solving.

## 11. Variants
- Integer units: set `integer_units: true` (MILP, no duals).
- Minimum/maximum sales: `min`/`max` per product.
- Several plants/periods: stack as separate resources/products, or use `multi-period-production`.
- Setup charges: `lot-sizing`.
