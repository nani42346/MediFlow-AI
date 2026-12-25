"""Datasets and database loading."""
import importlib.util
from datetime import datetime

import pandas as pd
from sqlalchemy import func, inspect, select

from app.config import PROJECT_ROOT
from app.models import Admission, Bed, EdVisit, Unit
from app.services.data_service import DATASETS, clean_datasets, read_datasets
from app.services.database import engine

spec = importlib.util.spec_from_file_location("generate_data", PROJECT_ROOT / "data" / "generate_data.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)

LOGICAL_TABLES = set("""hospitals units beds bed_status_logs patients admissions adt_events ed_visits ward_census discharge_plans surgical_schedules staff shift_rosters
staff_skills equipment seasonal_indicators staffing_budgets isolation_cleaning policies investigations agent_execution_logs recommendations approval_records audit_logs""".split())


def test_fourteen_datasets_exist_and_generator_is_reproducible():
    assert len(DATASETS) == 14
    as_of = datetime.fromisoformat(gen.DEFAULT_AS_OF)
    a, b = gen.generate(as_of, 42), gen.generate(as_of, 42)
    assert gen.validate(a) == []
    for name in DATASETS:
        pd.testing.assert_frame_equal(a[name], b[name])


def test_all_logical_tables_exist(client):
    assert LOGICAL_TABLES <= set(inspect(engine).get_table_names())
    assert len(LOGICAL_TABLES) == 24


def test_cleaning_reports_known_defects():
    issues = {(i["dataset"], i["issue"]): i["count"] for i in clean_datasets(read_datasets())}
    assert issues[("adt_events", "Duplicate records")] == 4
    assert issues[("ed_visits", "Boarding end is before boarding start")] == 3
    assert ("bed_status_log", "Bed marked Available while cleaning is still open") in issues


def test_relationships(db):
    unit = db.get(Unit, "H01-ICU")
    assert unit.hospital.hospital_id == "H01" and len(unit.beds) == 16
    occupied_twice = db.execute(select(Admission.current_bed_id).where(Admission.current_bed_id.is_not(None)).group_by(Admission.current_bed_id).having(func.count() > 1)).all()
    assert occupied_twice == []
    assert db.scalar(select(func.count()).select_from(Bed)) == 242
    assert db.scalar(select(func.count()).select_from(EdVisit).where(EdVisit.patient_id.not_like("SYN-%"))) == 0
