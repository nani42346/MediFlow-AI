---
policy_id: POL-TRANSFER
policy_name: Patient Transfer Policy
version: '2.0'
approval_status: Approved
effective_date: '2026-01-01'
expiry_date: '2027-01-01'
department: All inpatient units
policy_owner: Director of Patient Flow
parameters:
  max_transfers_per_stay: 3
  overnight_cutoff_hour: 20
---

# Patient Transfer Policy

> Synthetic demonstration policy. Not clinical or regulatory guidance. Demonstration conflict: this version is still marked Approved and in date alongside version 2.1.

| Field | Value |
| --- | --- |
| Policy ID | POL-TRANSFER |
| Version | 2.0 |
| Approval status | Approved |
| Effective date | 2026-01-01 |
| Expiry / review date | 2027-01-01 |
| Applicable department | All inpatient units |
| Policy owner | Director of Patient Flow |

## Objective

Set out when patients may be moved between units or hospitals.

## Rules

1. A transfer needs clinical agreement from the sending and receiving teams.
2. Non-urgent transfers may not take place after 20:00.

## Operational Constraints

- Software may suggest a review of a transfer but may not order one.

## Escalation Conditions

- Transfers after 20:00 are escalated to the duty operations manager.

## Examples

- A routine transfer is requested at 21:00: wait until morning.
