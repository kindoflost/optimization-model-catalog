# Class / exam timetabling (MILP)

## 1. Id / family / solver / redirect
- Id: `timetabling`  Family: assignment with conflicts (event x slot x room)  Solver: HiGHS MILP
- Hosted-tool redirect: none (24/7 staff rosters: Shift Scheduler)

## 2. Recognition cues
- "Fit our exams into the fewest sessions; rooms hold 40 and 25; no student group twice."
- "Weekly timetable for a small school: each class needs 4 maths lessons, teachers can't be in two rooms."
- "Schedule course sessions/workshops/meetings into slots and rooms; Mr C can't do Monday morning."
- "Put training sessions into time slots respecting who attends what, prefer mornings."
- Situation card `situations/school-timetable.md`: small-school class/exam timetable (idea 32).
Looks like but isn't:
- Only clashes matter (no rooms, no preferences), fewest slots: `graph-coloring` (faster, simpler).
- Staff to shifts over days with rest rules: Shift Scheduler (hosted) or `shift-pattern-cover`.
- Sports fixtures by round: `round-robin`.
- Tasks with durations and precedences on machines: `job-shop` / `parallel-machines`.
- University-size (thousands of events, curriculum rules): beyond this template - say so.

## 3. Data schema
```json
{"slots": ["Mon-AM","Mon-PM"],
 "rooms": [{"name": "Hall", "capacity": 40}],
 "events": [{"name": "Math", "groups": ["Y10","MrA"], "size": 38, "count": 1}],
 "unavailable": {"MrC": ["Mon-AM"], "Math": ["Mon-PM"]},
 "objective": "min_slots", "slot_cost": {"Mon-AM": 0, "Mon-PM": 1},
 "elastic": false, "options": {"time_limit": 30}}
```
- `groups` = everyone attending (teacher, class, student group); two events sharing a group clash.
- `size` required when rooms have capacities. `count` = how many lessons of this event (copies go in different slots).
- `unavailable`: by group or event name, list of slots.
- `objective`: `min_slots` (compact exam period), `min_cost` (with `slot_cost` per slot or per event per slot; missing = 0, recorded), `feasible`. Default: min_cost if slot_cost given, else min_slots (recorded, affects answer).
- No rooms -> rooms unlimited (recorded, affects answer).

## 4. Formulation
- x_esr binary for allowed (event copy, slot, room): slot not blocked, room big enough.
- event[e]: sum_sr x_esr = 1 (+ unscheduled_e elastic).
- room[s,r]: sum_e x_esr <= 1.
- clash[g,s]: sum over events of group g, rooms x_esr <= 1 (also copies of one event).
- min_slots: x_esr <= used_s, min sum used_s. min_cost: min sum c_es x_esr.

## 5. Template
`templates/timetabling.py`, `solve(data)`. Solution: `placement` {event: {slot, room}}, `by_slot`, `slots_used`, `unscheduled`. Objective = slots used / total slot cost / 0 (elastic penalty excluded). `binding` = full room-slots and group-slots. No duals (MILP).

## 6. Pre-solve checks
- Error: missing slots/events, repeated names, size missing with room capacities, bad count, unavailable naming unknown slots, min_cost without slot_cost.
- Infeasible (named) when an event has no allowed slot and room.
- Records: objective default, rooms unlimited, events with no groups, missing slot costs = 0.

## 7. Test instance
- `tests/timetabling.json`: 7 exams, 6 slots, rooms 40/25, three year groups + three teachers, MrC out Mon-AM, min_slots. Optimum **4 slots**. SOURCE: hand-checked - lower bound ceil(7 exams / 2 rooms) = 4, and brute force in plain Python over all 4 to the power 7 = 16,384 choices on 4 slots finds a valid timetable.
- `tests/timetabling-cost.json`: same exams on 4 slots costing 0/1/2/3, min_cost. Optimum **9**. SOURCE: brute force over all 4 to the power 7 = 16,384 slot choices in plain Python (room fit checked largest-to-largest).
Illustrative school data.

## 8. Scale
Measured on Mario's PC Linux VM, NOT Render: 80 events x 30 slots x 6 rooms: min_slots 2.7 s, feasible 0.9 s; 150 events x 40 slots x 8 rooms: min_slots 15.4 s, feasible 3.1 s (all proven). Expect a few hundred events for a small school; min_slots is the slow objective.

## 9. Infeasibility
Causes: a class/teacher with more events than free slots, too few rooms in a slot, an exam bigger than every room, unavailability. Rerun with `elastic: true`: the fewest events left out (each costs 1000 x (slots + largest cost)), listed in `unscheduled`. Report which group is overloaded.

## 10. Report
- Grid: slot x room with events; per group (class/teacher) their timetable; slots used or cost.
- Name any event left out (elastic) and the group that blocked it.
- `time_limit`: valid timetable, not proven best.

## 11. Variants
- Max lessons per day per class: sum over that day's slots <= k.
- Lessons of one subject on different days: count copies per day <= 1.
- Double periods: event occupies slot s and s+1 (pair variables).
- Teacher gaps/idle periods: soft penalty (harder MILP).
- Spread exams for a student group (not consecutive): penalty on adjacent slots.
