---
policy_id: POL-ESC
policy_name: Operational Escalation Policy
version: '2.0'
approval_status: Approved
effective_date: '2026-05-01'
expiry_date: '2027-05-01'
department: Hospital-wide
policy_owner: Chief Operating Officer
parameters:
  boarding_alert_hours: 4
  boarding_critical_hours: 8
  boarders_alert_count: 8
---

# Operational Escalation Policy

> Synthetic demonstration policy. Not clinical or regulatory guidance.

| Field | Value |
| --- | --- |
| Policy ID | POL-ESC |
| Version | 2.0 |
| Approval status | Approved |
| Effective date | 2026-05-01 |
| Expiry / review date | 2027-05-01 |
| Applicable department | Hospital-wide |
| Policy owner | Chief Operating Officer |

## Objective

Make sure operational problems reach the right person in time.

## Rules

1. Emergency department boarding of more than 4 hours is escalated to the bed manager.
2. Boarding of more than 8 hours is escalated to the duty operations manager.
3. Eight or more patients boarding at once is escalated to the duty operations manager whatever the individual waits are.
4. Every escalation records the evidence, the owner and the time.
5. Recommendations from decision-support software need human approval before action.

## Operational Constraints

- Escalation does not replace clinical judgement. Clinical concerns go to the responsible clinician immediately.

## Escalation Conditions

- An escalation with no response within 60 minutes moves to the next level.

## Examples

- A patient has been boarding for five hours: notify the bed manager.
- Ten patients are boarding for two hours each: notify the duty operations manager.
