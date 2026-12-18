# Cut bars, lumber or paper rolls with the least waste

## 1. Id / engines / redirect
- Id: `cut-with-least-waste`  Engines: `cutting-stock` (+ `bin-packing` when only a count matters, `rectangle-packing` for 2-D sheets)
- Hosted-tool redirect: none

## 2. In their words
- "We buy 6 m aluminum bars; here is the cut list; how do we cut with least scrap?"
- "How many 16-ft 2x4s do I need for this framing list?"
- "Slit jumbo paper rolls into customer widths."
- "The saw blade eats 3 mm per cut; account for it."
- "Use the offcuts on the rack before cutting new bars."
Looks like but isn't:
- Plywood/glass sheets, two dimensions -> `rectangle-packing` (one sheet) or out of scope for guillotine nesting.
- Few, all-different pieces, only "how many bars" -> `bin-packing`.
- Pack boxes into trucks -> `load-trucks-pallets`.
- Irregular shapes (nesting) -> out of scope.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Saw kerf | `kerf`; the template charges it once per piece. For the exact rule (n pieces need n-1 cuts) send `stock_length` = bar length + kerf | template field + data prep |
| End trim (squaring the bar ends, unusable ends) | subtract total trim from `stock_length` | data prep |
| Several stock lengths, different prices | one pricing problem per stock length, cost in the master: min sum_s price_s * sum_p x_sp | custom model (send the extended model to `solve` as algebraic text) |
| Quick check for several lengths | run once per length and compare bars x price (each run uses one length only; mixing lengths can be cheaper) | data prep |
| Reuse offcuts on hand | treat each offcut length as an extra stock type with limited count and price 0 | custom model |
| Keep offcuts above X mm (value leftovers) | credit leftover >= X in the pattern value | custom model |
| Exact quantities, no extra pieces | change demand rows to = | custom model |
| Fewer saw setups (patterns) | binary per pattern, cost per setup | custom model |
| Grain/defects on lumber | out of scope (defect-aware cutting) | out of scope |
| Mixed units (ft and in, m and mm) | convert everything to one unit (mm or 1/16 in) | data prep |

## 4. Data to collect
- Stock length(s) and price per bar/roll (must ask).
- Cut list: piece length and quantity (must ask).
- Kerf and end trim (must ask; they change the answer).
- Offcuts on hand (lengths and counts) and the minimum length worth keeping.
- Whether extra pieces are OK.

## 5. Mapping to the engine input
- Piece -> `pieces` [{name, length, demand}]; bar -> `stock_length` (prepped); blade -> `kerf`.
Example (6000 mm bars, 3 mm kerf; prepped `stock_length` = 6000 + 3 = 6003 so the last piece needs no cut):
```json
{"stock_length":6003,"kerf":3,
 "pieces":[{"name":"1450 mm","length":1450,"demand":40},{"name":"980 mm","length":980,"demand":65},{"name":"620 mm","length":620,"demand":30}]}
```
Runs: status optimal, objective 24 bars (= LP bound); 12 bars cut 3x1450 + 980 + 620, 9 bars 6x980, 2 bars 9x620, 1 bar 4x1450; 1 surplus 980 mm piece.
Note: with this prep, `waste_per_bar` (6003 minus pieces and one kerf per piece) equals the real leftover offcut on a 6000 mm bar after n-1 cuts (e.g. 38 mm); saw dust is not counted in it.

## 6. Check back with the person
- Kerf and trim right? Is the last cut really free (piece ends at bar end)?
- Are surplus pieces useful or scrap?
- Single stock length, or can they buy other lengths (prices)?
- Do offcuts on the rack get used first?

## 7. Report in their terms
- Bars to buy and the cutting plan: "cut 12 bars as 1450+1450+1450+980+620 ...", scrap in mm and %.
- Proven best when bars = `lp_bound`; if status `feasible`, say "at most N bars above best".
- Number of distinct patterns (saw setups).
- `piece_value_in_bars`: what each piece really costs in stock ("a 1450 piece uses about a quarter bar").

## 8. When to switch
- Scale (cutting-stock card): up to about 30 piece types with demand in the hundreds within 60 s on the small server; 60 types ran 30 s, 2 bars above the bound.
- Two-dimensional cutting -> `rectangle-packing` (one sheet, no guillotine rule) or out of scope.
- Several stock lengths or offcut stock -> custom model from section 3.
