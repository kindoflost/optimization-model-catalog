# Round-robin league schedule (CP-SAT)

## 1. Id / family / solver / redirect
- Id: `round-robin`  Family: sports scheduling  Solver: OR-Tools CP-SAT
- Hosted-tool redirect: none

## 2. Recognition cues
- "Everyone plays everyone once; we have only 2 courts; how few weeks?"
- "Pádel / tennis / rec-league fixtures with field limits and teams that can't play some weeks."
- "Double round robin, home and away."
- "Balance home games per team."
- Situation card `situations/league-court-schedule.md`: rec-league / pádel schedules with court limits (idea 31).
Looks like but isn't:
- Split players into balanced teams first: Balanced Group Maker (hosted).
- Pairings decided round by round from results (Swiss): not a fixed schedule - see Variants.
- Fewest time slots for conflicting events (no pairs): `graph-coloring`.
- Referee/official assignment: `assignment` / `generalized-assignment` after the schedule.

## 3. Data schema
```json
{"teams": ["A","B","C","D","E","F"], "double": false, "courts": 2, "rounds": 12,
 "unavailable": {"A": [1,2,3,4]}, "balance_home_away": false,
 "options": {"time_limit": 30, "workers": 8}}
```
- `double` default false (recorded, affects answer); true = ordered pairs, first team at home.
- `courts` = games that fit in one round; default n/2 (recorded, affects answer).
- `rounds` = most rounds available; default = number of games (recorded).
- `unavailable`: team -> round numbers (1-based).
- `balance_home_away` (single RR): home games per team between floor and ceil of (n-1)/2.

## 4. Formulation
- g_pr boolean: pair p plays in round r (only if both free).
- Each pair exactly once; each team at most one game per round; sum_p g_pr <= courts.
- Home (optional): h_p boolean; home count per team in [floor, ceil].
- last >= r when g_pr; last >= lower bound; minimise last.

## 5. Template
`templates/round_robin.py`, CP-SAT. Solution: `rounds` [{round, games [[home, away]], bye}], `rounds_used`, `lower_bound`, `note` on home/away. Objective = rounds used. No binding/duals (CP).

## 6. Pre-solve checks
- Error: <2 teams, repeated names, unknown team in unavailable, non-whole courts/rounds.
- Infeasible (named): a team with fewer free rounds than games; too few rounds for games/courts; a pair never both free.
- Lower bound = max(ceil(games / min(courts, n/2)), games per team).

## 7. Test instance
`tests/round-robin.json`: 6 teams, 2 courts, team A out rounds 1-4, up to 12 rounds. Optimum **9 rounds**. SOURCE: hand-checked - A needs 5 different rounds from round 5 on, so 8 is impossible; an independent depth-first search in plain Python proved 8 infeasible and found a valid 9-round schedule. Illustrative pádel framing.

## 8. Scale
Measured on Mario's PC Linux VM, NOT Render (8 workers), all proven optimal: 8 teams/4 courts 0.0 s; 12/6 with home balance 0.2 s; 16/5 0.4 s; 20/10 with home balance 2.7 s; 24/8 10.5 s; 30/15 10.4 s. Fine for any club league.

## 9. Infeasibility
Too few rounds for the courts, or a team unavailable too often. No elastic mode: report the bound and how many rounds or courts are needed (rerun with more rounds). If a team is out too much, say it can't play everyone.

## 10. Report
- Round-by-round fixtures (court count, byes), rounds used vs the lower bound ("can't be shorter because...").
- Per team: games, byes, home count if balanced.

## 11. Variants
- Breaks (two home games in a row): minimise consecutive home/away (harder; add break booleans).
- Named courts/times with preferences: index g by court and add costs.
- Carry-over / fairness of byes: limit byes per team per stretch.
- Swiss / UEFA Champions League league-phase style (each team plays only k opponents, pots, 4 home/4 away): replace "every pair" with "exactly k games per team" plus pot rules; computer rankings (Markov chain) can then rank teams with unequal schedules - not in template.
