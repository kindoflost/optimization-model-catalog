# Cheapest feed / pet-food / fertilizer recipe using what is already in the barn

## 1. Id / engines / redirect
- Id: `cheapest-recipe-from-stock`  Engines: `blending`  Hosted-tool redirect: none

## 2. In their words
- "I've got 200 kg of corn and some soy left. What's the cheapest layer ration I can mix, buying only what I'm short of?"
- "Make a 500 kg batch of dog food that hits 16% protein, using up the wheat midds first."
- "Least-cost fertilizer blend from the bags in the shed plus whatever I have to buy."
- "Corn can't be more than 65% of the ration, no matter where it comes from."
- "Is it worth buying more soy, or can I get there with what I have?"
Looks like but isn't:
- Metal, fuel, concrete or crude to a spec: situation `blend-to-spec` (same engine, different extras).
- Several different rations drawing on the same limited stock: `blending` stacked per batch, not in the template (see table).
- Deciding which products to sell from the mix: `product-mix`.
- How much to stock up given uncertain prices: out of scope: stochastic.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Limited quantity on hand | `available` per ingredient (weight units) | template field |
| On-hand stock plus option to buy more at market price | Split the ingredient into two rows, "X (on hand)" with `available` and "X (buy)" with no cap, same nutrients | data prep |
| What does on-hand stock "cost"? | Use what it could be sold or replaced for, not what was paid (sunk). Cost 0 makes the model use it all even when that is wrong. Ask the person | data prep |
| Cap on an ingredient across its split rows (corn <= 65% total) | Add a derived "nutrient" e.g. `corn_share` = 100 on every corn row, 0 elsewhere, with spec max 65 | data prep |
| Ratio specs (Ca:P between 1.5 and 2) | Derived nutrient `Ca_minus_1.5P` = Ca - 1.5*P per ingredient, spec min 0 (and a second for the upper ratio) | data prep |
| Must-use leftover or fixed premix | `min_pct` (and `max_pct` equal for a fixed amount) | template field |
| Moisture: lab values on dry matter, specs as-fed | Convert every content to the same basis before entry | data prep |
| Several batches/rations sharing one stock pile | Variables x_{i,b} per batch b; one row per ingredient sum_b x_{i,b} <= available_i; each batch keeps its own specs. Not in the template; send the extended model to `solve` as algebraic text | custom model |
| Must buy whole bags or a minimum order | Integer n_i bags: x_i(buy) <= bag_size * n_i, cost per bag. Send the extended model to `solve` as algebraic text | custom model |
| Ingredient quality varies load to load | Out of scope: stochastic; re-solve with low-end values for safety margin | out of scope |

## 4. Data to collect
- Batch size and unit (kg, lb, t) **must ask**.
- Every ingredient: price per unit (market price to buy; replacement or sale value for stock on hand) **must ask**; quantity on hand **must ask**.
- Nutrient analysis per ingredient (tag, lab sheet, feed table they trust), all on the same basis **must ask; never fill from memory**.
- Specs: min/max per nutrient, max inclusion per ingredient (their nutritionist's or label numbers) **must ask**.
- Whether bags or minimum orders apply.

## 5. Mapping to the engine input
- `batch_size` = batch weight. Each stock pile = an ingredient with `available`. Each purchasable source = an uncapped row.
- `nutrients` = analysis; `specs` = their targets; derived rows for whole-ingredient caps and ratios.
```json
{"batch_size": 500,
 "ingredients": [
  {"name": "Corn (on hand)", "cost": 0.22, "available": 200, "nutrients": {"protein": 8.5, "energy": 3350, "calcium": 0.03, "corn_share": 100}},
  {"name": "Corn (buy)", "cost": 0.30, "nutrients": {"protein": 8.5, "energy": 3350, "calcium": 0.03, "corn_share": 100}},
  {"name": "Soybean meal (on hand)", "cost": 0.45, "available": 60, "nutrients": {"protein": 44, "energy": 2230, "calcium": 0.3}},
  {"name": "Soybean meal (buy)", "cost": 0.55, "nutrients": {"protein": 44, "energy": 2230, "calcium": 0.3}},
  {"name": "Wheat midds (on hand)", "cost": 0.15, "available": 80, "max_pct": 20, "nutrients": {"protein": 16, "energy": 2000, "calcium": 0.12}},
  {"name": "Limestone", "cost": 0.05, "max_pct": 10, "nutrients": {"calcium": 38}}],
 "specs": {"protein": {"min": 16}, "energy": {"min": 2750}, "calcium": {"min": 3.5, "max": 4.2}, "corn_share": {"max": 65}}}
```
Runs: status optimal, objective 142.397 (0.2848 per kg). Uses all 200 kg corn and 60 kg soy on hand, buys 125 kg corn and 52.8 kg soy, only 17.3 of 80 kg midds; energy, calcium min and the 65% corn cap bind. Numbers are illustrative.

## 6. Check back with the person
- What is the stock on hand worth to you: what you could sell it for, or nothing (it will spoil)?
- Are the analyses as-fed or dry matter? From a lab or a book table?
- Is the corn cap on all corn, or only bought corn?
- One batch, or several batches/rations from the same pile this month?
- Do you have to buy whole bags or a minimum load?

## 7. Report in their terms
- Recipe: kg and % per ingredient, split into "from your stock" and "to buy"; shopping list.
- Cost per kg and per batch; achieved analysis next to each spec.
- What binds: "energy is the limit; the midds are cheap but too low in energy to use more."
- Duals: energy min dual 0.00167 per kcal-kg, i.e. about 0.84 per batch per 1 kcal/kg; corn-cap dual: relaxing the 65% cap by one point saves about 0.021 x 500 = 10.5 per batch.
- Leftover stock not used, so they can plan the next batch.

## 8. When to switch
- Blending card scale: 150 ingredients x 30 specs in 0.01 s (measured); thousands of ingredients fine.
- Several rations sharing stock, whole bags: custom model above.
- Non-additive quality (pooling, octane-like behaviour): out of scope: nonlinear.
- Uncertain ingredient quality: out of scope: stochastic.
