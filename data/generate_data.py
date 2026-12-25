"""Generate the 14 interconnected synthetic hospital datasets (data/raw/*.csv).

How it works: instead of filling columns with random values, this script plays out
~80 days of hospital activity (arrive -> wait -> get a bed -> discharge -> clean -> reuse).
Bed status, ED boarding, census, ADT events and discharge plans are all read from that
one timeline, so they agree with each other.

Usage:
    python data/generate_data.py                       # reproducible default snapshot
    python data/generate_data.py --as-of "2027-01-10 18:00" --seed 7

ALL DATA IS SYNTHETIC. No real patients or staff are represented.
"""
from __future__ import annotations

import argparse
import heapq
import itertools
import json
import math
from collections import defaultdict, deque
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

RAW_DIR = Path(__file__).resolve().parent / "raw"
DEFAULT_AS_OF = "2026-12-24 18:00"
DEFAULT_SEED = 42
HISTORY_DAYS = 60      # days of history written to the CSVs
WARMUP_DAYS = 20       # extra days simulated first so wards start realistically full
STATUS_DAYS = 14       # days of bed-status / cleaning detail kept

HOSPITALS = {"H01": "Aarogya General Hospital", "H02": "Aarogya Lakeside Hospital"}

# unit_id, hospital, name, ward type, bed type, beds, target occupancy, stay (h), elective share, patients per nurse
UNITS = [
    ("H01-ED", "H01", "Emergency Department", "Emergency", "ED Bay", 26, 0, 0, 0, 4),
    ("H01-ICU", "H01", "Intensive Care Unit", "Critical Care", "ICU", 16, .88, 92, .20, 2),
    ("H01-GMA", "H01", "General Medicine A", "General Ward", "General", 30, .93, 104, 0, 6),
    ("H01-GMB", "H01", "General Medicine B", "General Ward", "General", 28, .92, 104, 0, 6),
    ("H01-CAR", "H01", "Cardiology", "General Ward", "Telemetry", 18, .86, 84, .10, 5),
    ("H01-SUR", "H01", "Surgical Ward", "Surgical Ward", "Surgical", 28, .76, 72, .60, 5),
    ("H01-ORT", "H01", "Orthopaedics", "Surgical Ward", "Surgical", 20, .74, 96, .60, 5),
    ("H01-ISO", "H01", "Isolation Unit", "Isolation", "Isolation", 12, .72, 110, 0, 4),
    ("H02-ED", "H02", "Emergency Department", "Emergency", "ED Bay", 12, 0, 0, 0, 4),
    ("H02-ICU", "H02", "Intensive Care Unit", "Critical Care", "ICU", 8, .78, 88, .20, 2),
    ("H02-GEN", "H02", "General Medicine", "General Ward", "General", 26, .85, 100, 0, 6),
    ("H02-SUR", "H02", "Surgical Ward", "Surgical Ward", "Surgical", 18, .72, 72, .60, 5),
]
U = {u[0]: dict(zip("id hosp name ward bed_type beds occ los elective ratio".split(), u)) for u in UNITS}
INPATIENT = [u for u in U if not u.endswith("-ED")]
SISTER = {"H01-GMA": ["H01-GMB"], "H01-GMB": ["H01-GMA"], "H01-SUR": ["H01-ORT"], "H01-ORT": ["H01-SUR"]}   # wards that cover for each other
MAX_QUEUE = 7          # above this the ambulance service diverts new patients
STEP_DOWN = {"H01-ICU": ["H01-GMA", "H01-GMB", "H01-SUR"], "H02-ICU": ["H02-GEN", "H02-SUR"]}

DELAY_REASONS = [("Awaiting transport", "Book patient transport"), ("Medication not ready", "Dispense take-home medication"),
                 ("Awaiting specialist review", "Complete consultant review"), ("Home care package pending", "Confirm community care start date"),
                 ("Discharge paperwork incomplete", "Complete discharge summary"), ("Family not available", "Confirm collection time with family")]
DELAY_WEIGHTS = [.22, .20, .20, .14, .16, .08]
MAINT_REASONS = ["Bed frame fault", "Oxygen outlet repair", "Nurse-call system fault", "Plumbing repair", "Electrical safety check"]
FIRST = "Aarav Priya Rohan Meera Kiran Ananya Vikram Divya Arjun Sneha Rahul Kavya Nikhil Pooja Sanjay Lakshmi Daniel Grace Omar Fatima Joseph Maria Ibrahim Leela Thomas Nisha Samuel Asha Farhan Ritu".split()
LAST = "Rao Sharma Nair Iyer Reddy Menon Das Kapoor Fernandes Khan Mathew Pillai Joshi Bose Varma Thomas Naidu Shetty Gill Mehta Dsouza Kulkarni Sethi Chandra Ali George Bhat Prasad Saxena Roy".split()
SHIFTS = [("Morning", 7), ("Evening", 15), ("Night", 23)]   # 8 hours each


class HospitalSimulation:
    """Event-driven model of inpatient beds and the emergency department."""

    def __init__(self, as_of: datetime, seed: int):
        self.as_of, self.rng = as_of, np.random.default_rng(seed)
        self.start = (as_of - timedelta(days=HISTORY_DAYS + WARMUP_DAYS)).replace(hour=0, minute=0)
        self.free = {u: deque(f"{u}-B{i:02d}" for i in range(1, U[u]["beds"] + 1)) for u in INPATIENT}
        self.queue = {u: deque() for u in INPATIENT}
        self.heap, self.tick = [], itertools.count()
        self.adm_no, self.pat_no = itertools.count(1), itertools.count(1)
        self.segments, self.status, self.cleaning, self.maintenance = [], [], [], []
        self.adt, self.plans, self.visits, self.electives = [], [], [], []

    def push(self, when, kind, data):
        heapq.heappush(self.heap, (when, next(self.tick), kind, data))

    def new_patient(self):
        return f"SYN-P{next(self.pat_no):06d}"

    def hours(self, h):
        return timedelta(minutes=round(float(h) * 60))

    # ---- arrivals ---------------------------------------------------------
    def schedule_arrivals(self):
        rng = self.rng
        hour_weights = np.array([2, 1.5, 1, 1, 1, 1.5, 2, 3, 5, 6, 7, 7, 6.5, 6, 6, 6, 6, 6.5, 6.5, 6, 5, 4, 3, 2.5])
        hour_weights /= hour_weights.sum()
        days = (self.as_of - self.start).days + 1
        for d in range(days):
            day = self.start + timedelta(days=d)
            hours_ago = (self.as_of - day).total_seconds() / 3600
            for uid in INPATIENT:
                u = U[uid]
                rate = u["occ"] * u["beds"] * 24 / (u["los"] + 13)   # +13h: discharge rounding, delays and cleaning
                if uid in ("H01-GMA", "H01-GMB", "H01-SUR", "H02-GEN"):
                    rate *= .93                                   # leave room for ICU step-downs
                surge = 1.5 if (hours_ago < 44 and u["hosp"] == "H01") else 1.0
                for _ in range(rng.poisson(rate * (1 - u["elective"]) * surge)):
                    t = day + self.hours(rng.choice(24, p=hour_weights) + rng.random())
                    self.ed_visit(u["hosp"], t, admit_to=uid)
                if u["elective"] and day.weekday() < 6:
                    for _ in range(rng.poisson(rate * u["elective"] * 7 / 6)):
                        self.push(day + self.hours(6.5 + 2 * rng.random()), "request",
                                  {"unit": uid, "patient": self.new_patient(), "source": "Elective"})
            for hosp, rate in (("H01", 62), ("H02", 27)):
                for _ in range(rng.poisson(rate * (1.15 if hours_ago < 44 else 1))):
                    self.ed_visit(hosp, day + self.hours(rng.choice(24, p=hour_weights) + rng.random()), None)

    def ed_visit(self, hosp, arrival, admit_to):
        rng = self.rng
        if arrival > self.as_of:
            return
        probs = [.05, .25, .45, .20, .05] if admit_to else [.005, .08, .36, .40, .155]
        triage = int(rng.choice([1, 2, 3, 4, 5], p=probs))
        wait = max(1, rng.gamma(2.2, {1: 1.5, 2: 7, 3: 24, 4: 36, 5: 42}[triage]))
        seen = arrival + timedelta(minutes=round(wait))
        done = seen + self.hours(np.clip(rng.gamma(4, .8 if admit_to else .55), .5, 9))
        visit = {"patient_id": self.new_patient(), "hospital_id": hosp, "arrival_time": arrival, "seen_time": seen,
                 "triage_category": triage, "done": done, "admit_to": admit_to, "boarding_start": None,
                 "boarding_end": None, "wait_duration_minutes": round(wait)}
        if not admit_to:
            left = rng.random() < .03
            visit["disposition"] = "Left Without Being Seen" if left else "Discharged"
        self.visits.append(visit)
        if admit_to:
            self.push(done, "request", {"unit": admit_to, "patient": visit["patient_id"], "source": "ED", "visit": visit})

    # ---- bed logic --------------------------------------------------------
    def log(self, bed, status, when, reason=""):
        self.status.append({"bed_id": bed, "status": status, "status_timestamp": when, "blocked_reason": reason,
                            "cleaning_required": status in ("Cleaning", "Isolation Hold"),
                            "maintenance_required": status == "Maintenance"})

    def request(self, now, req):
        if req["source"] == "ED" and len(self.queue[req["unit"]]) >= MAX_QUEUE:
            req["visit"].update(admit_to=None, disposition="Transferred Out")
            return
        if req.get("visit"):
            req["visit"]["boarding_start"] = now
        if req["source"] == "Transfer":
            self.queue[req["unit"]].appendleft(req)
        else:
            self.queue[req["unit"]].append(req)
        self.match(now, req["unit"])
        for sister in SISTER.get(req["unit"], []):
            self.match(now, sister)

    def match(self, now, uid):
        while self.queue[uid] and self.free[uid]:
            self.admit(now, uid, self.free[uid].popleft(), self.queue[uid].popleft())
        for sister in SISTER.get(uid, []):
            while self.queue[sister] and self.free[uid]:
                self.admit(now, uid, self.free[uid].popleft(), self.queue[sister].popleft())

    def admit(self, now, uid, bed, req):
        rng, u = self.rng, U[uid]
        if req["source"] == "Transfer":
            self.leave_bed(now, req["old"])
            adm = req["adm"]
            self.adt.append((adm, req["patient"], "Transfer", req["old"]["unit"], uid, bed, now))
        else:
            adm = f"ADM-{next(self.adm_no):06d}"
            origin = f"{u['hosp']}-ED" if req["source"] == "ED" else "ELECTIVE"
            self.adt.append((adm, req["patient"], "Admission", origin, uid, bed, now))
            if req["source"] == "ED":
                req["visit"]["boarding_end"] = now
            else:
                self.electives.append((adm, req["patient"], uid, now))
        seg = {"adm": adm, "patient": req["patient"], "unit": uid, "bed": bed, "start": now, "end": None}
        self.segments.append(seg)
        self.log(bed, "Occupied", now)
        stay = float(np.clip(rng.lognormal(math.log(u["los"]) - .18, .6), 14, 500))
        expected = (now + timedelta(hours=stay)).replace(hour=int(rng.integers(9, 17)), minute=int(rng.choice([0, 15, 30, 45])))
        if expected <= now + timedelta(hours=10):
            expected += timedelta(days=1)
        if uid in STEP_DOWN and rng.random() < .65:
            target = str(rng.choice(STEP_DOWN[uid]))
            self.push(expected, "request", {"unit": target, "patient": req["patient"], "source": "Transfer", "old": seg, "adm": adm})
            return
        recent = expected > self.as_of - timedelta(hours=34)
        delayed = rng.random() < (.42 if recent else .22)
        reason, task = DELAY_REASONS[int(rng.choice(len(DELAY_REASONS), p=DELAY_WEIGHTS))] if delayed else ("", "")
        delay = float(np.clip(rng.gamma(2.2, 7 if recent else 5), 2, 60)) if delayed else float(rng.uniform(0, 1.5))
        actual = expected + self.hours(delay)
        self.plans.append({"adm": adm, "patient": req["patient"], "unit": uid, "expected": expected, "actual": actual,
                           "delayed": delayed, "reason": reason, "task": task, "created": now})
        self.push(actual, "discharge", seg)

    def discharge(self, now, seg):
        self.leave_bed(now, seg)
        self.adt.append((seg["adm"], seg["patient"], "Discharge", seg["unit"], "DISCHARGED", seg["bed"], now))

    def leave_bed(self, now, seg):
        """Bed is empty: clean it, sometimes repair it, then return it to the free pool."""
        rng, bed, uid = self.rng, seg["bed"], seg["unit"]
        seg["end"] = now
        isolation = U[uid]["ward"] == "Isolation"
        recent = now > self.as_of - timedelta(hours=14)
        slow = recent and rng.random() < (.62 if U[uid]["hosp"] == "H01" else .3)
        start = now + self.hours(rng.uniform(2, 6) if slow else rng.uniform(.1, .5))
        done = start + self.hours(np.clip(rng.normal(3 if isolation else 1.4, .4), .7, 5) * (1.5 if slow else 1))
        self.log(bed, "Cleaning", now, "Terminal clean pending" if isolation else "Awaiting cleaning")
        self.cleaning.append({"bed_id": bed, "requested": now, "start": start, "done": done,
                              "isolation_status": "Terminal clean" if isolation else "Standard clean"})
        ready = done
        if isolation and rng.random() < .3:
            self.log(bed, "Isolation Hold", done, "Awaiting infection-control clearance")
            ready = done + self.hours(rng.uniform(5, 22))
        elif rng.random() < (.09 if now > self.as_of - timedelta(days=3) else .02):
            reason = str(rng.choice(MAINT_REASONS))
            self.log(bed, "Maintenance", done, reason)
            ready = done + self.hours(rng.uniform(20, 90))
            self.maintenance.append((bed, done, ready))
        self.push(ready, "ready", bed)

    def ready(self, now, bed):
        self.log(bed, "Available", now)
        uid = bed.rsplit("-", 1)[0]
        self.free[uid].append(bed)
        self.match(now, uid)

    def run(self):
        for uid in INPATIENT:
            for bed in self.free[uid]:
                self.log(bed, "Available", self.start)
        self.schedule_arrivals()
        while self.heap and self.heap[0][0] <= self.as_of:
            now, _, kind, data = heapq.heappop(self.heap)
            getattr(self, kind)(now, data)
        self.segments_open = {s["bed"]: s for s in self.segments if s["end"] is None}


# --------------------------------------------------------------------------
# Turning the timeline into the 14 tables
# --------------------------------------------------------------------------
def build_beds(rng):
    rows = []
    for u in U.values():
        for i in range(1, u["beds"] + 1):
            iso = u["ward"] == "Isolation" or (u["ward"] != "Emergency" and i % 7 == 0)
            rows.append({"bed_id": f"{u['id']}-B{i:02d}", "hospital_id": u["hosp"], "hospital_name": HOSPITALS[u["hosp"]],
                         "unit_id": u["id"], "unit_name": u["name"], "ward_type": u["ward"], "bed_type": u["bed_type"],
                         "operational_status": "Operational", "isolation_capable": iso})
    return pd.DataFrame(rows)


def build_ed(sim):
    """Final dispositions at the snapshot time, plus who is occupying each ED bay."""
    as_of, rows = sim.as_of, []
    for n, v in enumerate(sorted(sim.visits, key=lambda v: v["arrival_time"]), 1):
        if v["arrival_time"] < as_of - timedelta(days=HISTORY_DAYS):
            continue
        if v["seen_time"] > as_of:
            disp = "Waiting"
        elif v["done"] > as_of:
            disp = "In Treatment"
        elif v["admit_to"]:
            disp = "Admitted" if v["boarding_end"] else "Boarding"
        else:
            disp = v["disposition"]
        in_dept = disp in ("Waiting", "In Treatment", "Boarding")
        wait = v["wait_duration_minutes"] if disp != "Waiting" else int((as_of - v["arrival_time"]).total_seconds() // 60)
        rows.append({"ed_visit_id": f"EDV-{n:06d}", "patient_id": v["patient_id"], "hospital_id": v["hospital_id"],
                     "arrival_time": v["arrival_time"], "triage_category": v["triage_category"], "disposition": disp,
                     "target_unit": v["admit_to"] if disp in ("Boarding", "Admitted") else None,
                     "boarding_start": v["boarding_start"], "boarding_end": v["boarding_end"],
                     "departure_time": None if in_dept else (v["boarding_end"] or v["done"]), "wait_duration_minutes": wait})
    return pd.DataFrame(rows)


def build_bed_status(sim, ed, rng):
    as_of = sim.as_of
    df = pd.DataFrame(sim.status)
    df = df[df.status_timestamp <= as_of].sort_values("status_timestamp", kind="stable")
    keep_from = as_of - timedelta(days=STATUS_DAYS)
    # Keep the detail window plus the last entry before it, so every bed has a known starting state.
    baseline = df[df.status_timestamp < keep_from].groupby("bed_id").tail(1).index
    df = df[(df.status_timestamp >= keep_from) | df.index.isin(baseline)]
    # A few free surgical beds are held for tomorrow's theatre list.
    current = df.groupby("bed_id").tail(1)
    free_surg = current[(current.status == "Available") & current.bed_id.str.contains("SUR|ORT")].bed_id.tolist()
    extra = [{"bed_id": b, "status": "Reserved", "status_timestamp": as_of - timedelta(hours=2, minutes=7 * i),
              "blocked_reason": "Held for elective surgery", "cleaning_required": False, "maintenance_required": False}
             for i, b in enumerate(free_surg[:4])]
    # ED bays: fill with the patients currently in the department.
    for uid in ("H01-ED", "H02-ED"):
        here = ed[(ed.hospital_id == uid[:3]) & ed.disposition.isin(["In Treatment", "Boarding"])].sort_values("arrival_time")
        bays = [f"{uid}-B{i:02d}" for i in range(1, U[uid]["beds"] + 1)]
        patients = here.arrival_time.tolist()[: len(bays) - 2]
        for i, bay in enumerate(bays):
            if i < len(patients):
                s, t, r = "Occupied", patients[i] + timedelta(minutes=5), ""
            elif i == len(bays) - 1:
                s, t, r = "Maintenance", as_of - timedelta(hours=9), "Electrical safety check"
            elif i == len(bays) - 2:
                s, t, r = "Cleaning", as_of - timedelta(minutes=35), "Awaiting cleaning"
            else:
                s, t, r = "Available", as_of - timedelta(minutes=int(rng.integers(20, 240))), ""
            extra.append({"bed_id": bay, "status": s, "status_timestamp": min(t, as_of), "blocked_reason": r,
                          "cleaning_required": s == "Cleaning", "maintenance_required": s == "Maintenance"})
    df = pd.concat([df, pd.DataFrame(extra)], ignore_index=True).sort_values("status_timestamp", kind="stable")
    df.insert(0, "status_id", [f"BST-{i:06d}" for i in range(1, len(df) + 1)])
    return df.reset_index(drop=True)


def build_cleaning(sim, status, rng):
    as_of, rows = sim.as_of, []
    for c in sim.cleaning:
        if c["requested"] < as_of - timedelta(days=STATUS_DAYS) or c["requested"] > as_of:
            continue
        state = "Completed" if c["done"] <= as_of else "In Progress" if c["start"] <= as_of else "Pending"
        rows.append({"bed_id": c["bed_id"], "cleaning_status": state, "isolation_status": c["isolation_status"],
                     "cleaning_requested": c["requested"], "cleaning_start": c["start"] if state != "Pending" else None,
                     "cleaning_completed": c["done"] if state == "Completed" else None, "estimated_ready_time": c["done"]})
    for uid in ("H01-ED", "H02-ED"):
        rows.append({"bed_id": f"{uid}-B{U[uid]['beds'] - 1:02d}", "cleaning_status": "In Progress", "isolation_status": "Standard clean",
                     "cleaning_requested": as_of - timedelta(minutes=35), "cleaning_start": as_of - timedelta(minutes=20),
                     "cleaning_completed": None, "estimated_ready_time": as_of + timedelta(minutes=25)})
    # Data-quality scenario: status log says Available but the cleaning record is still open.
    current = status.groupby("bed_id").tail(1)
    conflicts = current[(current.status == "Available") & ~current.bed_id.str.contains("-ED-")].bed_id.tolist()
    for bed in list(rng.permutation(conflicts))[:2]:
        rows.append({"bed_id": bed, "cleaning_status": "In Progress", "isolation_status": "Standard clean",
                     "cleaning_requested": as_of - timedelta(hours=3), "cleaning_start": as_of - timedelta(hours=2),
                     "cleaning_completed": None, "estimated_ready_time": as_of + timedelta(minutes=50)})
    df = pd.DataFrame(rows).sort_values("cleaning_requested", kind="stable").reset_index(drop=True)
    df.insert(0, "cleaning_id", [f"CLN-{i:06d}" for i in range(1, len(df) + 1)])
    return df


def build_census(sim, ed):
    as_of, rows = sim.as_of, []
    segs, maint = defaultdict(list), defaultdict(list)
    for s in sim.segments:
        segs[s["unit"]].append((s["start"], s["end"] or datetime.max))
    for bed, a, b in sim.maintenance:
        maint[bed.rsplit("-", 1)[0]].append((a, b))
    for d in range(HISTORY_DAYS - 1, -1, -1):
        t = as_of - timedelta(days=d)
        for uid, u in U.items():
            if u["ward"] == "Emergency":
                e = ed[(ed.hospital_id == u["hosp"]) & (ed.arrival_time <= t)]
                here = e[(e.departure_time.isna()) | (e.departure_time > t)]
                seen = here[here.disposition.isin(["In Treatment", "Boarding"])] if d == 0 else here[here.arrival_time + pd.to_timedelta(here.wait_duration_minutes, unit="m") <= t]
                broken = 1
                occ = min(len(seen), u["beds"] - 2)
            else:
                occ = sum(a <= t < b for a, b in segs[uid])
                broken = sum(a <= t < b for a, b in maint[uid])
            total = u["beds"] - broken
            rows.append({"census_id": f"CEN-{len(rows) + 1:06d}", "unit_id": uid, "census_date": t.date(), "occupied_beds": occ,
                         "available_beds": total - occ, "total_operational_beds": total,
                         "occupancy_rate": round(100 * occ / total, 1)})
    return pd.DataFrame(rows)


def build_plans(sim):
    as_of, rows = sim.as_of, []
    for p in sim.plans:
        if p["created"] > as_of or p["actual"] < as_of - timedelta(days=30):
            continue
        if p["actual"] <= as_of:
            status = "Completed"
        elif p["expected"] <= as_of - timedelta(hours=1):
            status = "Delayed"
        elif p["expected"] <= as_of + timedelta(hours=24):
            status = "Planned"
        else:
            status = "In Assessment"
        if status == "Delayed" and not p["reason"]:
            p["reason"], p["task"] = DELAY_REASONS[4]
        late = status in ("Completed", "Delayed") and p["delayed"] or status == "Delayed"
        rows.append({"discharge_plan_id": f"DPL-{len(rows) + 1:06d}", "patient_id": p["patient"], "admission_id": p["adm"],
                     "unit_id": p["unit"], "expected_discharge_date": p["expected"], "discharge_status": status,
                     "delay_reason": p["reason"] if late else None, "pending_task": p["task"] if status == "Delayed" else None,
                     "estimated_discharge_time": p["actual"] if status in ("Completed", "Delayed") else p["expected"]})
    return pd.DataFrame(rows)


def build_surgery(sim, rng):
    as_of, rows = sim.as_of, []
    theatres = {"H01": ["H01-OT1", "H01-OT2", "H01-OT3", "H01-OT4"], "H02": ["H02-OT1", "H02-OT2"]}
    free_from = defaultdict(lambda: datetime.min)
    cats = {"SUR": ["General surgery", "Gastrointestinal", "Vascular", "Urology"], "ORT": ["Joint replacement", "Fracture repair", "Spinal"],
            "ICU": ["Cardiac surgery", "Major vascular"], "CAR": ["Pacemaker implant"]}

    def add(patient, unit, earliest, status=None):
        theatre = min(theatres[unit[:3]], key=lambda t: free_from[t])
        start = max(earliest, free_from[theatre]).replace(second=0, microsecond=0)
        end = start + timedelta(minutes=int(rng.choice([60, 90, 120, 150, 210])))
        free_from[theatre] = end + timedelta(minutes=20)
        if status is None:
            status = "Completed" if end <= as_of else "In Progress" if start <= as_of else "Scheduled"
        rows.append({"theatre_id": theatre, "patient_id": patient, "scheduled_start": start, "scheduled_end": end,
                     "procedure_category": str(rng.choice(cats[unit[4:7]])), "required_unit": unit, "status": status})

    for adm, patient, unit, when in sorted(sim.electives, key=lambda e: e[3]):
        if when >= as_of - timedelta(days=STATUS_DAYS):
            add(patient, unit, when + timedelta(hours=1.5), "Cancelled" if rng.random() < .04 else None)
    for d in range(1, 6):
        day = (as_of + timedelta(days=d)).replace(hour=8, minute=0)
        for unit, n in (("H01-SUR", 5), ("H01-ORT", 3), ("H01-ICU", 2 if d < 3 else 1), ("H02-SUR", 3), ("H02-ICU", d % 2)):
            for _ in range(n):
                add(sim.new_patient(), unit, day)
    # Scheduling-conflict scenario: three cases double-book a theatre in the next 48 hours.
    upcoming = [r for r in rows if r["status"] == "Scheduled" and r["scheduled_start"] < as_of + timedelta(hours=48)]
    for i in rng.choice(len(upcoming), 3, replace=False):
        base = upcoming[int(i)]
        s = base["scheduled_start"] + timedelta(minutes=30)
        rows.append({**base, "patient_id": sim.new_patient(), "scheduled_start": s, "scheduled_end": s + timedelta(minutes=90)})
    df = pd.DataFrame(rows).sort_values("scheduled_start", kind="stable").reset_index(drop=True)
    df.insert(0, "surgery_id", [f"SRG-{i:05d}" for i in range(1, len(df) + 1)])
    return df


def build_staff(rng):
    staff, skills = [], []
    names = [f"{a} {b}" for a in FIRST for b in LAST]
    names = iter(rng.permutation(names))
    primary = {"Emergency": "Emergency Nursing", "Critical Care": "ICU Nursing", "General Ward": "General Nursing",
               "Surgical Ward": "Surgical Nursing", "Isolation": "Isolation Care"}

    def person(designation, uid, rate, skill, level, status="Valid"):
        sid = f"STF-{len(staff) + 1:04d}"
        staff.append({"staff_id": sid, "staff_name": str(next(names)), "designation": designation, "department": U[uid]["name"],
                      "hospital_id": U[uid]["hosp"], "home_unit_id": uid, "employment_status": "Active" if rng.random() > .02 else "On Leave",
                      "employment_type": str(rng.choice(["Full-time", "Part-time", "Contract"], p=[.8, .13, .07])), "hourly_rate": rate})
        add_skill(sid, skill, level, status)
        return sid

    def add_skill(sid, skill, level, status="Valid"):
        skills.append({"skill_id": f"SKL-{len(skills) + 1:05d}", "staff_id": sid, "clinical_skill": skill,
                       "qualification_level": level, "certification_status": status})

    for uid, u in U.items():
        need = math.ceil(u["beds"] * .92 / u["ratio"])
        for i in range(math.ceil(need * 4.2)):
            level = str(rng.choice(["Level 1", "Level 2", "Level 3"], p=[.3, .5, .2]))
            title = "Senior Nurse" if level == "Level 3" else "Registered Nurse"
            rate = {"Level 1": 380, "Level 2": 460, "Level 3": 590}[level] + (90 if u["ward"] == "Critical Care" else 0)
            sid = person(title, uid, rate, primary[u["ward"]], level, str(rng.choice(["Valid", "Expired", "Pending Renewal"], p=[.95, .03, .02])))
            if u["ward"] in ("Emergency", "Surgical Ward") and u["hosp"] == "H01" and i % 8 == 3:
                add_skill(sid, "ICU Nursing", "Level 2")
            if u["ward"] == "Critical Care" and i % 2 == 0:
                add_skill(sid, "Ventilator Management", level)
        for _ in range(3 if u["ward"] in ("Emergency", "Critical Care") else 2):
            person("Doctor", uid, 1450, "Medical Practice", "Level 3")
        for _ in range(4):
            person("Healthcare Assistant", uid, 240, "Patient Support", "Level 1")
    for hosp, gm in (("H01", "H01-GMA"), ("H02", "H02-GEN")):
        for _ in range(8 if hosp == "H01" else 5):
            person("Housekeeping", gm, 200, "Terminal Cleaning", "Level 1")
        for _ in range(3):
            person("Bed Manager", gm, 620, "Patient Flow Coordination", "Level 3")
    return pd.DataFrame(staff), pd.DataFrame(skills)


def build_rosters(as_of, staff, skills, rng):
    """Greedy rota that respects 11h rest and a 48h rolling week."""
    rows, last_end, worked = [], {}, defaultdict(list)
    today = as_of.replace(hour=0, minute=0)

    def assign(sid, uid, start, shift, is_nurse=True):
        end = start + timedelta(hours=8)
        week = sum(8 for t in worked[sid] if t > start - timedelta(days=7)) + 8
        status = "Completed" if end <= as_of else "On Duty" if start <= as_of else "Scheduled"
        if rng.random() < .025:
            status = "Sick Leave"
        else:
            worked[sid].append(start)
            last_end[sid] = end
        rows.append({"staff_id": sid, "unit_id": uid, "shift_date": start.date(), "shift_type": shift, "start_time": start,
                     "end_time": end, "roster_status": status, "is_overtime": week > 40})

    nurses = staff[staff.designation.isin(["Registered Nurse", "Senior Nurse"]) & (staff.employment_status == "Active")]
    by_unit = nurses.groupby("home_unit_id").staff_id.apply(list).to_dict()
    others = staff[~staff.index.isin(nurses.index) & (staff.employment_status == "Active")].reset_index()
    for d in range(-30, 4):
        for s_no, (shift, hour) in enumerate(SHIFTS):
            start = today + timedelta(days=d, hours=hour)
            for uid, u in U.items():
                need = math.ceil(u["beds"] * .92 / u["ratio"])
                ok = [s for s in by_unit[uid] if start - last_end.get(s, datetime.min) >= timedelta(hours=11)
                      and sum(8 for t in worked[s] if t > start - timedelta(days=7)) + 8 <= 48]
                ok.sort(key=lambda s: (len([t for t in worked[s] if t > start - timedelta(days=7)]), rng.random()))
                for sid in ok[:need]:
                    assign(sid, uid, start, shift)
            for i, o in others.iterrows():
                if (i + d) % 7 < 5 and i % 3 == s_no:
                    assign(o.staff_id, o.home_unit_id, start, shift)
    df = pd.DataFrame(rows)
    # Staffing-shortage scenario: sickness and a lapsed certificate on the next shift.
    next_start = next(today + timedelta(days=d, hours=h) for d in (0, 1) for _, h in SHIFTS if today + timedelta(days=d, hours=h) > as_of)
    nurse_ids = set(nurses.staff_id)
    for uid, sick in (("H01-ICU", 2), ("H01-GMA", 1), ("H01-ED", 2), ("H02-GEN", 1)):
        idx = df[(df.unit_id == uid) & (df.start_time == next_start) & (df.roster_status == "Scheduled") & df.staff_id.isin(nurse_ids)].index
        df.loc[idx[:sick], "roster_status"] = "Sick Leave"
        if uid == "H01-ICU":
            lapsed = df.loc[idx[sick], "staff_id"]
            skills.loc[(skills.staff_id == lapsed) & (skills.clinical_skill == "ICU Nursing"), "certification_status"] = "Expired"
    df.insert(0, "roster_id", [f"RST-{i:06d}" for i in range(1, len(df) + 1)])
    return df


def build_budgets(as_of, staff, rng):
    rows = []
    elapsed = as_of.day / pd.Timestamp(as_of).days_in_month
    for uid in U:
        monthly = float((staff[staff.home_unit_id == uid].hourly_rate * 150).sum())
        for back in range(5, -1, -1):
            month = (pd.Timestamp(as_of).to_period("M") - back)
            allocated = round(monthly * 1.05, -3)
            overtime = round(allocated * .06, -3)
            use, ot_use = rng.uniform(.93, 1.02), rng.uniform(.6, 1.05)
            if back == 0:
                use, ot_use = elapsed * rng.uniform(.93, 1.05), elapsed * rng.uniform(.75, 1.1)
                if uid == "H01-ICU":
                    use, ot_use = .985, .965                    # budget-constraint scenario
            rows.append({"budget_id": f"BUD-{len(rows) + 1:04d}", "unit_id": uid, "month": str(month), "allocated_budget": allocated,
                         "spent_budget": round(allocated * use), "overtime_budget": overtime, "overtime_spent": round(overtime * ot_use),
                         "remaining_budget": allocated - round(allocated * use)})
    return pd.DataFrame(rows)


def build_equipment(as_of, rng):
    rows = []
    kit = {"Critical Care": [("Ventilator", 6), ("Patient monitor", 6), ("Infusion pump", 6)], "Emergency": [("Defibrillator", 3), ("Patient monitor", 6), ("Portable X-ray", 1)],
           "General Ward": [("Infusion pump", 5), ("Patient monitor", 3)], "Surgical Ward": [("Infusion pump", 4), ("Patient hoist", 2)], "Isolation": [("Negative-pressure unit", 4), ("Infusion pump", 3)]}
    for uid, u in U.items():
        for name, n in kit[u["ward"]]:
            for _ in range(n):
                state = str(rng.choice(["Functional", "Under Maintenance", "Faulty"], p=[.88, .08, .04]))
                rows.append({"equipment_id": f"EQP-{len(rows) + 1:04d}", "equipment_name": name, "unit_id": uid, "equipment_status": state,
                             "maintenance_due_date": (as_of + timedelta(days=int(rng.integers(-10, 120)))).date(),
                             "availability": "Unavailable" if state != "Functional" else str(rng.choice(["In Use", "Available"], p=[.65, .35]))})
    return pd.DataFrame(rows)


def build_seasonal(as_of, rng):
    rows = []
    for d in range(-30, 15):
        day = (as_of + timedelta(days=d)).date()
        wave = 6 + 16 / (1 + math.exp(-(d + 3) / 4))
        for kind, change, note in (("Influenza activity", wave + rng.normal(0, 1), "Seasonal respiratory illness index"),
                                   ("Cold weather", 4 + 3 * math.sin(d / 5) + rng.normal(0, .8), "Falls and respiratory presentations")):
            level = "High" if change >= 15 else "Moderate" if change >= 7 else "Low"
            rows.append((day, kind, level, round(float(change), 1), note))
        if (day.month, day.day) in ((12, 24), (12, 25), (12, 31), (1, 1)):
            rows.append((day, "Public holiday", "High", 8.0, "Reduced community services slow discharges"))
    df = pd.DataFrame(rows, columns=["date", "indicator_type", "expected_demand_level", "expected_admission_change", "notes"])
    df.insert(0, "indicator_id", [f"SEA-{i:04d}" for i in range(1, len(df) + 1)])
    return df


def add_data_quality_issues(t, rng):
    """A small, documented number of defects for the loader and validators to catch."""
    ed, plans, adt = t["ed_visits"], t["discharge_plans"], t["adt_events"]
    ed["triage_category"] = ed["triage_category"].astype("Int64")
    done = ed[ed.disposition == "Discharged"].index
    ed.loc[rng.choice(done, 6, replace=False), "triage_category"] = pd.NA
    old = ed[(ed.disposition == "Admitted") & (ed.arrival_time < ed.arrival_time.max() - pd.Timedelta(days=5))].index
    bad = rng.choice(old, 3, replace=False)
    ed.loc[bad, "boarding_end"] = pd.to_datetime(ed.loc[bad, "boarding_start"]) - pd.Timedelta(hours=1)
    delayed = plans[plans.discharge_status == "Delayed"].index
    plans.loc[rng.choice(delayed, min(2, len(delayed)), replace=False), "delay_reason"] = None
    t["adt_events"] = pd.concat([adt, adt.sample(4, random_state=1)], ignore_index=True)   # exact duplicates


def generate(as_of: datetime, seed: int) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed + 1)
    sim = HospitalSimulation(as_of, seed)
    sim.run()
    beds, ed = build_beds(rng), build_ed(sim)
    status = build_bed_status(sim, ed, rng)
    cleaning = build_cleaning(sim, status, rng)
    # keep whole admissions: those still open, or that finished inside the history window
    window = as_of - timedelta(days=HISTORY_DAYS)
    adm_ids = {s["adm"] for s in sim.segments if s["end"] is None}
    started = {a[0] for a in sim.adt if a[2] == "Admission" and a[6] >= window}
    adt = pd.DataFrame([a for a in sim.adt if a[0] in adm_ids | started],
                       columns=["admission_id", "patient_id", "event_type", "from_unit", "to_unit", "bed_id", "event_timestamp"])
    adt.insert(0, "event_id", [f"ADT-{i:06d}" for i in range(1, len(adt) + 1)])
    staff, skills = build_staff(rng)
    rosters = build_rosters(as_of, staff, skills, rng)
    plans = build_plans(sim)
    plans = plans[plans.admission_id.isin(adt.admission_id)].reset_index(drop=True)
    tables = {"unit_bed_master": beds, "bed_status_log": status, "adt_events": adt, "ed_visits": ed, "ward_census": build_census(sim, ed),
              "surgical_schedule": build_surgery(sim, rng), "staff_master": staff, "shift_rosters": rosters, "staff_skills": skills,
              "equipment": build_equipment(as_of, rng), "seasonal_indicators": build_seasonal(as_of, rng),
              "staffing_budgets": build_budgets(as_of, staff, rng), "isolation_cleaning": cleaning, "discharge_plans": plans}
    add_data_quality_issues(tables, rng)
    return tables


def validate(t: dict[str, pd.DataFrame]) -> list[str]:
    """Referential and logical checks. Returns a list of problems (empty = good)."""
    problems = []
    beds, units = set(t["unit_bed_master"].bed_id), set(t["unit_bed_master"].unit_id)
    staff = set(t["staff_master"].staff_id)
    for table, col, valid in (("bed_status_log", "bed_id", beds), ("isolation_cleaning", "bed_id", beds), ("ward_census", "unit_id", units),
                              ("shift_rosters", "staff_id", staff), ("shift_rosters", "unit_id", units), ("staff_skills", "staff_id", staff),
                              ("staffing_budgets", "unit_id", units), ("equipment", "unit_id", units), ("surgical_schedule", "required_unit", units),
                              ("discharge_plans", "admission_id", set(t["adt_events"].admission_id))):
        missing = set(t[table][col].dropna()) - valid
        if missing:
            problems.append(f"{table}.{col}: {len(missing)} unknown ids")
    current = t["bed_status_log"].groupby("bed_id").tail(1)
    unit = current.bed_id.str.rsplit("-", n=1).str[0]
    occupied = current[current.status == "Occupied"].groupby(unit).size()
    census = t["ward_census"]
    today = census[census.census_date == census.census_date.max()].set_index("unit_id").occupied_beds
    for uid in units:
        if occupied.get(uid, 0) != today[uid]:
            problems.append(f"{uid}: bed log shows {occupied.get(uid, 0)} occupied but census shows {today[uid]}")
    return problems


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--as-of", default=DEFAULT_AS_OF, help='snapshot time "YYYY-MM-DD HH:MM", or "now"')
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--out", type=Path, default=RAW_DIR)
    a = p.parse_args()
    as_of = datetime.now().replace(minute=0, second=0, microsecond=0) if a.as_of == "now" else datetime.fromisoformat(a.as_of)
    tables = generate(as_of, a.seed)
    a.out.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(a.out / f"{name}.csv", index=False, date_format="%Y-%m-%d %H:%M:%S")
        print(f"  {name + '.csv':28s}{len(df):>7,} rows")
    (a.out / "dataset_meta.json").write_text(json.dumps({"as_of": as_of.isoformat(), "seed": a.seed, "synthetic": True}, indent=2))
    problems = validate(tables)
    print("Validation: " + ("all consistency checks passed" if not problems else "; ".join(problems)))
    print(f"Snapshot time (data clock): {as_of}")
    if problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
