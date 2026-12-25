---
policy_id: POL-DISCH
policy_name: Discharge Planning Policy
version: '2.2'
approval_status: Approved
effective_date: '2026-02-01'
expiry_date: '2027-02-01'
department: All inpatient units
policy_owner: Head of Patient Services
parameters:
  delay_threshold_hours: 1
  escalation_delay_hours: 6
  review_interval_hours: 4
---

# Discharge Planning Policy

> Synthetic demonstration policy. Not clinical or regulatory guidance.

| Field | Value |
| --- | --- |
| Policy ID | POL-DISCH |
| Version | 2.2 |
| Approval status | Approved |
| Effective date | 2026-02-01 |
| Expiry / review date | 2027-02-01 |
| Applicable department | All inpatient units |
| Policy owner | Head of Patient Services |

## Objective

Help patients who have been cleared for discharge leave without avoidable waiting, so their beds can be used again.

## Rules

1. Every inpatient has an expected discharge time that is reviewed daily.
2. A discharge is delayed when the patient is still in the bed more than 1 hour after the expected discharge time.
3. Each delay must have one recorded reason and one pending task with an owner.
4. Transport and take-home medication should be arranged the day before discharge.
5. During surge, delayed discharges are reviewed every 4 hours.

## Operational Constraints

- Operations staff may chase pending tasks but may not decide that a patient is fit for discharge.
- A patient may not be moved out of a bed until the discharging clinician has confirmed the discharge.

## Escalation Conditions

- A discharge delayed by more than 6 hours is escalated to the unit manager.
- Five or more delayed discharges in one unit are escalated to the Head of Patient Services.

## Examples

- A patient expected to leave at 11:00 is still waiting for transport at 15:00: record a delay of 4 hours and assign the transport booking.
