from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from shiftledger.models import Shift, ShiftValidationError, normalize_employee_name

STANDARD_SHIFT_HOURS = 8.0
OVERTIME_MULTIPLIER = 1.5
GRACE_LATE_MINUTES = 15
LATE_PENALTY_PER_MINUTE = 0.25
COMPLETION_BONUS = 10.0


@dataclass(frozen=True)
class ShiftBreakdown:
    shift_id: str
    employee_name: str
    status: str
    total_hours: float
    regular_hours: float
    overtime_hours: float
    gross_pay: float
    late_penalty: float
    bonus: float
    net_pay: float


@dataclass(frozen=True)
class EmployeeSummary:
    employee_name: str
    shift_count: int
    total_hours: float
    regular_hours: float
    overtime_hours: float
    net_pay: float


def shifts_overlap(first: Shift, second: Shift) -> bool:
    if first.status == "cancelled" or second.status == "cancelled":
        return False
    if first.employee_name.lower() != second.employee_name.lower():
        return False
    return first.start_at < second.end_at and second.start_at < first.end_at


def ensure_no_overlaps(shifts: Iterable[Shift]) -> None:
    shift_list = list(shifts)
    for i in range(len(shift_list)):
        for j in range(i + 1, len(shift_list)):
            if shifts_overlap(shift_list[i], shift_list[j]):
                raise ShiftValidationError(
                    f"Overlapping shifts for {shift_list[i].employee_name}: "
                    f"{shift_list[i].shift_id} and {shift_list[j].shift_id}."
                )


def calculate_shift_breakdown(shift: Shift) -> ShiftBreakdown:
    if shift.status == "cancelled":
        return ShiftBreakdown(
            shift_id=shift.shift_id,
            employee_name=shift.employee_name,
            status=shift.status,
            total_hours=0.0,
            regular_hours=0.0,
            overtime_hours=0.0,
            gross_pay=0.0,
            late_penalty=0.0,
            bonus=0.0,
            net_pay=0.0,
        )

    total_hours = round(shift.duration_hours, 4)
    regular_hours = round(min(total_hours, STANDARD_SHIFT_HOURS), 4)
    overtime_hours = round(max(0.0, total_hours - STANDARD_SHIFT_HOURS), 4)

    gross_pay = round(
        (regular_hours * shift.hourly_rate) + (overtime_hours * shift.hourly_rate * OVERTIME_MULTIPLIER),
        2,
    )

    chargeable_late_minutes = max(0, shift.late_minutes - GRACE_LATE_MINUTES)
    late_penalty = round(chargeable_late_minutes * LATE_PENALTY_PER_MINUTE, 2)
    bonus = COMPLETION_BONUS if shift.status == "completed" and chargeable_late_minutes == 0 else 0.0
    net_pay = round(max(0.0, gross_pay - late_penalty + bonus), 2)

    return ShiftBreakdown(
        shift_id=shift.shift_id,
        employee_name=shift.employee_name,
        status=shift.status,
        total_hours=total_hours,
        regular_hours=regular_hours,
        overtime_hours=overtime_hours,
        gross_pay=gross_pay,
        late_penalty=late_penalty,
        bonus=bonus,
        net_pay=net_pay,
    )


def summarize_employee(shifts: Iterable[Shift], employee_name: str, as_of: datetime | None = None) -> EmployeeSummary:
    normalized_target = normalize_employee_name(employee_name).lower()
    matched = [s for s in shifts if s.employee_name.lower() == normalized_target]
    if as_of is not None:
        matched = [s for s in matched if s.start_at <= as_of]

    breakdowns = [calculate_shift_breakdown(s) for s in matched]
    return EmployeeSummary(
        employee_name=normalize_employee_name(employee_name),
        shift_count=len(breakdowns),
        total_hours=round(sum(b.total_hours for b in breakdowns), 4),
        regular_hours=round(sum(b.regular_hours for b in breakdowns), 4),
        overtime_hours=round(sum(b.overtime_hours for b in breakdowns), 4),
        net_pay=round(sum(b.net_pay for b in breakdowns), 2),
    )