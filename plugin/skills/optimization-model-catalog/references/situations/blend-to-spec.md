# Blend fuel, alloy, concrete or crude to a spec at least cost

## 1. Id / engines / redirect
- Id: `blend-to-spec`  Engines: `blending`  Hosted-tool redirect: none

## 2. In their words
- "Charge the furnace with scrap and virgin metal so the melt is 59-61.5% copper and under 2% lead, cheapest way."
- "Blend two diesels and a cutter so sulfur stays under the limit."
- "Cheapest concrete mix that keeps water-cement ratio under 0.45."
- "Which crudes to mix to hit the refinery's gravity and sulfur window?"
- "How much clean cathode do I need to sweeten this dirty scrap?"
Looks like but isn't:
- Animal feed or fertilizer with stock on hand: situation `cheapest-recipe-from-stock`.
- Properties that do not mix linearly (octane, viscosity, vapour pressure by volume) or intermediate tanks (pooling): out of scope: nonlinear, unless the person has linear blending indexes.
- Which products to make from the blend for profit: `product-mix`.
- Several blends sharing stock over time: custom model (see table).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Spec window min/max | `specs: {"Cu": {"min": 59, "max": 61.5}}` | template field |
| Limited stock of a scrap grade or crude | `available` | template field |
| Ingredient share limits (max 60% of scrap B) | `min_pct` / `max_pct` | template field |
| Ratio spec (water/cement <= 0.45; Ca:P) | Derived property per ingredient: water - 0.45 x cement content, spec max 0 | data prep |
| Melt loss / yield (zinc burns off, recovery 97%) | Enter contents as recovered amounts per kg charged and spec as % of charge; this is an approximation, say so | data prep |
| Mixing by volume but specs by weight (or the reverse) | Convert every content and the batch to one basis (density) before entry | data prep |
| Non-additive property with a linear blending index | Enter the index (the person's own index values, collect them) as the content and the spec on the index scale | data prep |
| True non-linear blending (octane without index, pooling) | Nonlinear solver | out of scope |
| Furnace takes whole bundles / truckloads | Integer count per ingredient. Not in template; send the extended model to `solve` as algebraic text | custom model |
| Several heats sharing one scrap pile | x_{i,h} per heat, sum_h x_{i,h} <= available_i. Not in template | custom model |
| Analysis uncertainty (scrap varies) | Tighten specs by a safety margin; true chance constraints out of scope: stochastic | data prep |

## 4. Data to collect
- Batch size (charge weight, tank volume, cubic metres) **must ask**.
- Each ingredient: cost per unit, quantity available, analysis for every specified property **must ask; never fill analysis from memory**.
- Specs: min/max for each property, on the same basis as the analysis **must ask** (their customer's or standard's numbers; collect them).
- Recovery/yield per ingredient if material is lost in processing.
- Any share limits (furnace practice, mix design rules).

## 5. Mapping to the engine input
- `batch_size` = charge; each grade = ingredient; element % = nutrients; spec window = specs.
- Elements not listed for an ingredient are taken as 0 (the template records this; make sure it is true).
```json
{"batch_size": 1000,
 "ingredients": [
  {"name": "Brass scrap A", "cost": 4.2, "available": 600, "nutrients": {"Cu": 62, "Pb": 1.8, "Fe": 0.2}},
  {"name": "Brass scrap B", "cost": 3.6, "available": 800, "nutrients": {"Cu": 58, "Pb": 2.5, "Fe": 0.5}},
  {"name": "Copper cathode", "cost": 9.0, "nutrients": {"Cu": 99.9}},
  {"name": "Zinc ingot", "cost": 3.0, "nutrients": {"Cu": 0}}],
 "specs": {"Cu": {"min": 59, "max": 61.5}, "Pb": {"max": 2.0}, "Fe": {"max": 0.35}}}
```
Runs: status optimal, objective 3968.19 (3.968 per kg): 600 kg scrap A (all of it), 368 kg scrap B, 4.6 kg cathode, 27.4 kg zinc; Cu at its minimum 59 and Pb at its max 2.0 bind. Numbers are illustrative.

## 6. Check back with the person
- Are the analyses and specs on the same basis (weight %, volume %, as charged or as cast)?
- How much of each element is lost in the melt / process?
- Do any properties not add up linearly? Do you have blending indexes for them?
- Must whole bundles or truckloads be used?
- Is the spec the customer's limit, or your internal target with a margin?

## 7. Report in their terms
- Charge sheet: kg and % of each grade; cost per kg and per heat.
- Achieved analysis next to each spec; which limits bind.
- Duals are per unit of (spec % x batch kg). Max Pb dual -1.153: allowing 0.1 point more lead (+100) saves about 115 per heat. Min Cu dual 0.060: lowering the copper minimum by 0.1 point saves about 6 per heat. Valid for small changes only; re-solve to confirm.
- Grades at 0: not worth using at today's price.

## 8. When to switch
- Blending card: 150 ingredients x 30 two-sided specs in 0.01 s (measured); thousands fine.
- Non-linear properties or pooling: out of scope: nonlinear.
- Whole bundles, several heats sharing scrap: custom model above.
