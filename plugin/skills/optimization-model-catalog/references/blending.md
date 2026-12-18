# Blending / least-cost diet / feed formulation (LP)

Also the base card for the future least-cost feed formulation tool.

## 1. Id / family / solver / redirect
- Id: `blending`  Family: blending / diet (LP)  Solver: HiGHS LP
- Hosted-tool redirect: none

## 2. Recognition cues
- "What is the cheapest mix of ingredients that still meets the specs?"
- "Least-cost feed ration / diet / fertilizer / fuel blend / concrete mix."
- "Our product must have at least 18% protein and no more than 1.1% calcium."
- "No ingredient can be more than 30% of the batch."
- "Which ingredients are worth buying at today's prices?"
- "We mix 1,000 kg batches of ..."
Looks like but isn't:
- Choosing which products to sell for profit: `product-mix`.
- Mixing where specs depend on ratios of two nutrients (e.g. Ca:P between 1.5 and 2.0): still LP, but write it as a linear row (Ca - 1.5 P >= 0); mention it, not a separate model.
- Mixing where the output quality is nonlinear (octane blending with non-additive properties, pooling with intermediate tanks): out of scope: nonlinear (pooling).
- Whole-bag purchases or minimum order lots: MILP, not in this card.

## 3. Data schema
```json
{"batch_size": 1000,
 "ingredients": [{"name": "Corn", "cost": 0.30, "min_pct": 0, "max_pct": 70, "available": null,
                  "nutrients": {"protein": 8.5, "energy": 3350}}],
 "specs": {"protein": {"min": 18}, "calcium": {"min": 0.9, "max": 1.1}},
 "elastic": false, "penalty": null, "options": {}}
```
- `cost`: money per unit of weight (per kg if batch is kg). `batch_size`: weight of the batch.
- `min_pct`/`max_pct`: percent of batch (defaults 0 and 100). `available`: optional cap in weight units.
- `nutrients`: content per unit weight, in the same unit as `specs` (percent, kcal/kg, ...). Blank = 0 (recorded).
- Spec = required average content of the finished blend. Nutrient contents must be as-fed or dry-matter consistently.

## 4. Formulation
- Variables: x_i >= 0 weight of ingredient i in the batch, with bounds lo_i = min_pct*B/100 and hi_i = min(max_pct*B/100, available_i).
- Objective: minimise sum_i cost_i x_i.
- batch size: sum_i x_i = B.
- min k: sum_i n_ik x_i >= minspec_k * B;  max k: sum_i n_ik x_i <= maxspec_k * B.
- Elastic: add shortfall s_k (or excess e_k) in spec units, row becomes sum + B*s_k >= min_k*B, penalised by penalty * B * s_k.

## 5. Template
`templates/blending.py`, `solve(data)`. Returns `use` (weights), `percent_of_batch`, `blend_analysis` (achieved level per spec), `cost_per_unit`.

## 6. Pre-solve checks
- Error if batch size, any cost, or any listed nutrient content is missing/non-numeric; error if names repeat.
- Infeasible at once if an ingredient's min exceeds its max, a spec min exceeds its max, or `available` is below the ingredient's own minimum.
- Warns: ingredient minimums sum above 100% or maximums below 100%; a minimum spec no ingredient can reach; nutrients named in specs but not by any ingredient; negative costs/contents.
- Records: blank content = 0; units note.

## 7. Test instance
`tests/blending.json`: 1000 kg batch, 4 ingredients (corn, soybean meal, limestone, fixed 1% premix), specs protein >= 18, energy >= 2900, calcium 0.9..1.1. Optimum cost 379.5138495 (0.3795 per kg). SOURCE: hand-checked, same LP rebuilt in scipy.optimize.linprog with explicit matrices. Numbers are illustrative, not from a textbook.

## 8. Scale
Measured here (not the small server): 150 ingredients x 30 two-sided specs solved in 0.01 s. Estimate: thousands of ingredients and hundreds of specs are fine; it is a small dense LP.

## 9. Infeasibility
Usual causes: the high-protein ingredients are capped too low; minimums and maximums on specs conflict; ingredient max percentages cannot reach 100%; an ingredient is out of stock.
Elastic: each spec row gets a penalised shortfall (min rows) or excess (max rows). The report shows which specs are missed and by how many spec units. Penalty default 1000 x highest ingredient cost (assumption recorded). The objective then includes the penalty.

## 10. Report
- Recipe: kg and % per ingredient; achieved analysis next to each spec; cost per kg and per batch.
- Binding specs/limits tell what is driving cost. Dual of `min protein` is cost per unit of nutrient-kg; say it per point: "raising the protein minimum by 1 point adds about dual x batch size (here about 7.08 dollars per 1000 kg batch)". Dual of `batch size` is the marginal cost of one more kg of batch (here about 0.24 dollars/kg).
- Ingredients at 0 are not worth buying at today's prices; a price below the break-even would bring them in (needs a re-solve to find).

## 11. Variants
- Ratio specs (Ca:P): rewrite as linear row.
- Fixed premix or must-use ingredient: `min_pct = max_pct`.
- Several formulas sharing limited ingredient stock: stack batches (not in this card).
- Cost range / price sensitivity: re-solve over a price grid.
- Pooling / non-additive properties: out of scope: nonlinear.
