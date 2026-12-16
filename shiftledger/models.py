from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

VALID_STATUSES = {"scheduled", "completed", "late", "cancelled"}
MAX_SHIFT_HOURS = 16.0


class ShiftValidationError(ValueError):
    """Raised when shift data or business rules are violated."""


def normalize_employee_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ShiftValidationError("Employee name must be a non-empty string.")
    return " ".join(name.strip().split())


def parse_iso_datetime(value: str, field_name: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ShiftValidationError(f"{field_name} must be a non-empty ISO datetime string.")
    try:
        return datetime.fromisoformat(value.strip())
    except ValueError as exc:
        raise ShiftValidationError(f"Invalid ISO datetime for {field_name}: {value!r}") from exc


@dataclass
class Shift:
    shift_id: str
    employee_name: str
    start_at: datetime
    end_at: datetime
    hourly_rate: float
    status: str = "scheduled"
    late_minutes: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.shift_id, str) or not self.shift_id.strip():
            raise ShiftValidationError("Shift ID must be a non-empty string.")
        self.shift_id = self.shift_id.strip()

        self.employee_name = normalize_employee_name(self.employee_name)

        if not isinstance(self.start_at, datetime) or not isinstance(self.end_at, datetime):
            raise ShiftValidationError("start_at and end_at must be datetime instances.")
        if self.end_at <= self.start_at:
            raise ShiftValidationError("Shift end time must be after start time.")

        duration_hours = (self.end_at - self.start_at).total_seconds() / 3600.0
        if duration_hours > MAX_SHIFT_HOURS:
            raise ShiftValidationError(
                f"Shift duration ({duration_hours:.2f}h) exceeds maximum allowed ({MAX_SHIFT_HOURS}h)."
            )

        if isinstance(self.hourly_rate, bool) or not isinstance(self.hourly_rate, (int, float)):
            raise ShiftValidationError("Hourly rate must be a number.")
        self.hourly_rate = float(self.hourly_rate)
        if not math.isfinite(self.hourly_rate) or self.hourly_rate <= 0:
            raise ShiftValidationError("Hourly rate must be positive.")

        if self.status not in VALID_STATUSES:
            raise ShiftValidationError(f"Invalid shift status: {self.status!r}.")

        if isinstance(self.late_minutes, bool) or not isinstance(self.late_minutes, int) or self.late_minutes < 0:
            raise ShiftValidationError("late_minutes must be a non-negative integer.")

    @property
    def duration_hours(self) -> float:
        return (self.end_at - self.start_at).total_seconds() / 3600.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "shift_id": self.shift_id,
            "employee_name": self.employee_name,
            "start_at": self.start_at.isoformat(),
            "end_at": self.end_at.isoformat(),
            "hourly_rate": self.hourly_rate,
            "status": self.status,
            "late_minutes": self.late_minutes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Shift:
        if not isinstance(data, dict):
            raise ShiftValidationError("Shift record must be a dictionary.")
        start_dt = parse_iso_datetime(data.get("start_at", ""), "start_at")
        end_dt = parse_iso_datetime(data.get("end_at", ""), "end_at")
        return cls(
            shift_id=data.get("shift_id", ""),
            employee_name=data.get("employee_name", ""),
            start_at=start_dt,
            end_at=end_dt,
            hourly_rate=data.get("hourly_rate", 0),
            status=data.get("status", "scheduled"),
            late_minutes=data.get("late_minutes", 0),
        )