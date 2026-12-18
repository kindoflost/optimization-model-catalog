# Rec league / pádel / club: who plays whom each week with few courts

## 1. Id / engines / redirect
- Id: `league-court-schedule`  Engines: `round-robin`  Hosted-tool redirect: none (splitting players into balanced teams first: Balanced Group Maker - https://group-maker.kindoflost.com)

## 2. In their words
- "Five pádel pairs, two courts on Thursday nights; everyone plays everyone; how many weeks?"
- "Odd number of teams, so someone sits out every week; make byes fair."
- "Team C is away the first two weeks of March."
- "Home and away should come out even."
- "Club tennis ladder, everybody once, season is 8 weeks."
Looks like but isn't:
- Swiss system (chess Swiss, UEFA Champions League league-phase style: each team plays only k opponents, pairings by pots or by results): NOT in the round-robin engine; planned for a later session. Say so; do not force a round robin.
- Knockout bracket: no optimization, just a draw.
- Making balanced teams from players: Balanced Group Maker (hosted).
- Referees to games: `assignment` / `generalized-assignment` after the schedule.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Courts per night | `courts` (same every round) | template field |
| Season length | `rounds` (most rounds available) | template field |
| Team away some weeks | `unavailable` {team: [round numbers]} | template field |
| Odd number of teams / byes | automatic; `bye` per round in output | template field |
| Home and away twice | `double: true` | template field |
| Even home count | `balance_home_away: true` (single round robin) | template field |
| Fixed pairs in pádel | each pair is one team | data prep |
| Divisions | run once per division | data prep |
| No courts one week (holiday) | list that round in `unavailable` for every team | data prep |
| Fewer (but some) courts some weeks | per-round court limit | custom model: sum_p g_pr <= courts_r; send the extended model to `solve` as algebraic text |
| Named courts / time slots with preferences | index games by court and slot, cost per slot | custom model: g_pcr binary, sum_c over slots; minimise preference cost; send the extended model to `solve` as algebraic text |
| Fair byes (no two byes in a row) | bye_tr <= 1 over any 2 consecutive rounds | custom model; send the extended model to `solve` as algebraic text |
| No three home games in a row (breaks) | break booleans | custom model; send the extended model to `solve` as algebraic text |
| Swiss / k opponents per team / pots | replace "every pair once" with "exactly k games per team" + pot rules | out of scope today (planned later); results-based Swiss pairing is round-by-round, not a fixed schedule |

## 4. Data to collect
- Teams (pairs). Ask.
- Courts per round (games at the same time). MUST ask; never invent.
- Number of weeks available. Ask.
- Weeks each team can't play. Ask.
- Single or double round robin; home/away matters? Ask.

## 5. Mapping to the engine input
Teams -> `teams`; courts -> `courts`; weeks -> `rounds`; absences -> `unavailable` (round numbers from 1). Example (5 pádel pairs, 2 courts, 8 weeks):
```json
{"teams": ["Ana-Bea","Caro-Dani","Eli-Fede","Gabi-Hugo","Ines-Juan"],
 "courts": 2, "rounds": 8,
 "unavailable": {"Eli-Fede": [1], "Ines-Juan": [3,4]},
 "double": false, "balance_home_away": true}
```
Runs: status optimal, objective 6 rounds (lower bound 5; absences cost one week; rounds 1 and 3 have only one game).

## 6. Check back with the person
- Is "court" = one game at a time (two courts = two games per night)?
- Can a team play twice in one night? (Engine: no.)
- Are absences firm, or "prefer not"?
- Does home/away mean anything (own club courts) or just who books?

## 7. Report in their terms
- Week-by-week fixtures, bye list, weeks used vs lower bound and why it can't be shorter (a team's absences, court count).
- Per team: games, byes, home count.
- What-if: one more court or one less absence, re-solve and quote weeks saved.

## 8. When to switch
- Engine card scale: "24/8 10.5 s; 30/15 10.4 s. Fine for any club league."
- Swiss / partial schedules (k opponents), knockout, live result-based pairing -> out of scope today (Swiss planned for a later session).
- Balanced teams from individual players -> Balanced Group Maker first.
