# Credit-card churning: which sign-up bonuses to chase and where to put planned spend

## 1. Id / engines / redirect
- Id: `card-churning-spend`  Engines: `knapsack` (step 1: which cards to apply for, spend windows and application limits as budgets), `generalized-assignment` (step 2: route planned purchases to cards, without the minimum-spend rule)
- Hosted-tool redirect: none

## 2. In their words
- "Which new cards should I open this quarter to get the most bonus value from my normal spending?"
- "I can only put about 6k dollars on cards in the next 3 months; which minimum spends can I hit?"
- "Issuer X lets me hold only one of its cards; P or Q?"
- "I have a 4k dollars minimum spend due by March and rent, insurance and groceries coming; which goes on which card?"
- "I only want 2 new applications this year."
Looks like but isn't:
- Selling authorized-user slots to brokers -> `tradeline-payouts`.
- Choosing a points redemption -> out of scope (pricing/valuation, no fixed model).
- Paying down balances to cut interest -> debt payoff (separate LP, not in these templates).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Bonus value net of annual fee | item `value` = bonus valued in dollars + rewards on the required spend - first-year fee (person's own valuation) | data prep |
| Minimum spend before a deadline | split the person's spend forecast into windows; item `use` = spend it needs in each window; window total = `budgets` limit | template field (`budgets`, `use`) |
| Issuer application rules (counts in a window, one-card-per-family, cooldowns) | the person's own issuer rules, collect them; count limits -> a budget "Applications" with `use` 1; "only one of" -> `mutually_exclusive`; card not eligible now -> `fixed` 0 | template field |
| Card already opened, bonus in progress | `fixed` 1 | template field |
| Card B only worth it after card A (transfer partner) | `requires` [["B","A"]] | template field |
| Spend can shift between windows (flexible timing) | per-card per-window spend variables s_ct, sum_t<=deadline s_ct >= MinSpend_c * x_c, sum_c s_ct <= Spend_t | custom model (send the extended model to `solve` as algebraic text) |
| Which purchase goes on which card (step 2) | GAP: jobs = purchases, agents = cards, `profit` = rewards earned, `capacity` = available credit | template field |
| Step 2 must also hit each new card's minimum spend | sum_j amount_j x_cj >= MinSpend_c on chosen cards | custom model |
| Purchase can be split across cards | continuous x (transportation-like LP) | custom model |
| Credit score impact, approval odds | expected value = value x person's own approval estimate | data prep; real approval modelling out of scope |
| Manufactured spend, fees per transaction | net fees into `value`; legality and terms are the person's to check | data prep |

## 4. Data to collect
- Candidate cards: bonus, the person's dollar value per point, minimum spend and deadline, annual fee (must ask; never quote current offers).
- Spend forecast by month (organic spend they would make anyway) (must ask).
- Their issuer rules: application count limits, one-per-family rules, cooldowns (the person's own rules; collect them, do not supply them).
- Cards already open with bonuses in progress; credit limits if routing purchases.

## 5. Mapping to the engine input
- Spend window -> `budgets` entry with the forecast spend; application cap -> budget "Applications"; card -> item {value, use {window: required spend, "Applications": 1}}; issuer "only one of" -> `mutually_exclusive`.
Example (illustrative cards and values; person's rule: at most 2 applications, only one of P or Q):
```json
{"budgets":[{"name":"Spend Jan-Mar","limit":6000},{"name":"Spend Apr-Jun","limit":5000},{"name":"Applications","limit":2}],
 "items":[{"name":"Card P","value":750,"use":{"Spend Jan-Mar":4000,"Spend Apr-Jun":0,"Applications":1}},
  {"name":"Card Q","value":600,"use":{"Spend Jan-Mar":3000,"Spend Apr-Jun":0,"Applications":1}},
  {"name":"Card R","value":900,"use":{"Spend Jan-Mar":2000,"Spend Apr-Jun":4000,"Applications":1}},
  {"name":"Card S","value":400,"use":{"Spend Jan-Mar":1000,"Spend Apr-Jun":0,"Applications":1}}],
 "mutually_exclusive":[["Card P","Card Q"]]}
```
Runs: status optimal, objective 1650 (Card P + Card R; Jan-Mar spend and the 2 applications fully used; template warns Apr-Jun limit does not matter).

## 6. Check back with the person
- Is the spend forecast money you would spend anyway (no extra buying)?
- How do you value a point in dollars?
- Are your issuer rules complete and current (your rules, not ours)?
- Can spend for a card be moved between months before its deadline (then custom model)?

## 7. Report in their terms
- Cards to apply for, net value each, spend needed per window vs forecast.
- Binding limits: here the Jan-Mar spend and the application count; re-solve with 3 applications or +1k dollars spend to show what each is worth.
- Step 2: purchase -> card list, rewards earned, minimum spends met (check by hand unless the custom row is added).
- Say every rule and value came from the person.

## 8. When to switch
- Scale (knapsack card): a few hundred items with up to about 5 budgets within 60 s; card lists are tiny. GAP about 20 x 100 proven.
- Flexible timing or minimum spend inside the routing step -> custom model from section 3.
- Slots for tradeline brokers -> `tradeline-payouts`.

Calculation aid, not investment, tax or legal advice.
