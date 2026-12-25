---
policy_id: POL-TRANSFER
policy_name: Patient Transfer Policy
version: '2.1'
approval_status: Approved
effective_date: '2026-07-01'
expiry_date: '2027-07-01'
department: All inpatient units
policy_owner: Director of Patient Flow
parameters:
  max_transfers_per_stay: 3
  overnight_cutoff_hour: 22
---

# Patient Transfer Policy

> Synthetic demonstration policy. Not clinical or regulatory guidance.

| Field | Value |
| --- | --- |
| Policy ID | POL-TRANSFER |
| Version | 2.1 |
| Approval status | Approved |
| Effective date | 2026-07-01 |
| Expiry / review date | 2027-07-01 |
| Applicable department | All inpatient units |
| Policy owner | Director of Patient Flow |

## Objective

Set out when patients may be moved between units or hospitals.

## Rules

1. A transfer needs clinical agreement from the sending and receiving teams.
2. The receiving bed must be ready before the patient leaves.
3. Non-urgent transfers may not take place after 22:00.
4. Step-down from intensive care takes priority over other ward transfers.

## Operational Constraints

- Software may suggest a review of a transfer but may not order one.

## Escalation Conditions

- An intensive care step-down that waits more than 6 hours is escalated to the bed manager.

## Examples

- An intensive care patient is cleared for a ward bed: place the request ahead of routine transfers.
