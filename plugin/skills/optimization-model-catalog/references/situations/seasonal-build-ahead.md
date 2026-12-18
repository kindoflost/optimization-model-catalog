# Seasonal business: build ahead, pay overtime, or bring in temps?

## 1. Id / engines / redirect
- Id: `seasonal-build-ahead`  Engines: `multi-period-production` (fixed crew, units of product), `workforce-planning` (headcount changes, labor-hours)  Hosted-tool redirect: none (named day-by-day rosters: Shift Scheduler https://staff-scheduling.kindoflost.com/shift-schedule)

## 2. In their words
- "Our peak is April-May. Do we build stock in winter or run overtime in spring?"
- "Should we hire seasonal people for the rush or just pay overtime?"
- "Warehouse space is tight, so we can only pre-build so much."
- "What's the cheapest plan to get through the season without missing orders?"
- "How many people do we need each month, and when do we let them go?"
Looks like but isn't:
- Changeovers between many products decide run sizes: `lot-sizing` / situation `bakery-brewery-runs`.
- Who works which shift on which day: hosted Shift Scheduler (see `shift-scheduler` redirect card).
- One week, which products to make: situation `weekly-production-plan`.
- Demand forecast is the real question (how big is the peak?): out of scope: forecasting; solve per scenario.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Overtime with its own cap and cost | `overtime_capacity`, `overtime_cost` (multi-period) or `overtime_wage`, `max_overtime_hours` (workforce) | template field |
| Holding cost of pre-built stock | `holding_cost` (per unit per period); workforce: `inventory.holding_cost` per labor-hour | template field |
| Late delivery allowed at a penalty | `backorders: {"allowed": true, "cost": c}` (multi-period only) | template field |
| Stock on hand now, stock wanted at season end | `initial_inventory`, `final_inventory` | template field |
| Hiring and layoff costs, current crew | workforce: `hire_cost`, `fire_cost`, `initial_workers`, `max_hire_per_period`, `max_fire_per_period` | template field |
| Costs differ by month | Give a list instead of a scalar (one per period) | template field |
| Temps / subcontractor as a third source | Add z_t >= 0, z_t <= temp_cap_t, cost temp_cost_t z_t, and + z_t in each balance row. Not in either template; send the extended model to `solve` as algebraic text. If no overtime exists, temps can be put in the overtime slot instead (data prep) | custom model |
| Warehouse space limit | I_t <= space_t (per period). Not in template | custom model |
| Product perishes / goes out of fashion | I_t <= demand over the next L periods; see `bakery-brewery-runs`. Not in template | custom model |
| Several products sharing the crew | Aggregate into one unit (labor-hours or a standard unit) before entry | data prep |
| Uncertain peak | Out of scope: stochastic; run low/expected/high demand cases | out of scope |

## 4. Data to collect
- Demand per month (in units, or labor-hours for workforce) **must ask; never invent a forecast**.
- Regular capacity and cost per unit; overtime cap and cost **must ask**.
- Holding cost per unit per month (storage, capital, spoilage) **must ask**.
- Stock now and stock wanted at the end **must ask**.
- If headcount changes: crew now, hours per worker per month, monthly wage, hire and layoff cost **must ask**.
- Temps: hours or units available and cost; warehouse space; whether late delivery is allowed and its cost.

## 5. Mapping to the engine input
Fixed crew, units of product (`multi-period-production`):
```json
{"periods": ["Jan","Feb","Mar","Apr","May","Jun"],
 "demand": [800, 900, 1500, 2200, 2600, 1200],
 "regular_capacity": 1400, "regular_cost": 20,
 "overtime_capacity": 300, "overtime_cost": 28,
 "holding_cost": 1.5, "initial_inventory": 200, "final_inventory": 300,
 "backorders": {"allowed": false}}
```
Runs: status optimal, objective 200250 (regular full every month, overtime 200/300/300/100 in Mar-Jun, stock peaks at 1400 end of March).

Headcount version (`workforce-planning`, demand converted to labor-hours at 2 h per unit, made-ahead work allowed):
```json
{"periods": ["Jan","Feb","Mar","Apr","May","Jun"],
 "demand_hours": [1600, 1800, 3000, 4400, 5200, 2400],
 "hours_per_worker": 160, "regular_wage": 4000,
 "overtime_wage": 38, "max_overtime_hours": 30,
 "hire_cost": 2500, "fire_cost": 3000, "initial_workers": 12,
 "inventory": {"allowed": true, "holding_cost": 3, "initial": 0, "final_min": 0}}
```
Runs: status optimal, objective 524400 (hire 8 in Jan, hold 20 through May, let 5 go in Jun, no overtime; work built ahead up to 3200 hours). Numbers are illustrative.

## 6. Check back with the person
- Can orders ship late, and what does a late unit really cost (discount, lost customer)?
- How much can the warehouse hold?
- Is overtime limited by law, contract or people's willingness? (Their rule; collect the number.)
- Can temps do the same work at the same speed? What do they cost per hour all-in?
- Does the product keep, or does it spoil or go out of style?

## 7. Report in their terms
- Month table: regular, overtime (and temps), stock at month end, vs demand; or headcount, hires, layoffs.
- Cost split: regular, overtime, holding, hiring/layoff.
- Shadow prices (multi-period): cost of one more unit of demand by month, e.g. "one more unit in May costs about 31 dollars, because it has to be built in March overtime and stored two months." This example gives Jan 25, Feb 26.5, Mar 28, Apr 29.5, May 31, Jun 28.
- Headcount version is integer: value changes by re-solving.

## 8. When to switch
- Multi-period card: 520 periods solved in 0.03 s (measured); several thousand fine.
- Workforce card: 52 periods with inventory in 0.6 s (measured); a few hundred periods fine.
- Several products with setups: `lot-sizing`. Skills by person or day-by-day rosters: Shift Scheduler.
- Temps, warehouse cap, shelf life: custom model above.
