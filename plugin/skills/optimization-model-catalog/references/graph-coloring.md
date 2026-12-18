# Graph coloring / conflict scheduling (CP-SAT)

## 1. Id / family / solver / redirect
- Id: `graph-coloring`  Family: conflict graph partitioning  Solver: OR-Tools CP-SAT
- Hosted-tool redirect: none (balanced teams: Balanced Group Maker)

## 2. Recognition cues
- "Fewest exam slots so no student has two exams at once" (only clashes matter, no rooms).
- "Assign frequencies/channels so neighbouring towers differ."
- "Which meetings can run in parallel? Fewest time blocks."
- "Fewest days so incompatible jobs/chemicals/animals are never together."
- "Color a map / give register allocation / group so no two enemies share a group."
Looks like but isn't:
- Rooms with capacities, teacher availability, slot preferences: `timetabling`.
- Groups must be balanced by size or mix: Balanced Group Maker (hosted) or `seating`.
- Each group has a capacity in size units, not conflicts: `bin-packing`.
- Sports pairings by round: `round-robin`.

## 3. Data schema
```json
{"nodes": ["Math","Physics"], "edges": [["Math","Physics"]],
 "conflicts": {"Math": ["Physics"]},
 "max_colors": null, "colors": ["Mon","Tue","Wed"], "fixed": {"Math": "Mon"},
 "elastic": false, "options": {"time_limit": 30, "workers": 8}}
```
- `edges` (pairs that may not share a color) or `conflicts` {node: [nodes]}. `nodes` optional (default: every node in an edge; add isolated nodes explicitly).
- `colors` = names of slots/days; if given, only that many may be used (recorded). `max_colors` = limit as a number.
- `fixed`: node -> color name (or 0-based index when no names).
- `elastic: true` needs `max_colors`/`colors`: fewest clashing pairs instead of infeasible.

## 4. Formulation
- x_vc boolean: node v gets color c (c < K, K = greedy DSATUR count or the limit); exactly one per node.
- Conflict: x_uc + x_vc <= 1 for each edge, color.
- used_c >= x_vc; symmetry used_c >= used_c+1 (no fixed colors); sum used_c >= clique size.
- Objective: min sum_c used_c. Elastic: clash_uv >= x_uc + x_vc - 1, min sum clash.

## 5. Template
`templates/graph_coloring.py`, CP-SAT, greedy start as hints. Solution: `color` per node (color names or 1..k), `groups` color -> nodes, `colors_used`, `lower_bound_clique` (clique found), `greedy_colors`, `clashes` (elastic). Objective = colors used (elastic: number of clashes). No binding/duals (CP).

## 6. Pre-solve checks
- Error: no edges, edge not a pair, self-loop, edges naming unknown nodes, repeated nodes, fixed color out of range, elastic without a limit.
- Infeasible (named) when a clique larger than `max_colors` is found.
- Records: node list default, color list as limit.

## 7. Test instance
`tests/graph-coloring.json`: Grötzsch graph (11 nodes, 20 edges, no triangle). Optimum **4 colors** though the clique bound is only 2. SOURCE: known chromatic number of the Grötzsch (Mycielski) graph, re-checked by brute force in plain Python: no proper 3-coloring among all 3 to the power 10 colorings (one node fixed), a 4-coloring exists. Node names illustrative.

## 8. Scale
Measured on Mario's PC Linux VM, NOT Render (8 workers): random graphs 30 nodes/140 edges 0.1 s; 50/359 0.5 s; 100/503 0.6 s; 70 nodes/447 edges 28.9 s (proof of optimality is the slow part). All proven optimal. Expect about 50-100 nodes proven; beyond that a good coloring plus a bound (`time_limit`). Fewer workers on the small server -> slower.

## 9. Infeasibility
Only with a color limit or fixed colors: a clique bigger than the limit (named in the warning) or fixed colors on two conflicting nodes. Elastic: fewest conflicting pairs sharing a color, listed - "these 2 students would have two exams in the same slot".

## 10. Report
- Groups per color in the person's terms (slot -> exams), colors used, the clique that forces that many (if bound = answer, say "can't do with fewer: these N all clash with each other").
- If `time_limit`: valid, not proven minimal; give the bound.

## 11. Variants
- Weighted clashes (number of shared students): elastic with weights per edge (not in template).
- Max nodes per color (room limit): add sum_v x_vc <= cap -> closer to `timetabling`.
- Ordered colors (prefer early slots): weight used_c by c.
- Spread (students not two exams in consecutive slots): soft penalty on adjacent colors.
