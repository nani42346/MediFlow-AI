---
policy_id: POL-BED
policy_name: Bed Management Policy
version: '3.0'
approval_status: Approved
effective_date: '2026-03-01'
expiry_date: '2027-03-01'
department: All inpatient units
policy_owner: Director of Patient Flow
parameters:
  target_occupancy_pct: 85
  high_occupancy_pct: 90
  critical_occupancy_pct: 95
---

# Bed Management Policy

> Synthetic demonstration policy. Not clinical or regulatory guidance.

| Field | Value |
| --- | --- |
| Policy ID | POL-BED |
| Version | 3.0 |
| Approval status | Approved |
| Effective date | 2026-03-01 |
| Expiry / review date | 2027-03-01 |
| Applicable department | All inpatient units |
| Policy owner | Director of Patient Flow |

## Objective

Make sure every admission is placed in a bed that is physically vacant and operationally ready, and that capacity is reported in the same way by every unit.

## Rules

1. A bed is physically vacant when no patient is occupying it. A bed is ready for admission only when it is vacant, cleaned, free of maintenance faults, released from isolation hold and not reserved.
2. Only ready beds may be offered to the emergency department. A vacant bed that is awaiting cleaning, under maintenance, on isolation hold or reserved must be reported as blocked, together with the reason.
3. Occupancy is occupied beds divided by operational beds. Beds under maintenance are not operational beds.
4. The target occupancy is 85 percent. Occupancy of 90 percent or more is high and 95 percent or more is critical.
5. Emergency patients waiting for a bed are matched by required unit type first and by length of boarding second.
6. If the bed status log and the cleaning record disagree, the bed must be treated as not ready until a bed manager checks it.

## Operational Constraints

- A bed may not be offered while its cleaning record is open.
- Elective reservations may be released only with theatre coordinator agreement.
- A patient may be placed outside the requested unit only under the Patient Transfer Policy.

## Escalation Conditions

- Any unit at or above 95 percent occupancy is escalated to the duty operations manager.
- Three or more blocked beds in one unit while patients are boarding is escalated to the bed manager.

## Examples

- Six beds are vacant in General Medicine but five await cleaning: report six vacant, one ready and five blocked.
- A bed shows Available but cleaning is still in progress: treat it as not ready.
