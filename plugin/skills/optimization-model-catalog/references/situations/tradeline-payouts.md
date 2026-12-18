# Tradeline slots: which card's authorized-user slots go to which broker each cycle

## 1. Id / engines / redirect
- Id: `tradeline-payouts`  Engines: `generalized-assignment` (slots = jobs, brokers = agents, payout = profit)
- Hosted-tool redirect: none

## 2. In their words
- "I have 3 cards with 2 AU slots each; which broker gets which slot this cycle for the most payout?"
- "Broker Y pays more for my Amex but only takes 2 slots a month."
- "Broker X won't take cards under 2 years old or under 10k dollars limit."
- "Some slots are left; is it worth filling them at a low rate?"
- "Plan the next 3 cycles."
Looks like but isn't:
- Picking which new card to open -> `card-churning-spend` (different decision).
- One slot per broker exactly -> `assignment`.
- Pricing what to charge buyers -> out of scope (nonlinear demand / market data).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Slots per card | one job per slot ("Amex-1", "Amex-2"), `size` 1 | data prep |
| Broker takes at most N slots per cycle | agent `capacity` N | template field |
| Payout differs by broker and card | `profit[broker][slot]` | template field |
| Broker's card age / limit / issuer requirements | the person's broker rules, collect them; leave pairs that fail out of `profit` | template field (missing pair = not allowed) |
| Slots may stay empty | `assign_all: false` | template field |
| Broker takes at most k slots of the same card | sum over slots of card c of x_aj <= k_a | custom model (send the extended model to `solve` as algebraic text) |
| Card-level cap on total AUs (issuer/person rule) | fewer slot jobs for that card | data prep |
| Minimum slots a broker needs to keep the account | sum_j x_aj >= Min_a | custom model |
| Several cycles with a total cap per broker | index slots by cycle; capacity per cycle and one total row | custom model |
| Several cycles, independent | solve each cycle separately | data prep |
| Payout net of fees, chargebacks, payment delay | net them into `profit` (person's own numbers) | data prep |
| Risk a broker pays late or not at all | expected payout = payout x person's own reliability estimate | data prep |

## 4. Data to collect
- Cards: name, open slots this cycle, and the facts brokers ask about (age, limit, issuer) (must ask).
- Brokers: payout per slot per card (must ask; never quote market rates), max slots per cycle, their requirements, any per-card limit (person's broker rules, collect them).
- Fees or net payout adjustments.
- One cycle or several.

## 5. Mapping to the engine input
- Each slot -> a job; broker -> agent {name, capacity}; net payout -> `profit[broker][slot]`; failed requirement -> pair left out.
Example (Broker Y does not accept the BofA card, so no BofA pair for Y):
```json
{"agents":[{"name":"Broker X","capacity":3},{"name":"Broker Y","capacity":2}],
 "jobs":["Amex-1","Amex-2","Citi-1","Citi-2","BofA-1"],
 "profit":{"Broker X":{"Amex-1":180,"Amex-2":180,"Citi-1":120,"Citi-2":120,"BofA-1":90},
           "Broker Y":{"Amex-1":200,"Amex-2":200,"Citi-1":110,"Citi-2":110}},
 "size":{"Amex-1":1,"Amex-2":1,"Citi-1":1,"Citi-2":1,"BofA-1":1},"sense":"max","assign_all":false}
```
Runs: status optimal, objective 730 (Amex both slots to Y, Citi both + BofA to X; both brokers full).

## 6. Check back with the person
- Are the payouts net of fees and what you actually receive?
- Are each broker's requirements and slot caps up to date (the person's rules, not ours)?
- Does any broker cap slots per card?
- Is an empty slot better than a low payout (reputation, card health)?

## 7. Report in their terms
- Slot -> broker table, payout per slot, total this cycle, empty slots.
- Full brokers (`binding`): "one more slot at Broker Y would be worth X" (re-solve with capacity +1).
- Slots left empty and why (no eligible broker, or capacity).
- Say the payouts and broker rules are the person's own numbers.

## 8. When to switch
- Scale (engine card): about 20 agents x 100 jobs proven on the small server; bigger gives a plan within a fraction of a percent. Real inventories are far smaller.
- Multi-cycle with shared caps or per-card broker caps -> custom model from section 3.
- Which new cards to open -> `card-churning-spend`.

Calculation aid, not investment, tax or legal advice.
