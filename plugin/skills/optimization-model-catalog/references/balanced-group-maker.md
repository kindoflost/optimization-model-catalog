# Balanced Group Maker (redirect card, no template)

## 1. Id / family / solver / redirect
- Id: `balanced-group-maker`  Family: balanced partitioning of people into groups  Solver: hosted
- Hosted tool: Balanced Group Maker - https://group-maker.kindoflost.com (also an MCP server: `make_groups`)

## 2. Recognition cues
- "Split 60 students into 10 teams, each with the same mix of boys/girls and grades."
- "Make balanced teams for the tournament by skill level."
- "Breakout groups that mix departments; Ana and Luis must be together, these two apart."
Looks like but isn't:
- Seat people at tables to put friends together (affinity scores): `seating`.
- One person per job with a cost per pair: `assignment`.
- Random draw, tournament bracket, round-robin, shift roster, routing: not this tool (`round-robin`, `shift-scheduler`, `fleet-route-optimizer`).

## 3. Data to collect
- List of people with their categories (e.g. gender, department) and numbers (e.g. skill rating, age).
- Number of groups or group size.
- Must-be-together and must-be-apart pairs, if any.

## 4. Report
Groups with their members, and how each group's mix compares with the overall mix.
