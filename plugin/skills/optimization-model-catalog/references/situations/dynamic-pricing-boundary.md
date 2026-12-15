# Boundary: dynamic pricing / revenue management with price elasticity

## 1. Id / engines / redirect
- Id: `dynamic-pricing-boundary`  Engines: none for price-demand curves; fixed-price parts: `product-mix`, `multi-period-production`  Hosted-tool redirect: none

## 2. In their words
- "What price maximises profit if sales drop when I raise it?"
- "Raise prices when the hotel fills up, discount when it's empty."
- "Markdown plan for end-of-season stock."
- "How many seats to protect for late full-fare buyers?"
Looks like but isn't:
- Prices are fixed, pick what to make: `product-mix`.
- Least-cost mix to a spec: `blending`.

## 3. Why this is not a linear/integer model
- Revenue = price × demand(price): price times a quantity that depends on price is nonlinear (quadratic for a linear demand curve).
- Elasticity estimates are uncertain and arrivals are random (booking curves), so the decision depends on probabilities over time.

## 4. What to use instead
- One product, known demand curve: calculus or a nonlinear solver (e.g. scipy.optimize) on profit(price).
- Piecewise-linear approximation: pick a list of candidate prices, precompute demand at each, choose one price per product/period with binaries (an approximation; state the price grid used).
- Seat/room protection: Littlewood's rule (two fares), EMSR heuristics (several fares).
- Markdowns over time with random demand: dynamic programming or simulation.
- Elasticity itself: estimate from sales history (regression); not an optimization step.

## 5. Part that IS in the catalog
- Fixed price scenarios: for each candidate price set, compute demand with the person's own curve, then run `product-mix` (each product's `max` = demand at that price, `profit` = price minus variable cost) and compare profits across the scenarios. This is the price-grid approximation done by hand.
- Capacity planning once prices are chosen: `multi-period-production`.
- Never invent the demand curve or the elasticity; collect it or say it is unknown.
