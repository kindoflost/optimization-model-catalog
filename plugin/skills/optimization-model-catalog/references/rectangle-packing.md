# 2D rectangle packing (CP-SAT)

## 1. Id / family / solver / redirect
- Id: `rectangle-packing`  Family: cutting and packing, 2D  Solver: OR-Tools CP-SAT (NoOverlap2D)
- Hosted-tool redirect: none

## 2. Recognition cues
- "Lay out these panels/labels/parts on a roll of fixed width; how short can it be?" (`strip`)
- "Cut rectangles from a sheet of plywood/glass/metal with least waste."
- "Which boxes fit on this pallet floor / in this truck floor, most value?" (`container`)
- "Nest print jobs / ads / photos on a page."
- "Can these rectangles fit in this area at all?"
Looks like but isn't:
- One dimension only (bars, rolls cut to length): `cutting-stock` or `bin-packing`.
- Several identical sheets, minimise how many: `bin-packing` (1D by area is only a bound) - this card does one sheet/strip.
- Irregular shapes, circles, 3D boxes with stacking: out of scope.
- Guillotine-cut requirement (panel saws): not enforced here - layouts may need non-guillotine cuts.

## 3. Data schema
```json
{"mode": "strip", "width": 5, "height": null, "allow_rotation": false,
 "items": [{"name": "a", "width": 2, "height": 3, "quantity": 1, "value": 6}],
 "options": {"time_limit": 30, "workers": 8}}
```
- `mode`: `strip` (fixed width, all items, minimise height) or `container` (width x height, maximise value).
- Sizes are positive WHOLE numbers in one unit (rescale to mm/cm). `quantity` default 1.
- `value` (container mode): all or none; none = maximise number of items (recorded).
- `allow_rotation` default false (recorded).

## 4. Formulation
- Per item i and allowed orientation o: start x_i, y_i (integers), presence literal p_io; sum_o p_io = packed_i.
- NoOverlap2D over optional intervals [x_i, x_i + w_io) x [y_i, y_i + h_io).
- x_i + w_io <= W; y_i + h_io <= H (container) or <= Hvar (strip), enforced when p_io.
- Strip: packed_i = 1, minimise Hvar, with Hvar >= ceil(total area / W).
- Container: maximise sum_i v_i packed_i.
- Container speed-ups (1.4b): packed area <= W x H (gives the solver a bound); copies of one item packed in order and kept in (y, x) order; the largest single item fixed to the lower-left quarter (mirror images). Tried in strip mode too (plus energetic reasoning, shelf-heuristic hint): no gain or slightly worse on 40 items, so not used there.

## 5. Template
`templates/rectangle_packing.py`, `solve(data)` with CP-SAT; returns the shared contract via `_highs.result`. Solution: `placements` [{item, x, y, width, height, rotated}] (origin bottom-left), `not_packed`, `used_height` or `packed_value`, `utilisation_pct`. No binding/duals (CP). Verified in build: ortools 9.15.6755 has both `num_workers` and `num_search_workers`; template uses `num_workers` (default 8 - set `options.workers` to 1-2 on a small server) and `max_time_in_seconds` (default 30, cap 60).

## 6. Pre-solve checks
- Error if mode, width, height (container) or any item size is missing, not a whole number or <= 0; repeated names; values given for only some items.
- Strip: an item wider than the strip (in every allowed orientation) -> infeasible with its name.
- Container: items that cannot fit at all are listed in a warning and `not_packed`.
- Over 300 item copies: warning that optimality may not be proven.

## 7. Test instance
- `tests/rectangle-packing.json` (strip): width 5, 5 items, no rotation. Optimum height 7. SOURCE: hand-checked - area bound ceil(35/5) = 7 and an explicit height-7 layout.
- `tests/rectangle-packing-container.json` (container): 5 x 4, 6 items, rotation allowed. Optimum value 14. SOURCE: hand-checked by brute force - every subset tested with an exact grid search in plain Python.
Illustrative numbers.

## 8. Scale
Measured on Mario's PC (Linux VM), not Render. Random 20 or 40 items in 5-10 types with copies, sizes 5-40, width 100, rotation on, 30 s limit, 3 seeds. Container 100 x 100, before -> after 1.4b: gap at the limit 87-100% (no usable bound) -> 1-3%; 20 items: 2 of 3 proven (0.04 s and 5-16 s) vs 1 of 3 (20 s) before. Strip: unchanged, 20 and 40 items hit 30 s with 2-7% gap vs the area bound (the bound is weak; layouts are often better than the gap suggests); 10 items optimal about 4 s. Workers: 1 worker did as well as or better than 2 on strip and was clearly better with the speed-ups on container, so on the 0.5 CPU server use `options.workers: 1`. Proving optimal strip layouts beyond about 10-15 items is not realistic.

## 9. Infeasibility
Strip: only an item wider than the strip. Container mode is always feasible (pack nothing). If a person asks "do all of these fit?", use container mode with value = 1 each and check `not_packed` is empty - status optimal with items left means they do NOT all fit (proven).

## 10. Report
- A drawing/table of positions (x, y, size, rotated), the height or value, utilisation %, items left out.
- If `time_limit`: the layout is valid but may not be the best; quote the bound from the warning.
- Mention no kerf/gap and no guillotine cuts were assumed; add kerf by enlarging each item by the blade width.

## 11. Variants
- Kerf/margins: enlarge items.
- Several sheets: bin packing 2D (extend with a sheet index; not in template).
- Guillotine cuts: out of scope here.
- Fixed obstacles (holes, existing pieces): add them as fixed intervals (not in template).
- Must-pack items in container mode: add packed_i = 1 (not in template).
