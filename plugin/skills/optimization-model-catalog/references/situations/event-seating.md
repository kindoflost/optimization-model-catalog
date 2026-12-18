# Wedding / event seating: couples together, feuds apart, kids table

## 1. Id / engines / redirect
- Id: `event-seating`  Engines: `seating`  Hosted-tool redirect: Balanced Group Maker - https://group-maker.kindoflost.com (when each table should get the same MIX of categories, not who likes whom)

## 2. In their words
- "Wedding seating chart, 10 tables of 8; couples must sit together."
- "Keep my uncle away from my dad, please."
- "All the kids at one table near the parents."
- "Grandma should sit with her son if possible."
- "Company dinner: mix clients and staff, but rival vendors not at the same table."
Looks like but isn't:
- Same mix per table (gender, department, level): Balanced Group Maker (hosted).
- Who sits NEXT to whom around the table: seat-order variant in the engine card (not in template; CP-SAT).
- One person per seat with a cost per person-seat: `assignment`.
- Rooms over time slots: `school-timetable` / `timetabling`.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Couples / families together | `together` [[a, b, ...]] (hard) | template field |
| Feuds | `apart` [[a, b]] (hard) or negative `affinity` (soft) | template field |
| "Would be nice" pairs | positive `affinity` [a, b, score] | template field |
| Kids table, head table, VIPs | `fixed` {guest: table} | template field |
| Tables of different sizes | `tables[].capacity` | template field |
| No near-empty tables | `tables[].min` | template field |
| Rules can't all hold | `elastic: true` -> `broken_rules` | template field |
| Family counted as one unit with size | use `together` on each member; or party size in capacity | data prep (together) / custom model for party sizes: sum_g size_g x_gt <= Cap_t with one x per party; send the extended model to `solve` as algebraic text |
| At least one host / one Spanish speaker per table | sum_{g in hosts} x_gt >= 1 | custom model; send the extended model to `solve` as algebraic text |
| Seat order, neighbours | seat positions x_gst + neighbour pairs | custom model (much harder, CP-SAT); send the extended model to `solve` as algebraic text |
| Distance of table from the stage / dance floor | table-preference score per guest | custom model: add sum c_gt x_gt to the objective; send the extended model to `solve` as algebraic text |
| Plus-ones not yet known | placeholder guest names | data prep |
| Wheelchair access table | `fixed` to the accessible table | template field |

## 4. Data to collect
- Guest list (names unique). Ask.
- Tables and seats per table. MUST ask; never invent.
- Must-together groups, must-apart pairs, fixed seats. Ask.
- Nice-to-have pairs with a score on their own scale (e.g. +5 very close, -2 awkward). Ask; scores change the answer.

## 5. Mapping to the engine input
Guests -> `guests`; tables -> `tables`; couples -> `together`; feuds -> `apart`; kids -> `fixed` to the kids table; wishes -> `affinity`. Example:
```json
{"guests": ["Ana","Ben","Carla","Dario","Uncle-Tito","Dad","Mia-kid","Leo-kid","Sofi-kid","Grandma"],
 "tables": [{"name": "T1", "capacity": 4}, {"name": "T2", "capacity": 3}, {"name": "Kids", "capacity": 3}],
 "together": [["Ana","Ben"], ["Carla","Dario"]],
 "apart": [["Uncle-Tito","Dad"]],
 "fixed": {"Mia-kid": "Kids", "Leo-kid": "Kids", "Sofi-kid": "Kids"},
 "affinity": [["Grandma","Dad",5], ["Ana","Carla",3], ["Uncle-Tito","Ben",2], ["Grandma","Uncle-Tito",-2]]}
```
Runs: status optimal, objective 7 (T1 Carla, Dario, Dad, Grandma; T2 Ana, Ben, Uncle-Tito; Ana-Carla wish missed; all tables full).

## 6. Check back with the person
- Which "apart" are absolute and which are just awkward (soft negative score)?
- Are the scores on one scale (is +5 really worth more than +3 + +2)?
- Are the kids fixed, or just preferred at the kids table?
- Does seat order at the table matter, or only the table?

## 7. Report in their terms
- Table-by-table list; wishes met, wishes missed, feuding pairs at one table (should be none).
- Full tables (`binding`) are where one more chair would help; re-solve with one more seat and quote the score change (no shadow prices).
- Elastic: say which rule had to give ("Uncle Tito and Dad share T2").

## 8. When to switch
- Engine card scale: "30 guests x 5 tables of 6, 39 scored pairs 5.9 s proven"; "40 guests x 5 tables of 8, 93 pairs hit the 60 s limit"; "a full wedding (100-200 guests) gets a good plan, not proven best". The card suggests seating families as one guest, but the template counts each guest as one seat, so party sizes need the custom model above.
- Balanced mix per table -> Balanced Group Maker. Seat order around the table -> custom CP-SAT model.
