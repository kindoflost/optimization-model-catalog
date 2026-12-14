# Which generators or machines to run each hour (unit commitment, light)

## 1. Id / engines / redirect
- Id: `which-units-to-run`  Engines: none fits as is; closest is `lot-sizing` (binary on/off with a fixed charge), extended as a custom model  Hosted-tool redirect: none

## 2. In their words
- "We have three gensets. Which ones do we run each hour to cover the load cheapest?"
- "Starting the big boiler costs a lot, and once it's on it can't go below 40%."
- "Should we keep compressor 2 idling through lunch or shut it and restart?"
- "Plan tomorrow's pumps hour by hour to meet the water demand."
- "Keep 10% spare capacity on line at all times."
Looks like but isn't:
- Each product has its own demand and the machine makes one product at a time: `lot-sizing` / situation `bakery-brewery-runs`.
- No on/off decision, only how much from each source: `product-mix` or `multi-period-production` (LP).
- Grid power flow, voltage, network losses: out of scope: AC power flow is nonlinear.
- Real-time dispatch every few seconds: out of scope: rules engine / heuristic (SKILL.md).

## 3. Messy extras and how to handle them
Why not `lot-sizing`: its template gives every product its own demand and stock, has no minimum output when on, and charges setup every period a product runs (that is a running cost, not a start-up cost). Several units serving one shared load cannot be stated in its fields. So the whole situation is a custom model on the same HiGHS helper (`templates/_highs.py`).

Core custom model (u on, v start, p output; per unit g and hour t):
- min sum c_g p_gt + f_g u_gt + S_g v_gt;  sum_g p_gt = D_t;  Pmin_g u_gt <= p_gt <= Pmax_g u_gt;  v_gt >= u_gt - u_g,t-1.

| extra | how | status |
|---|---|---|
| Start-up cost | S_g v_gt with v_gt >= u_gt - u_g,t-1 | custom model |
| Minimum output when on | p_gt >= Pmin_g u_gt | custom model |
| Running (no-load) cost per hour on | f_g u_gt | custom model |
| Spinning reserve (10% spare on line) | sum_g Pmax_g u_gt >= 1.1 D_t | custom model |
| Unit already on at the start | u_g,0 given as data | custom model |
| Minimum up / down time (on for at least k hours) | sum_{k=t-UT+1..t} v_gk <= u_gt; similar for down time | custom model |
| Ramp limits | p_gt - p_g,t-1 <= R_g (and the reverse) | custom model |
| Fuel cost curve not straight | Split each unit into 2-3 linear segments with rising cost | data prep |
| Load uncertain / renewables | Out of scope: stochastic; solve a few load scenarios | out of scope |
| Large fleet, 15-minute steps, network | Out of scope here: dedicated unit-commitment software | out of scope |
The hosted solver cannot run any of this yet; it needs an AI with a code runtime.

## 4. Data to collect
- Load per hour (or per period) **must ask**.
- Each unit: max output, min output when on, cost per unit of output, cost per hour while on, start-up cost **must ask**.
- Which units are on right now; min up/down times; ramp limits; reserve rule (their rule, collect it).

## 5. Mapping to the engine input
No template. Scratch extension of `_highs.Model` with the core model above (plus the reserve row), input shape:
```json
{"demand": [90, 120, 170, 200, 150, 100], "reserve_pct": 10,
 "units": [
  {"name": "G1", "min_output": 40, "max_output": 100, "cost_per_unit": 20, "cost_per_hour_on": 50, "startup_cost": 500, "on_at_start": 1},
  {"name": "G2", "min_output": 30, "max_output": 80,  "cost_per_unit": 25, "cost_per_hour_on": 30, "startup_cost": 200, "on_at_start": 0},
  {"name": "G3", "min_output": 10, "max_output": 50,  "cost_per_unit": 40, "cost_per_hour_on": 10, "startup_cost": 50,  "on_at_start": 0}]}
```
Runs (scratch custom model, not a catalog template): status optimal, objective 19170. G1 runs all 6 hours (90, 90, 100, 100, 100, 70), G2 starts in hour 2 (30, 60, 80, 50, 30), G3 only hours 3-4 (10, 20). G2 starts in hour 2 because the 10% reserve (132) exceeds G1's 100; once on it must make at least 30, so G1 backs down to 90. Numbers are illustrative.

## 6. Check back with the person
- Once a unit starts, must it stay on a minimum number of hours?
- How fast can each unit change output?
- How much spare capacity must be on line, and is that your rule or a contract's?
- Is cost per unit of output flat, or worse at low load?
- Can load go unserved at a price (shed load), or never?

## 7. Report in their terms
- Hour-by-hour table: which units on, output of each, load, spare capacity.
- Starts per unit and the cost split: fuel/output, running, start-ups.
- What drives it, e.g. "G3, the dearest per unit, runs only in the two peak hours."
- MILP: no shadow prices; value a change (bigger G2, lower reserve) by re-solving.

## 8. When to switch
- No catalog engine card covers this, so no measured scale. Estimate (not measured): a few units x 24-48 hours is small for HiGHS MILP; dozens of units x 15-minute steps with min up/down times is unit-commitment software territory.
- No on/off decisions: `multi-period-production` or `product-mix` (LP).
- Network flow limits with linear (DC) approximation: `min-cost-flow` ideas plus the core model, custom.
