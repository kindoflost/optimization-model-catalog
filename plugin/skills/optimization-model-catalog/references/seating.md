# Seating / table assignment with affinities (MILP)

## 1. Id / family / solver / redirect
- Id: `seating`  Family: assignment with pair interactions (MILP)  Solver: HiGHS MILP
- Hosted-tool redirect: Balanced Group Maker - https://group-maker.kindoflost.com - when the goal is a balanced MIX per group (same share of each category, numbers evened out), not who wants to sit with whom.

## 2. Recognition cues
- "Wedding seating chart: couples together, my uncle away from my dad."
- "Seat guests at round tables of 8 so friends sit together."
- "Put people in breakout rooms / dorm rooms / teams by who gets along."
- "These pairs must be at the same table, these must not."
- "Conference dinner: mix vendors and clients but keep rivals apart."
Looks like but isn't:
- Balanced groups by category (gender, skill level, department mix): Balanced Group Maker (hosted).
- One person per seat/job with a cost per pair person-job: `assignment`.
- Who sits NEXT to whom around a table (adjacency order): variant below (needs seat positions), not this card.
- Tables with sizes, no affinities, just fit everyone: trivial / `bin-packing`.
- Rooms over time slots with clashes: `timetabling`.

## 3. Data schema
```json
{"guests": ["Ana", "Bea", "Carl"],
 "tables": [{"name": "T1", "capacity": 8, "min": 0}],
 "affinity": [["Ana", "Bea", 5], {"a": "Carl", "b": "Dan", "score": -8}],
 "together": [["Ana", "Bea"]], "apart": [["Carl", "Dan"]],
 "fixed": {"Ana": "T1"}, "elastic": false, "options": {"time_limit": 30}}
```
- `affinity`: score per pair; positive = want together, negative = keep apart. Unlisted pairs = 0 (recorded). Scores are the person's own scale.
- `together` groups: all at one table (hard). `apart` groups: no two at one table (hard). `fixed`: guest -> table. `min`: optional fewest guests per table.

## 4. Formulation
- Variables: x_gt binary (guest g at table t); y_abt in [0,1] for positive pairs; z_ab in [0,1] for negative pairs.
- Objective: max sum_{s>0} s_ab sum_t y_abt + sum_{s<0} s_ab z_ab.
- seat[g]: sum_t x_gt = 1. capacity[t]: sum_g x_gt <= Cap_t (>= min_t).
- y_abt <= x_at, y_abt <= x_bt; z_ab >= x_at + x_bt - 1 for every t.
- together: x_at = x_bt (consecutive pairs of the group). apart: x_at + x_bt <= 1.
- Symmetry: if all tables are identical and nothing is fixed, the first guest sits at the first table.
- Elastic: together/apart rows get a break variable with penalty.

## 5. Template
`templates/seating.py`, `solve(data)`. Solution keys: `tables` {table: guests}, `seat_of`, `happy_pairs`, `unhappy_pairs` (negative pairs seated together), `missed_pairs` (positive pairs apart), `affinity_score`, `broken_rules` (elastic). Objective = total affinity of same-table pairs (penalties excluded). `binding` = full tables. No duals (MILP).

## 6. Pre-solve checks
- Error: missing/non-numeric capacity or score, repeated names, rules or affinity naming unknown guests/tables.
- Infeasible at once (with the numbers): more guests than seats; table minimums above guest count.
- Warns: no affinities (any seating is equally good); a together group larger than the biggest table.
- Records: unlisted pairs neutral; only same table counts, not seat order.

## 7. Test instance
`tests/seating.json`: 9 guests, tables of 3/3/4, random scores (some negative), Ana+Bea together, Carl/Dan apart. Optimum 16. `tests/seating-identical-tables.json`: 8 guests, 2 identical tables of 4 (exercises the symmetry rule), optimum 16. SOURCE: brute force over all 3 to the power 9 = 19,683 and 2 to the power 8 = 256 seatings in plain Python, capacities and rules checked. Illustrative scores (seed 30). Also checked by hand: together and apart on the same pair -> infeasible; elastic breaks one rule and reports it.

## 8. Scale
Measured on Mario's PC Linux VM, NOT Render (allow a few times longer): 30 guests x 5 tables of 6, 39 scored pairs 5.9 s proven; 40 guests x 5 tables of 8, 93 pairs hit the 60 s limit (good plan, not proven); 60 guests/174 pairs and 100 guests/491 pairs hit the limit. Estimate for the small server: up to about 25-30 guests proven; a full wedding (100-200 guests) gets a good plan, not proven best. Tip: seat couples/families as one guest ("Smith family", size counted by using a table capacity in people - variant below).

## 9. Infeasibility
Causes: together groups too big for any table; apart groups larger than the number of tables; fixed seats contradicting together/apart; more fixed guests than a table holds. Elastic: each broken together/apart rule costs 1000 x largest |score| (recorded); report `broken_rules` ("Carl and Dan had to share T2"). Seat shortage is reported before solving with how many seats are missing.

## 10. Report
- Table-by-table list; affinity score; which wished-for pairs were missed and which feuding pairs share a table.
- Value of a change: re-solve with one more table or seat and quote the score change (no shadow prices for MILP).
- `time_limit`: good chart, not proven best; offer to fix a few guests and rerun.
- For balanced mixes per table, point to Balanced Group Maker.

## 11. Variants
- Parties of several people (families): give each party a size, capacity row = sum size_g x_gt <= Cap_t.
- Seat adjacency around a round table: seat positions s, x_gst binary and neighbour pairs (much harder; CP-SAT).
- Head table / VIP table: `fixed`.
- Mix rule (at least one host per table): sum_{g in hosts} x_gt >= 1.
- Same model for dorm rooms, breakout rooms, carpools (no route).
