---
policy_id: POL-THEATRE
policy_name: Theatre Scheduling Policy
version: '1.2'
approval_status: Approved
effective_date: '2026-03-15'
expiry_date: '2027-03-15'
department: Operating theatres
policy_owner: Theatre Coordinator
parameters:
  turnaround_minutes: 20
  icu_confirm_hours: 24
---

# Theatre Scheduling Policy

> Synthetic demonstration policy. Not clinical or regulatory guidance.

| Field | Value |
| --- | --- |
| Policy ID | POL-THEATRE |
| Version | 1.2 |
| Approval status | Approved |
| Effective date | 2026-03-15 |
| Expiry / review date | 2027-03-15 |
| Applicable department | Operating theatres |
| Policy owner | Theatre Coordinator |

## Objective

Keep theatre lists free of conflicts and matched to bed capacity after surgery.

## Rules

1. Two cases may not overlap in the same theatre, and 20 minutes must be left between cases.
2. A case that needs intensive care afterwards must have an intensive care bed confirmed 24 hours before surgery.
3. When expected demand is higher than the beds available after surgery, the coordinator reviews the order of non-urgent cases with the responsible consultants.
4. Only the theatre coordinator and the responsible consultant can postpone a case.

## Operational Constraints

- Decision-support tools may flag conflicts but may not cancel or move surgery.

## Escalation Conditions

- Any overlap in the next 48 hours is escalated to the theatre coordinator the same day.

## Examples

- Two cases are booked in one theatre from 09:00 and 09:30: flag a conflict and ask the coordinator to re-plan one of them.
