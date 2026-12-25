---
policy_id: POL-SURGE
policy_name: Surge Management Policy
version: '1.0'
approval_status: Superseded
effective_date: '2024-05-01'
expiry_date: '2026-05-31'
department: Hospital-wide
policy_owner: Chief Operating Officer
parameters:
  level1_occupancy_pct: 95
  level2_occupancy_pct: 100
  level1_boarders: 15
  level2_boarders: 25
  planning_horizon_hours: 12
---

# Surge Management Policy

> Synthetic demonstration policy. Not clinical or regulatory guidance. Superseded by version 2.0 on 2026-06-01.

| Field | Value |
| --- | --- |
| Policy ID | POL-SURGE |
| Version | 1.0 |
| Approval status | Superseded |
| Effective date | 2024-05-01 |
| Expiry / review date | 2026-05-31 |
| Applicable department | Hospital-wide |
| Policy owner | Chief Operating Officer |

## Objective

Describe the hospital response to surge demand.

## Rules

1. Surge Level 1 applies when inpatient occupancy reaches 95 percent or fifteen or more emergency patients are boarding.
2. Surge Level 2 applies when occupancy reaches 100 percent.
3. At Level 1, notify the bed manager and review discharges once per day.
4. At Level 2, cancel elective admissions for the day.

## Operational Constraints

- Forecasts cover the next 12 hours.

## Escalation Conditions

- Level 2 is escalated to the Chief Operating Officer within 2 hours.

## Examples

- Occupancy is 96 percent: declare Level 1.
