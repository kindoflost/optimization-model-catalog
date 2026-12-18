# Load trucks, containers or pallets (weight, volume, floor space)

## 1. Id / engines / redirect
- Id: `load-trucks-pallets`  Engines: `bin-packing` (fewest trucks, one size measure), `multiple-knapsack` (fixed trucks, ship the most value), `rectangle-packing` (floor footprint of one truck/container)
- Hosted-tool redirect: none (the trucks then drive stops in order: Fleet Route Optimizer https://routing.kindoflost.com)

## 2. In their words
- "How many trucks do I need for tomorrow's pallets? Max 20 tonnes each."
- "Three trucks leave today; which orders go on which so the most valuable ones ship?"
- "Will these pallets and crates fit on the trailer floor?"
- "Fewest containers for this shipment."
- "Order 17 can only go on the refrigerated truck."
Looks like but isn't:
- Stops, routes, delivery windows -> Fleet Route Optimizer.
- Cutting bars or rolls -> `cut-with-least-waste`.
- 3-D stacking with load-bearing rules, axle weights -> out of scope (3-D loading software).
- Which supplier/warehouse ships -> `ship-and-close-warehouse`.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Many identical pallets | `quantity` per item (bin-packing, rectangle-packing) | template field |
| Fixed trucks, not all orders fit | `knapsacks` + item `value`; leftovers in `unassigned` (multiple-knapsack) | template field |
| Order only on certain trucks (reefer, liftgate) | `allowed` {item: [trucks]} (multiple-knapsack) | template field |
| Everything must ship on given trucks | `assign_all: true` (+ `elastic`) | template field |
| Pallet may turn 90 degrees | `allow_rotation` (rectangle-packing) | template field |
| Weight AND volume (or pallet spots) limits | second capacity row per truck: sum_i v_i x_ib <= V_b | custom model (send the extended model to `solve` as algebraic text) |
| Quick weight+volume check | run bin-packing on weight and on volume; the larger count is a lower bound, not a plan | data prep |
| Trucks of different sizes/costs, cheapest fleet | y per truck type with cost (variable-size bin packing) | custom model |
| Two items can't share a truck (food and chemicals) | x_ib + x_jb <= 1 | custom model |
| Floor footprint across several trucks | extend rectangle-packing with a truck index | custom model |
| Gaps between pallets, forklift clearance | enlarge each item by the gap | data prep |
| Sizes in inches with fractions | round up to whole units (rectangle-packing needs whole numbers) | data prep |
| Stacking, axle limits, center of gravity | 3-D load planning | out of scope |

## 4. Data to collect
- Items: name, weight (and volume or footprint W x L), count (must ask).
- Truck/container limits: max payload, volume, inside floor W x L (must ask; legal limits are the person's rule, collect them).
- Fixed trucks or "as many as needed"; value per order if not all can ship.
- Which items may turn, which trucks each item may use, items that can't ride together.

## 5. Mapping to the engine input
- Fewest trucks: `bin_capacity` = payload; item -> {name, size: weight, quantity}.
- Floor: `mode: container`, `width`/`height` = floor in whole units, items with `width`, `height`, `quantity`, `value`.
Example A (bin-packing, kg):
```json
{"bin_capacity":20000,"items":[{"name":"Pallet 1800 kg","size":1800,"quantity":9},
 {"name":"Pallet 1200 kg","size":1200,"quantity":12},{"name":"Pallet 650 kg","size":650,"quantity":10}]}
```
Runs: status optimal, objective 2 trucks (19,800 kg and 17,300 kg).
Example B (rectangle-packing, inches, 96 x 300 floor):
```json
{"mode":"container","width":96,"height":300,"allow_rotation":true,
 "items":[{"name":"Pallet 48x40","width":48,"height":40,"quantity":14,"value":1},
          {"name":"Crate 96x60","width":96,"height":60,"quantity":2,"value":3}],
 "options":{"time_limit":20,"workers":2}}
```
Runs: status optimal, objective 15 (12 pallets + 1 crate, floor 100% used; 2 pallets and 1 crate left behind).

## 6. Check back with the person
- Is weight the only limit, or do volume/pallet spots also cap the truck?
- May pallets turn? Any gap or clearance needed?
- Must everything ship today, or can low-value orders wait?
- Are any items incompatible or restricted to certain trucks?

## 7. Report in their terms
- Trucks needed and what goes on each (weight and % full); proven when it equals `lower_bound`.
- Fixed trucks: value shipped, orders left behind, full trucks (`binding`).
- Floor plan: placements as a simple sketch (x, y measured from the bottom-left corner, as the template reports them), items left off.
- What-if: one more truck, or a bigger trailer, by re-solving.

## 8. When to switch
- Scale (engine cards): bin-packing 1,000 items 0.3 s (round sizes to keep the fast path); multiple-knapsack proven to about 30 items, bigger gives a plan within 0.1-0.8% of the bound; rectangle-packing proving beyond about 10-15 items (strip) is not realistic, container 20 items often proven.
- Stops and routes -> Fleet Route Optimizer. 3-D stacking -> out of scope.
