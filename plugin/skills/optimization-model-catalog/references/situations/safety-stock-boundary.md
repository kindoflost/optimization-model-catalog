# Boundary: safety stock / inventory when demand is uncertain

## 1. Id / engines / redirect
- Id: `safety-stock-boundary`  Engines: none for the uncertain part; deterministic part: `multi-period-production`, `lot-sizing`  Hosted-tool redirect: none

## 2. In their words
- "How much safety stock do I keep so I don't run out?"
- "Reorder point and order quantity for 300 SKUs."
- "Demand jumps around; I want a 95% fill rate."
- "How many to order for the season when I can't reorder?" (newsvendor)
Looks like but isn't:
- Known demand per month, plan production and stock: `multi-period-production` / `lot-sizing` (in catalog).
- Ship from plants to stores at least cost: `transportation`.

## 3. Why this is not a linear/integer model
- The target is a probability (service level, chance of stock-out), which depends on the demand distribution and lead time, not on a fixed number.
- EOQ cost (ordering + holding) is nonlinear in the order size.
- A fixed-number LP plans for one demand path; it cannot say how likely a stock-out is.

## 4. What to use instead
- Safety stock = z x sigma of demand over lead time (z from the person's service-level target; sigma combines demand and lead-time variability). Reorder point = mean lead-time demand + safety stock.
- (s, S) or (R, S) review policies; base-stock level for one-for-one replenishment.
- EOQ for order size (square-root formula), or EOQ with quantity discounts.
- Newsvendor critical ratio (underage / (underage + overage)) for one-shot buys.
- Simulation of the policy against demand history when lead times or demand are irregular.
- Scenario-based stochastic programming (several demand scenarios with probabilities) when decisions interact; an approximation, say so.

## 5. Part that IS in the catalog
- Once the person has chosen a safety-stock level SS (from step 4), plan known (forecast) demand with `multi-period-production` and keep stock >= SS every period by data prep: shift inventory down by SS (`initial_inventory` minus SS; if that is below 0, use 0 and add the difference to the first period's `demand`; `final_inventory` minus SS, floor 0). Holding cost of SS itself is then constant and left out; state that.
- Batch sizes with setups on known demand: `lot-sizing` (same data prep).
- Fixed-scenario check: run the LP once per demand scenario (low / expected / high) and compare plans; this is a what-if, not a stochastic optimum.
