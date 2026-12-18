# Ship from plants or warehouses to customers, and maybe close one

## 1. Id / engines / redirect
- Id: `ship-and-close-warehouse`  Engines: `transportation` (sites fixed), `capacitated-facility-location` (close/keep decision with throughput limits), `facility-location` (close/keep, no real limits)
- Hosted-tool redirect: none (if trucks then drive multi-stop routes: Fleet Route Optimizer https://routing.kindoflost.com)

## 2. In their words
- "Which warehouse should ship to which customer to keep freight lowest?"
- "We have 3 DCs; can we close Tulsa and still serve everyone from the other two?"
- "Our lease is up at one site: is it worth renewing?"
- "Freight keeps going up; are we shipping from the wrong plant?"
- "If we shut a plant, do the others have room?"
Looks like but isn't:
- Goods pass through hubs/cross-docks first -> `min-cost-flow`.
- Where to open NEW sites from a candidate list -> `where-to-open-sites`.
- The truck's stop order matters -> Fleet Route Optimizer.
- Several products sharing lane capacity -> `traffic-over-links` (`multi-commodity-flow`).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| A lane is not used (no carrier, customs) | `forbidden` in transportation; leave the pair out of `cost` in the location engines | template field |
| Site throughput limit | `capacity` per facility (CFL) / supply per source (transportation) | template field |
| Keep a site no matter what (owned, union contract) | `must_open` | template field |
| Site already decided to close | `must_close` | template field |
| Each customer from one site only | `single_sourcing: true` (CFL) | template field |
| Not enough capacity, want to see shortfall | `elastic: true` | template field |
| Freight quoted per truckload, not per unit | divide by units per truck to get cost per unit; say it is an average | data prep |
| Closing cost (severance, lease break) | add to the "keep" vs "close" comparison by hand: re-solve with `must_close` and add the one-off cost, or spread it over the period and subtract from that site's `fixed_cost` | data prep |
| Handling cost per unit at the site | add it to every `cost[site][customer]` of that site | data prep |
| Minimum volume if a site stays open | sum_c d_c x_fc >= Min_f y_f | custom model (send the extended model to `solve` as algebraic text) |
| Rate breaks for volume (cheaper per unit above N) | nonlinear; piecewise-linear approximation | out of scope |
| Several products with different site capacities | x_fcp per product, capacity row sums all products | custom model |

## 4. Data to collect
- Sites: name, yearly fixed cost of keeping it open (must ask), throughput capacity per year (must ask).
- Customers (or zip/region groups): yearly demand in one unit (must ask).
- Freight + handling cost per unit for every site-customer pair (must ask; never estimate from distance without saying so and getting a yes).
- Which sites are untouchable and which lanes do not exist.
- Single or split sourcing (ask; it changes the answer).

## 5. Mapping to the engine input
- Sites -> `facilities` [{name, fixed_cost, capacity}]; customers -> `customers` [{name, demand}]; rates -> `cost[site][customer]`.
- Only "who ships where" (no closing) -> `transportation`: `sources` {site: capacity}, `destinations` {customer: demand}, same `cost`.
Example (capacitated-facility-location, split sourcing allowed):
```json
{"facilities":[{"name":"Dallas","fixed_cost":300,"capacity":90},{"name":"Memphis","fixed_cost":250,"capacity":70},{"name":"Tulsa","fixed_cost":180,"capacity":50}],
 "customers":[{"name":"Austin","demand":30},{"name":"Nashville","demand":25},{"name":"Wichita","demand":20},{"name":"Little Rock","demand":15}],
 "cost":{"Dallas":{"Austin":2,"Nashville":7,"Wichita":5,"Little Rock":4},
         "Memphis":{"Austin":8,"Nashville":2,"Wichita":7,"Little Rock":2},
         "Tulsa":{"Austin":6,"Nashville":6,"Wichita":2,"Little Rock":3}},
 "single_sourcing":false}
```
Runs: status optimal, objective 695 (only Dallas open, at full capacity 90). Same data with `"must_open":["Dallas","Memphis","Tulsa"]`: optimal, objective 910. Closing two sites saves 215 per year.
Transportation only (Dallas 90, Memphis 70 as `sources`, same 4 customers and costs): optimal, objective 240.

## 6. Check back with the person
- Are fixed costs truly avoidable if the site closes (owned building, staff moved)?
- Is capacity a hard ceiling or can it flex with overtime/temps?
- Can one customer be served from two sites?
- Is demand next year's forecast or last year's actuals?
- Any customer that must be within a delivery time from a site (then drop far pairs)?

## 7. Report in their terms
- "Keep Dallas, close Memphis and Tulsa: cost 695 vs 910 keeping all three."
- Per site: volume, capacity used %, which customers. Full sites (`binding`) are where expansion pays: re-solve with +10% capacity and quote the saving.
- For the "close one?" question, always show the paired runs (forced open vs free) so the person sees the price of each option.
- Transportation duals: `demand[X]` = cost of one more unit to customer X.

## 8. When to switch
- Scale (engine cards): transportation about 100x100 routes within 60 s; facility-location about 100 sites x 500 customers; CFL 50 x 200 split proven, 100 x 500 gives a near-optimal `time_limit` plan, single sourcing beyond about 50 x 200 rarely proven. Aggregate customers to 3-digit zips above that.
- Plant -> DC -> store layers or many products -> custom model or `min-cost-flow`.
- Choosing among new candidate sites -> `where-to-open-sites`.
