# How many of each to make this week (with overtime and batch rules)

## 1. Id / engines / redirect
- Id: `weekly-production-plan`  Engines: `product-mix` (+ `lot-sizing` when changeovers matter, `multi-period-production` when several weeks are linked by stock)  Hosted-tool redirect: none

## 2. In their words
- "We have 200 assembly hours and a pile of oak this week. How many tables, chairs and shelves should we build?"
- "Is it worth paying overtime to squeeze in more chairs?"
- "We only make tables in batches of 10, and the customer wants at least 20."
- "Which products are we losing money on with the hours we have?"
- "What's one more hour on the saw worth to us?"
- "Set the shop's build list for next week."
Looks like but isn't:
- Every switch between products costs a cleanup or setup hour, and that drives the answer: `lot-sizing` / situation `bakery-brewery-runs`.
- Planning many weeks ahead with stock carried between them: `multi-period-production` / situation `seasonal-build-ahead`.
- In what order to run the jobs so they ship on time: `single-machine-tardiness` or `parallel-machines` (sequencing, not quantities).
- Price drops when they sell more (demand curve): out of scope: nonlinear.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Overtime hours at a premium | Add a product "Overtime hour" with `profit` = minus the overtime premium, `max` = overtime hours allowed, and usage -1 on the labor resource (it adds hours). The template warns about negative usage and negative profit; both are expected here. | data prep |
| Contract minimum / market maximum | `min` / `max` on each product | template field |
| Whole units only | `integer_units: true` (MILP, no shadow prices; run once with false to get them) | template field |
| Made only in batches of N | Redefine the product unit as one batch (profit, usage and min/max per batch) and set `integer_units: true` | data prep |
| Minimum run "if we make it at all, make at least 50" | Binary z_p: x_p >= L_p z_p, x_p <= U_p z_p. Product-mix template has no binaries; the send the extended model to `solve` as algebraic text | custom model |
| Fixed setup cost per product made | Same binary z_p with cost F_p z_p in the objective; or `lot-sizing` if over several periods | custom model |
| Labor paid anyway (salaried crew) | Leave regular wages out of `profit`; profit = price minus materials and other variable costs only | data prep |
| Material bought by the truckload / price breaks | Quantity discounts are nonlinear; out of scope (piecewise MILP) | out of scope |
| Uncertain orders | Out of scope: stochastic; solve a few demand cases instead | out of scope |

## 4. Data to collect
- Each product: contribution per unit (price minus variable cost) **must ask**; min to make (orders already promised) and max it can sell **must ask**.
- Each limited resource (labor hours, machine hours, material on hand): amount available this week **must ask**.
- Usage per unit of each product on each resource **must ask** (from routings / bills of material).
- Overtime: hours allowed and extra cost per hour **must ask** if they use overtime.
- Whole units or batch size: ask; never assume fractional is fine for big items.

## 5. Mapping to the engine input
- products[] = what they make (one per product, or per batch); profit = contribution; min/max = orders and market cap.
- resources[] = each scarce thing; usage[resource][product] = consumption per unit; blank = 0.
- Overtime = extra product with negative profit and usage -1 on the labor row.
```json
{"products": [
  {"name": "Tables (batch of 10)", "profit": 400, "min": 2, "max": 8},
  {"name": "Chairs (batch of 10)", "profit": 150, "max": 20},
  {"name": "Shelves (batch of 10)", "profit": 220},
  {"name": "Overtime hour", "profit": -12, "max": 40}],
 "resources": [
  {"name": "Assembly hours", "available": 200},
  {"name": "Saw hours", "available": 60},
  {"name": "Oak board-feet", "available": 1500}],
 "usage": {
  "Assembly hours": {"Tables (batch of 10)": 30, "Chairs (batch of 10)": 12, "Shelves (batch of 10)": 18, "Overtime hour": -1},
  "Saw hours": {"Tables (batch of 10)": 8, "Chairs (batch of 10)": 4, "Shelves (batch of 10)": 5, "Overtime hour": 0},
  "Oak board-feet": {"Tables (batch of 10)": 250, "Chairs (batch of 10)": 60, "Shelves (batch of 10)": 120, "Overtime hour": 0}},
 "integer_units": true}
```
Runs: status optimal, objective 2602 (4 table batches, 7 chair batches, 4 overtime hours; assembly and saw binding). Same data with `integer_units: false`: status optimal, objective 2625 (5 tables, 4.17 chairs, no overtime), shadow price of an assembly hour 11.25, below the 12 overtime premium, which is why the LP skips overtime.

## 6. Check back with the person
- Is the profit per unit after materials only, or after labor too? (Paid-anyway labor must not be in it.)
- Can a batch be split, or is it whole batches only?
- Are the minimums firm orders, and can anything be carried into next week?
- Is overtime limited per person or in total? Does it cost the same every hour?
- Is anything else scarce (a finisher, a kiln, storage space) that we left out?

## 7. Report in their terms
- Build list: "4 batches of tables, 7 of chairs, no shelves; use 4 overtime hours."
- Profit for the week and what binds ("assembly and saw are full; oak has 80 board-feet spare").
- From the fractional run: "one more assembly hour is worth about 11 dollars; overtime at 12 dollars does not pay unless whole batches force it."
- Products at zero: "shelves don't earn enough per assembly hour at today's prices."

## 8. When to switch
- Product-mix card scale: 2,000 products x 500 resources solved in about 6 s (measured); integer mode much less, a few hundred integer variables.
- Changeovers or setup time per product drive it: `lot-sizing`.
- Several weeks with stock between them: `multi-period-production` or `lot-sizing`.
- Sequence and due dates: `single-machine-tardiness`, `parallel-machines`, `flow-shop`, `job-shop`.
