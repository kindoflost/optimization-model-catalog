# Split a marketing budget across channels (linear returns only)

## 1. Id / engines / redirect
- Id: `marketing-budget-split`  Engines: `product-mix`  Hosted-tool redirect: none

## 2. In their words
- "I have $100k for the quarter. How much to search, social, email, radio?"
- "Search tops out at $40k, there just isn't more inventory."
- "We promised the email vendor at least $5k."
- "Our designers only have 150 hours; every channel needs creative."
- "Is it even worth spending the whole budget?"
- "What would another $10k of budget be worth?"
Looks like but isn't:
- Each extra dollar earns less than the last (saturation, response curves): out of scope: nonlinear (see table for the tier approximation).
- Fund or don't fund whole campaigns with fixed costs: `knapsack` (yes/no projects).
- Ad spend over many weeks with carry-over (adstock): out of scope: dynamic/nonlinear.
- Estimating the return per channel from past data: out of scope: statistics (marketing-mix modelling), not optimization.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Channel caps (inventory, platform limit) | `max` per channel | template field |
| Committed minimums | `min` per channel | template field |
| Total budget | Resource "Budget" with `available`, usage 1 per $1k | template field |
| Other limits (creative hours, agency hours) | Extra resources with usage per $1k | template field |
| Return per channel | `profit` = expected gross margin per $1k minus the $1k spent (net), in $k | data prep |
| "Use it or lose it" budget | Set `profit` = gross return (do not subtract the spend), so any channel returning more than 0 is filled; or require sum = budget with an equality row (custom) | data prep |
| Spend in whole $1k blocks | `integer_units: true` | template field |
| Max share of budget in one channel (no more than 40%) | Add resource row "Search share": usage 1 on Search, available 0.4 x budget | data prep |
| Floor on a group (at least $20k on radio + print) | Resource with `available` -20 and usage -1 per $1k on each group channel (a >= row written as <=; the template warns about the negatives, expected). Tested: forces Radio to 20, objective 61. A floor as % of actual spend (not of budget) needs a custom row sum_g x_g - 0.3 sum_all x >= 0, which the same trick also expresses with usage 0.3-1 on group channels and 0.3 on others, available 0 | data prep |
| Diminishing returns | Out of scope: nonlinear. A tiered approximation (Search first $20k at return a, next $20k at lower b, each tier its own product with max) works only when returns fall; say it is an approximation | out of scope |
| Uncertain returns | Out of scope: stochastic; solve with low/expected/high returns | out of scope |

## 4. Data to collect
- Budget and the period it covers **must ask**.
- Expected return per $1k for each channel, and what "return" means (margin, revenue, leads x value) **must ask; never invent response rates**.
- Caps and committed minimums per channel **must ask**.
- Any other scarce input (creative or staff hours) per $1k.
- Whether unspent budget is lost.

## 5. Mapping to the engine input
- products[] = channels, unit = $1k spent; profit = net return per $1k (in $k).
- resources[] = budget ($k) and creative hours; usage = per $1k.
```json
{"products": [
  {"name": "Search ($1k)", "profit": 0.8, "max": 40},
  {"name": "Social ($1k)", "profit": 0.5, "max": 50},
  {"name": "Email ($1k)", "profit": 2.0, "min": 5, "max": 10},
  {"name": "Radio ($1k)", "profit": 0.2},
  {"name": "Print ($1k)", "profit": -0.1}],
 "resources": [{"name": "Budget ($1k)", "available": 100}, {"name": "Creative hours", "available": 150}],
 "usage": {"Budget ($1k)": {"Search ($1k)": 1, "Social ($1k)": 1, "Email ($1k)": 1, "Radio ($1k)": 1, "Print ($1k)": 1},
           "Creative hours": {"Search ($1k)": 1, "Social ($1k)": 3, "Email ($1k)": 4, "Radio ($1k)": 2, "Print ($1k)": 2}}}
```
Runs: status optimal, objective 63.67 ($63.7k net): Search 40 (cap), Email 10 (cap), Social 23.3; only $73.3k of $100k spent because creative hours bind (dual 0.167 = $167 net per extra creative hour); budget dual 0. Numbers are illustrative.

## 6. Check back with the person
- Is the return per $1k the same for the first and the last dollar in each channel? (If not, this is only an approximation.)
- Is return net of the spend, or gross?
- Must the whole budget be spent?
- Are the caps hard (no more inventory) or soft?
- Is any other team or tool a bottleneck?

## 7. Report in their terms
- Spend per channel in dollars and as % of budget; expected net return.
- What binds: "creative hours, not money, limit you; $26.7k would go unspent."
- What-ifs from duals: "each extra creative hour is worth about $167"; "more budget is worth nothing until you add creative capacity."
- Say plainly the returns are assumed constant per dollar.

## 8. When to switch
- Product-mix card: 2,000 products x 500 resources in about 6 s (measured); fine for any channel list.
- Saturating returns: nonlinear solver or tiered approximation (stated as approximation).
- Yes/no campaigns with fixed costs: `knapsack`.
- Weekly flighting with carry-over: out of scope: dynamic.
