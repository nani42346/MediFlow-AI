---
policy_id: POL-CLEAN
policy_name: Bed Cleaning and Turnaround Policy
version: '2.0'
approval_status: Approved
effective_date: '2026-01-01'
expiry_date: '2027-01-31'
department: Housekeeping and all inpatient units
policy_owner: Head of Facilities
parameters:
  standard_turnaround_minutes: 120
  terminal_turnaround_minutes: 240
  start_target_minutes: 30
---

# Bed Cleaning and Turnaround Policy

> Synthetic demonstration policy. Not clinical or regulatory guidance.

| Field | Value |
| --- | --- |
| Policy ID | POL-CLEAN |
| Version | 2.0 |
| Approval status | Approved |
| Effective date | 2026-01-01 |
| Expiry / review date | 2027-01-31 |
| Applicable department | Housekeeping and all inpatient units |
| Policy owner | Head of Facilities |

## Objective

Return vacated beds to use safely and quickly.

## Rules

1. Cleaning should start within 30 minutes of the bed becoming vacant.
2. The target turnaround is 120 minutes for a standard clean and 240 minutes for a terminal clean, measured from the time the bed is vacated.
3. When emergency patients are boarding, beds in the units they are waiting for are cleaned first.
4. A bed is released only when the cleaning record is marked Completed.

## Operational Constraints

- Cleaning steps may not be skipped to save time.
- A bed with an open maintenance fault is repaired before it is released.

## Escalation Conditions

- A bed that passes its turnaround target is escalated to the housekeeping supervisor.
- Five or more beds past target are escalated to the Head of Facilities.

## Examples

- A General Medicine bed was vacated three hours ago and cleaning has not started while two patients are boarding for that unit: move it to the front of the queue.
