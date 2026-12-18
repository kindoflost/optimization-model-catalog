# Boundary: how many servers / cashiers / agents for a waiting-time target

## 1. Id / engines / redirect
- Id: `queue-sizing-boundary`  Engines: none for the waiting-time part; staffing after it: `shift-pattern-cover`  Hosted-tool redirect: Shift Scheduler - https://staff-scheduling.kindoflost.com/shift-schedule (named roster once the counts per hour are known)

## 2. In their words
- "How many agents so 80% of calls are answered in 20 seconds?"
- "How many cashiers on Saturday so the line is under 5 minutes?"
- "How many beds / docks / tellers do we need?"
- "Customers walk out if they wait too long."
Looks like but isn't:
- Known staff needed per day/hour, choose shifts: `shift-pattern-cover` / `small-team-days-off`.
- Named people on shifts: Shift Scheduler (hosted).

## 3. Why this is not a linear/integer model
- Waiting time depends on random arrivals and service times; it rises nonlinearly (sharply) as servers get busy.
- The target is a probability or an average over randomness, not a linear constraint on counts.

## 4. What to use instead
- Erlang C (M/M/c) per interval: arrival rate, average handling time, target -> smallest number of agents; add shrinkage (breaks, absences) as the person's own factor.
- Erlang A when callers abandon; Erlang B when blocked calls are lost (no queue).
- Discrete-event simulation for non-random-looking arrivals, priorities, several skills, or time-varying service.
- Square-root staffing rule (offered load + betasqrt load) as a quick check; an approximation, say so.

## 5. Part that IS in the catalog
- Feed the Erlang/simulation result (agents needed per hour or per day) as `demand` into `shift-pattern-cover` (periods = hours, `days_on` = shift length, or listed `patterns`) to get the fewest/cheapest people on shift patterns.
- Then put names on it with the Shift Scheduler (hosted).
- Never invent arrival rates or handling times; collect them from the person's data.
