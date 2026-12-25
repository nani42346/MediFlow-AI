"""Load the CSV datasets into SQLite, cleaning known data-quality problems on the way."""
import json
import logging

import pandas as pd
from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (AdtEvent, Admission, Bed, BedStatusLog, DischargePlan, EdVisit, Equipment, Hospital, IsolationCleaning, OPERATIONAL_MODELS,
                        Patient, SeasonalIndicator, ShiftRoster, Staff, StaffingBudget, StaffSkill, SurgicalSchedule, Unit, WardCensus)
from app.services.database import init_db, session_scope, set_state

log = logging.getLogger(__name__)

DATASETS = {  # file name -> columns that hold dates/times
    "unit_bed_master": [], "bed_status_log": ["status_timestamp"], "adt_events": ["event_timestamp"],
    "ed_visits": ["arrival_time", "boarding_start", "boarding_end", "departure_time"], "ward_census": ["census_date"],
    "surgical_schedule": ["scheduled_start", "scheduled_end"], "staff_master": [], "shift_rosters": ["shift_date", "start_time", "end_time"],
    "staff_skills": [], "equipment": ["maintenance_due_date"], "seasonal_indicators": ["date"], "staffing_budgets": [],
    "isolation_cleaning": ["cleaning_requested", "cleaning_start", "cleaning_completed", "estimated_ready_time"],
    "discharge_plans": ["expected_discharge_date", "estimated_discharge_time"],
}
DATE_ONLY = {"census_date", "shift_date", "maintenance_due_date", "date"}


def read_datasets() -> dict[str, pd.DataFrame]:
    folder = get_settings().raw_data_dir
    missing = [f"{n}.csv" for n in DATASETS if not (folder / f"{n}.csv").exists()]
    if missing or not (folder / "dataset_meta.json").exists():
        raise FileNotFoundError(f"Missing dataset files in {folder}: {', '.join(missing) or 'dataset_meta.json'}. Run: python data/generate_data.py")
    return {n: pd.read_csv(folder / f"{n}.csv", parse_dates=cols or None) for n, cols in DATASETS.items()}


def clean_datasets(t: dict[str, pd.DataFrame]) -> list[dict]:
    """Fix or flag defects. Returns a report of what was found and what was done."""
    issues = []

    def note(dataset, issue, count, action):
        if count:
            issues.append({"dataset": dataset, "issue": issue, "count": int(count), "action": action})

    for name, df in t.items():
        dup = df.duplicated(subset=df.columns[0])
        note(name, "Duplicate records", dup.sum(), "Duplicates removed")
        t[name] = df[~dup].reset_index(drop=True)
    ed = t["ed_visits"]
    bad = ed.boarding_end < ed.boarding_start
    ed.loc[bad, "boarding_end"] = pd.NaT
    note("ed_visits", "Boarding end is before boarding start", bad.sum(), "Boarding end cleared; excluded from averages")
    note("ed_visits", "Missing triage category", ed.triage_category.isna().sum(), "Kept and shown as unknown")
    plans = t["discharge_plans"]
    no_reason = (plans.discharge_status == "Delayed") & plans.delay_reason.isna()
    plans.loc[no_reason, "delay_reason"] = "Reason not recorded"
    note("discharge_plans", "Delayed discharge with no reason", no_reason.sum(), "Labelled 'Reason not recorded'")
    latest = t["bed_status_log"].sort_values("status_timestamp", kind="stable").groupby("bed_id").tail(1)
    open_cleaning = t["isolation_cleaning"].query("cleaning_status != 'Completed'").bed_id
    conflict = latest[(latest.status == "Available") & latest.bed_id.isin(open_cleaning)]
    note("bed_status_log", "Bed marked Available while cleaning is still open", len(conflict), "Kept; tools treat these beds as not ready")
    return issues


def _rows(df: pd.DataFrame, rename: dict | None = None, drop: tuple = ()) -> list[dict]:
    df = df.rename(columns=rename or {}).drop(columns=list(drop))
    for col in df.columns.intersection(list(DATE_ONLY)):
        df[col] = pd.to_datetime(df[col]).dt.date
    return df.astype(object).where(df.notna(), None).to_dict("records")


def _admissions(adt: pd.DataFrame) -> pd.DataFrame:
    """One row per admission, worked out from its ADT events."""
    adt = adt.sort_values("event_timestamp", kind="stable")
    first = adt[adt.event_type == "Admission"].set_index("admission_id")
    moves = adt[adt.event_type != "Discharge"].groupby("admission_id").tail(1).set_index("admission_id")
    out = adt[adt.event_type == "Discharge"].set_index("admission_id").event_timestamp
    df = pd.DataFrame({"patient_id": first.patient_id, "source": first.from_unit.map(lambda u: "Elective" if u == "ELECTIVE" else "Emergency"),
                       "admitting_unit_id": first.to_unit, "current_unit_id": moves.to_unit, "current_bed_id": moves.bed_id,
                       "admitted_at": first.event_timestamp})
    df["discharged_at"] = out
    df.loc[df.discharged_at.notna(), "current_bed_id"] = None
    return df.reset_index(names="admission_id")


def load_operational_data(session: Session) -> dict:
    """Replace all operational rows with the CSV contents. Investigation history is untouched."""
    t = read_datasets()
    issues = clean_datasets(t)
    meta = json.loads((get_settings().raw_data_dir / "dataset_meta.json").read_text())
    beds, adt, ed = t["unit_bed_master"], t["adt_events"], t["ed_visits"]
    admissions = _admissions(adt)
    seen = pd.concat([ed[["patient_id", "arrival_time"]].set_axis(["patient_id", "first_seen"], axis=1),
                      adt[["patient_id", "event_timestamp"]].set_axis(["patient_id", "first_seen"], axis=1),
                      t["surgical_schedule"][["patient_id"]].assign(first_seen=pd.NaT)])
    patients = seen.groupby("patient_id", as_index=False).first_seen.min()
    tables = [
        (Hospital, beds[["hospital_id", "hospital_name"]].drop_duplicates()),
        (Unit, beds[["unit_id", "hospital_id", "unit_name", "ward_type", "bed_type"]].drop_duplicates("unit_id")),
        (Bed, beds.drop(columns=["hospital_name", "unit_name"])), (BedStatusLog, t["bed_status_log"]), (Patient, patients), (Admission, admissions),
        (AdtEvent, adt), (EdVisit, ed), (WardCensus, t["ward_census"]), (DischargePlan, t["discharge_plans"]), (SurgicalSchedule, t["surgical_schedule"]),
        (Staff, t["staff_master"]), (ShiftRoster, t["shift_rosters"]), (StaffSkill, t["staff_skills"]), (Equipment, t["equipment"]),
        (SeasonalIndicator, t["seasonal_indicators"]), (StaffingBudget, t["staffing_budgets"]), (IsolationCleaning, t["isolation_cleaning"]),
    ]
    # Investigations point at hospitals, so foreign keys are checked at commit instead of row by row.
    session.connection().exec_driver_sql("PRAGMA defer_foreign_keys=ON")
    for model in reversed(OPERATIONAL_MODELS):
        session.execute(delete(model))
    counts = {}
    for model, df in tables:
        rows = _rows(df)
        if rows:
            session.execute(insert(model), rows)
        counts[model.__tablename__] = len(rows)
    set_state(session, "clock", {"now": meta["as_of"], "dataset_as_of": meta["as_of"]})
    set_state(session, "simulation", {"ticks": 0})
    set_state(session, "data_quality", {"issues": issues})
    out = get_settings().processed_data_dir
    out.mkdir(parents=True, exist_ok=True)
    for name, df in t.items():
        df.to_csv(out / f"{name}.csv", index=False)
    (out / "data_quality_report.json").write_text(json.dumps(issues, indent=2))
    log.info("Loaded %d operational rows", sum(counts.values()))
    return {"counts": counts, "issues": issues, "as_of": meta["as_of"]}


def load_all() -> dict:
    init_db()
    with session_scope() as session:
        return load_operational_data(session)
