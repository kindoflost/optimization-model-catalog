# Bakery or brewery runs: changeovers, batch sizes and shelf life

## 1. Id / engines / redirect
- Id: `bakery-brewery-runs`  Engines: `lot-sizing` (+ `single-machine-tardiness` for changeover order)  Hosted-tool redirect: none

## 2. In their words
- "Every time we switch beers we lose 4 hours cleaning. How often should we brew each one?"
- "Should we bake rye every day or do two big runs a week?"
- "Brew bigger batches and store them, or brew to order?"
- "Our IPA is only good for 3 weeks, so we can't brew too far ahead."
- "Plan the brewhouse for the next 6 weeks."
Looks like but isn't:
- The cleanup depends on what ran before (light to dark is quick, dark to light is a full clean): sequence-dependent changeovers, `single-machine-tardiness` (order of runs) or out of scope inside lot sizing.
- No setup cost or time at all, just overtime vs stock: `multi-period-production`.
- Recipe of each batch (malt bill, flour mix) at least cost: `blending` / situation `cheapest-recipe-from-stock`.
- Several fermenters/ovens each with their own timetable: `parallel-machines` (scheduling) or custom model below.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Changeover cost and lost time | `setup_cost`, `setup_time` per product | template field |
| Time per unit, line hours per period | `unit_time`, `capacity` (scalar or list per period) | template field |
| Storage cost of finished goods | `holding_cost` | template field |
| Stock already in the cooler | `initial_inventory` | template field |
| Some demand may be missed | `elastic: true` (unmet demand penalised, reported) | template field |
| Shelf life of L periods (FIFO) | I_{p,t} <= sum over k from t+1 to t+L of d_{p,k} for each product and period. Not in template; send the extended model to `solve` as algebraic text | custom model |
| Made only in whole batches (fermenter size B) | x_{p,t} = B_p n_{p,t}, n integer. Not in template | custom model |
| Minimum run size if made at all | x_{p,t} >= m_p y_{p,t} (y is the template's setup binary). Not in template | custom model |
| Sold the same day only (bread, shelf life 0) | Each day stands alone: solve days separately (lot-sizing with one period), or `product-mix` per day if changeovers do not matter | data prep |
| Fermentation takes weeks (made now, ready later) | Shift demand earlier by the lead time before entry (ready in week t+2 means demand moved to week t) | data prep |
| Overtime on the brewhouse | Add penalised capacity slack o_t <= O_t with cost; card lists it as a variant, not in template | custom model |
| Sequence-dependent cleaning | Out of scope for lot sizing; order within a period via `single-machine-tardiness` | out of scope |

## 4. Data to collect
- Products and demand per period (orders or forecast they trust) **must ask**.
- Line hours per period, hours per unit, changeover hours and cost per product **must ask**.
- Holding cost per unit per period (cooler space, capital, quality loss) **must ask**.
- Stock on hand; shelf life in periods; batch sizes; fermentation lead time **must ask** if they apply.
- Whether the cleaning depends on the previous product.

## 5. Mapping to the engine input
- `periods` = weeks (or days); `capacity` = brewhouse hours per period.
- Each beer/bread = product with setup_cost, setup_time, unit_time (hours per barrel/tray), holding_cost.
- `demand[product]` = one value per period, shifted by lead time if needed.
```json
{"periods": ["W1","W2","W3","W4","W5","W6"], "capacity": 40,
 "products": [
  {"name": "IPA",   "setup_cost": 300, "setup_time": 4, "unit_time": 0.2,  "holding_cost": 2, "initial_inventory": 20},
  {"name": "Lager", "setup_cost": 300, "setup_time": 4, "unit_time": 0.25, "holding_cost": 2},
  {"name": "Stout", "setup_cost": 250, "setup_time": 3, "unit_time": 0.3,  "holding_cost": 3}],
 "demand": {"IPA": [60,60,70,80,80,90], "Lager": [40,0,50,0,40,0], "Stout": [0,30,0,30,0,40]}}
```
Runs: status optimal, objective 3040 (IPA brewed W1/W3/W5, Lager W1/W2, Stout W2/W4; nothing in W6). Note: Lager brewed in W2 (90 bbl) is held until W5, 3 weeks; with a 2-week shelf life this plan is not allowed, which is exactly the custom shelf-life row above. Numbers are illustrative.

## 6. Check back with the person
- How long does each product keep, and do you sell oldest first?
- Is cleaning time the same whatever ran before?
- Can a batch be any size, or is it one full fermenter / oven load?
- Does a brew take one period from start to sale, or weeks in the tank?
- Can you add a shift if needed, and at what cost?

## 7. Report in their terms
- Calendar: per week, what to brew/bake and how much; hours used of hours available.
- Stock in the cooler at each week end; age of the oldest stock if shelf life matters.
- Cost split: changeovers vs storage; "fewer changeovers means bigger runs and more in the cooler."
- No shadow prices (MILP): value one more brewhouse hour by re-solving with capacity +10%.
- If status is `time_limit`: good plan, not proven best.

## 8. When to switch
- Lot-sizing card: 10 products x 12 periods 0.3 s, 30 x 12 1.1 s, 10 x 24 4.6 s (measured); about 20 products x 24 periods within 60 s on the small server (estimate).
- Daily plans over a year, or many products: shorten the horizon or aggregate.
- Order of runs within a day and due times: `single-machine-tardiness` / `parallel-machines`.
- Shelf life, whole batches, min runs: custom model above.
