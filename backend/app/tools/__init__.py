"""Importing this package registers every business tool in TOOLS."""
from app.tools import bed_tools, patient_flow_tools, policy_tools, scheduling_tools, staffing_tools, validation_tools  # noqa: F401
from app.tools.base import TOOLS  # noqa: F401
