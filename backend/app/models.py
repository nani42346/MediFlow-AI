"""SQLAlchemy models for hospital.db."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def fk(target: str, nullable: bool = False):
    return mapped_column(ForeignKey(target), nullable=nullable, index=True)


# ---------------------------------------------------------------- hospital structure
class Hospital(Base):
    __tablename__ = "hospitals"
    hospital_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    hospital_name: Mapped[str] = mapped_column(String(120), unique=True)
    units: Mapped[list["Unit"]] = relationship(back_populates="hospital")


class Unit(Base):
    __tablename__ = "units"
    unit_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    hospital_id: Mapped[str] = fk("hospitals.hospital_id")
    unit_name: Mapped[str] = mapped_column(String(80))
    ward_type: Mapped[str] = mapped_column(String(40))
    bed_type: Mapped[str] = mapped_column(String(40))
    hospital: Mapped[Hospital] = relationship(back_populates="units")
    beds: Mapped[list["Bed"]] = relationship(back_populates="unit")


class Bed(Base):
    __tablename__ = "beds"
    bed_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    hospital_id: Mapped[str] = fk("hospitals.hospital_id")
    unit_id: Mapped[str] = fk("units.unit_id")
    ward_type: Mapped[str] = mapped_column(String(40))
    bed_type: Mapped[str] = mapped_column(String(40))
    operational_status: Mapped[str] = mapped_column(String(30))
    isolation_capable: Mapped[bool] = mapped_column(Boolean, default=False)
    unit: Mapped[Unit] = relationship(back_populates="beds")
    status_logs: Mapped[list["BedStatusLog"]] = relationship(back_populates="bed")


class BedStatusLog(Base):
    __tablename__ = "bed_status_logs"
    status_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    bed_id: Mapped[str] = fk("beds.bed_id")
    status: Mapped[str] = mapped_column(String(30))
    status_timestamp: Mapped[datetime] = mapped_column(DateTime)
    blocked_reason: Mapped[str | None] = mapped_column(String(120))
    cleaning_required: Mapped[bool] = mapped_column(Boolean, default=False)
    maintenance_required: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(30), default="dataset")
    bed: Mapped[Bed] = relationship(back_populates="status_logs")
    __table_args__ = (
        Index("ix_bed_latest", "bed_id", "status_timestamp"),
        CheckConstraint("status in ('Available','Occupied','Cleaning','Maintenance','Isolation Hold','Reserved')", name="ck_bed_status"),
    )


class IsolationCleaning(Base):
    __tablename__ = "isolation_cleaning"
    cleaning_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    bed_id: Mapped[str] = fk("beds.bed_id")
    cleaning_status: Mapped[str] = mapped_column(String(30), index=True)
    isolation_status: Mapped[str] = mapped_column(String(30))
    cleaning_requested: Mapped[datetime] = mapped_column(DateTime)
    cleaning_start: Mapped[datetime | None] = mapped_column(DateTime)
    cleaning_completed: Mapped[datetime | None] = mapped_column(DateTime)
    estimated_ready_time: Mapped[datetime | None] = mapped_column(DateTime)
    source: Mapped[str] = mapped_column(String(30), default="dataset")


# ---------------------------------------------------------------- patients and flow
class Patient(Base):
    """Synthetic identifiers only: no names, birth dates or clinical details are stored."""
    __tablename__ = "patients"
    patient_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    first_seen: Mapped[datetime | None] = mapped_column(DateTime)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)


class Admission(Base):
    __tablename__ = "admissions"
    admission_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    patient_id: Mapped[str] = fk("patients.patient_id")
    source: Mapped[str] = mapped_column(String(20))
    admitting_unit_id: Mapped[str] = fk("units.unit_id")
    current_unit_id: Mapped[str] = fk("units.unit_id")
    current_bed_id: Mapped[str | None] = fk("beds.bed_id", nullable=True)
    admitted_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)


class AdtEvent(Base):
    __tablename__ = "adt_events"
    event_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    patient_id: Mapped[str] = fk("patients.patient_id")
    admission_id: Mapped[str] = fk("admissions.admission_id")
    event_type: Mapped[str] = mapped_column(String(20), index=True)
    from_unit: Mapped[str] = mapped_column(String(20))
    to_unit: Mapped[str] = mapped_column(String(20))
    bed_id: Mapped[str | None] = mapped_column(String(20))
    event_timestamp: Mapped[datetime] = mapped_column(DateTime, index=True)
    source: Mapped[str] = mapped_column(String(30), default="dataset")


class EdVisit(Base):
    __tablename__ = "ed_visits"
    ed_visit_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    patient_id: Mapped[str] = fk("patients.patient_id")
    hospital_id: Mapped[str] = fk("hospitals.hospital_id")
    arrival_time: Mapped[datetime] = mapped_column(DateTime, index=True)
    triage_category: Mapped[int | None] = mapped_column(Integer)
    disposition: Mapped[str] = mapped_column(String(30), index=True)
    target_unit: Mapped[str | None] = fk("units.unit_id", nullable=True)
    boarding_start: Mapped[datetime | None] = mapped_column(DateTime)
    boarding_end: Mapped[datetime | None] = mapped_column(DateTime)
    departure_time: Mapped[datetime | None] = mapped_column(DateTime)
    wait_duration_minutes: Mapped[int | None] = mapped_column(Integer)


class WardCensus(Base):
    __tablename__ = "ward_census"
    census_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    unit_id: Mapped[str] = fk("units.unit_id")
    census_date: Mapped[date] = mapped_column(Date, index=True)
    occupied_beds: Mapped[int] = mapped_column(Integer)
    available_beds: Mapped[int] = mapped_column(Integer)
    total_operational_beds: Mapped[int] = mapped_column(Integer)
    occupancy_rate: Mapped[float] = mapped_column(Float)
    __table_args__ = (UniqueConstraint("unit_id", "census_date"), CheckConstraint("occupied_beds <= total_operational_beds", name="ck_census"))


class DischargePlan(Base):
    __tablename__ = "discharge_plans"
    discharge_plan_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    patient_id: Mapped[str] = fk("patients.patient_id")
    admission_id: Mapped[str] = fk("admissions.admission_id")
    unit_id: Mapped[str] = fk("units.unit_id")
    expected_discharge_date: Mapped[datetime] = mapped_column(DateTime)
    discharge_status: Mapped[str] = mapped_column(String(30), index=True)
    delay_reason: Mapped[str | None] = mapped_column(String(80))
    pending_task: Mapped[str | None] = mapped_column(String(120))
    estimated_discharge_time: Mapped[datetime | None] = mapped_column(DateTime)
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)


class SurgicalSchedule(Base):
    __tablename__ = "surgical_schedules"
    surgery_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    theatre_id: Mapped[str] = mapped_column(String(20), index=True)
    patient_id: Mapped[str] = fk("patients.patient_id")
    scheduled_start: Mapped[datetime] = mapped_column(DateTime, index=True)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime)
    procedure_category: Mapped[str] = mapped_column(String(60))
    required_unit: Mapped[str] = fk("units.unit_id")
    status: Mapped[str] = mapped_column(String(20), index=True)


# ---------------------------------------------------------------- staff and resources
class Staff(Base):
    __tablename__ = "staff"
    staff_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    staff_name: Mapped[str] = mapped_column(String(80))
    designation: Mapped[str] = mapped_column(String(40), index=True)
    department: Mapped[str] = mapped_column(String(80))
    hospital_id: Mapped[str] = fk("hospitals.hospital_id")
    home_unit_id: Mapped[str] = fk("units.unit_id")
    employment_status: Mapped[str] = mapped_column(String(20))
    employment_type: Mapped[str] = mapped_column(String(20))
    hourly_rate: Mapped[float] = mapped_column(Float)
    skills: Mapped[list["StaffSkill"]] = relationship(back_populates="staff")
    rosters: Mapped[list["ShiftRoster"]] = relationship(back_populates="staff")


class StaffSkill(Base):
    __tablename__ = "staff_skills"
    skill_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    staff_id: Mapped[str] = fk("staff.staff_id")
    clinical_skill: Mapped[str] = mapped_column(String(60), index=True)
    qualification_level: Mapped[str] = mapped_column(String(20))
    certification_status: Mapped[str] = mapped_column(String(20))
    staff: Mapped[Staff] = relationship(back_populates="skills")


class ShiftRoster(Base):
    __tablename__ = "shift_rosters"
    roster_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    staff_id: Mapped[str] = fk("staff.staff_id")
    unit_id: Mapped[str] = fk("units.unit_id")
    shift_date: Mapped[date] = mapped_column(Date, index=True)
    shift_type: Mapped[str] = mapped_column(String(20))
    start_time: Mapped[datetime] = mapped_column(DateTime, index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime)
    roster_status: Mapped[str] = mapped_column(String(20))
    is_overtime: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(30), default="dataset")
    staff: Mapped[Staff] = relationship(back_populates="rosters")


class Equipment(Base):
    __tablename__ = "equipment"
    equipment_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    equipment_name: Mapped[str] = mapped_column(String(60))
    unit_id: Mapped[str] = fk("units.unit_id")
    equipment_status: Mapped[str] = mapped_column(String(30))
    maintenance_due_date: Mapped[date | None] = mapped_column(Date)
    availability: Mapped[str] = mapped_column(String(20))


class SeasonalIndicator(Base):
    __tablename__ = "seasonal_indicators"
    indicator_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    indicator_type: Mapped[str] = mapped_column(String(40))
    expected_demand_level: Mapped[str] = mapped_column(String(20))
    expected_admission_change: Mapped[float] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(String(200))


class StaffingBudget(Base):
    __tablename__ = "staffing_budgets"
    budget_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    unit_id: Mapped[str] = fk("units.unit_id")
    month: Mapped[str] = mapped_column(String(7), index=True)
    allocated_budget: Mapped[float] = mapped_column(Float)
    spent_budget: Mapped[float] = mapped_column(Float)
    overtime_budget: Mapped[float] = mapped_column(Float)
    overtime_spent: Mapped[float] = mapped_column(Float)
    remaining_budget: Mapped[float] = mapped_column(Float)
    __table_args__ = (UniqueConstraint("unit_id", "month"),)


# ---------------------------------------------------------------- policies
class Policy(Base):
    """One row per policy version. (policy_id, version) is unique."""
    __tablename__ = "policies"
    policy_version_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    policy_id: Mapped[str] = mapped_column(String(30), index=True)
    policy_name: Mapped[str] = mapped_column(String(120))
    version: Mapped[str] = mapped_column(String(10))
    approval_status: Mapped[str] = mapped_column(String(20), index=True)
    effective_date: Mapped[date] = mapped_column(Date)
    expiry_date: Mapped[date] = mapped_column(Date)
    department: Mapped[str] = mapped_column(String(120))
    policy_owner: Mapped[str] = mapped_column(String(80))
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    source_file: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("policy_id", "version"),)


# ---------------------------------------------------------------- investigations
class Investigation(Base):
    __tablename__ = "investigations"
    investigation_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    parent_investigation_id: Mapped[str | None] = fk("investigations.investigation_id", nullable=True)
    question: Mapped[str] = mapped_column(Text)
    hospital_id: Mapped[str | None] = fk("hospitals.hospital_id", nullable=True)
    requested_by: Mapped[str] = mapped_column(String(80))
    intent: Mapped[str | None] = mapped_column(String(40), index=True)
    selected_agents: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), index=True)      # Running, Completed, Needs Review, Failed
    engine: Mapped[str] = mapped_column(String(80), default="deterministic")
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    data_as_of: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    logs: Mapped[list["AgentExecutionLog"]] = relationship(back_populates="investigation")
    recommendations: Mapped[list["Recommendation"]] = relationship(back_populates="investigation")


class AgentExecutionLog(Base):
    __tablename__ = "agent_execution_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[str] = fk("investigations.investigation_id")
    agent: Mapped[str] = mapped_column(String(40))
    event: Mapped[str] = mapped_column(String(40))     # status, tool_started, tool_finished, plan, policy, warning
    status: Mapped[str] = mapped_column(String(20))    # running, completed, failed, needs_review, skipped
    message: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    investigation: Mapped[Investigation] = relationship(back_populates="logs")


class Recommendation(Base):
    __tablename__ = "recommendations"
    recommendation_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    investigation_id: Mapped[str] = fk("investigations.investigation_id")
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str] = mapped_column(Text)
    impact: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(20))
    department: Mapped[str] = mapped_column(String(120), default="")
    agent: Mapped[str] = mapped_column(String(40))
    action_type: Mapped[str] = mapped_column(String(40))
    action_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    policy_refs: Mapped[list] = mapped_column(JSON, default=list)
    validation: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), index=True)      # Pending, Approved, Rejected, Revision Requested, Blocked
    simulated_result: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    investigation: Mapped[Investigation] = relationship(back_populates="recommendations")
    approvals: Mapped[list["ApprovalRecord"]] = relationship(back_populates="recommendation")


class ApprovalRecord(Base):
    __tablename__ = "approval_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recommendation_id: Mapped[str] = fk("recommendations.recommendation_id")
    investigation_id: Mapped[str] = fk("investigations.investigation_id")
    reviewer: Mapped[str] = mapped_column(String(80))
    reviewer_role: Mapped[str] = mapped_column(String(60))
    decision: Mapped[str] = mapped_column(String(30))
    comments: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    recommendation: Mapped[Recommendation] = relationship(back_populates="approvals")


class DepartmentTask(Base):
    """How far a department has got with an approved recommendation. No row means New."""
    __tablename__ = "department_tasks"
    recommendation_id: Mapped[str] = mapped_column(ForeignKey("recommendations.recommendation_id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), index=True)      # Accepted, Done
    accepted_by: Mapped[str] = mapped_column(String(80))
    accepted_at: Mapped[datetime] = mapped_column(DateTime)
    done_by: Mapped[str | None] = mapped_column(String(80))
    done_at: Mapped[datetime | None] = mapped_column(DateTime)
    note: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[str | None] = mapped_column(Text)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(60), index=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class AppState(Base):
    """Small key/value store: data clock, simulation counters, data-quality report."""
    __tablename__ = "app_state"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


# Rebuilt from the CSV files on load / reset. Investigations and audit history are kept.
OPERATIONAL_MODELS = [Hospital, Unit, Bed, BedStatusLog, Patient, Admission, AdtEvent, EdVisit, WardCensus, DischargePlan,
                      SurgicalSchedule, Staff, ShiftRoster, StaffSkill, Equipment, SeasonalIndicator, StaffingBudget, IsolationCleaning]
