from __future__ import annotations

from datetime import datetime
from pathlib import Path
import pytest

from shiftledger.cli import main as cli_main
from shiftledger.engine import (
    calculate_shift_breakdown,
    ensure_no_overlaps,
    shifts_overlap,
    summarize_employee,
)
from shiftledger.models import Shift, ShiftValidationError
from shiftledger.storage import JsonShiftStorage, ShiftStorageError


def make_shift(
    shift_id: str = "S-1",
    employee_name: str = "Abanoub Hanna",
    start: str = "2026-12-17T08:00:00",
    end: str = "2026-12-17T16:00:00",
    rate: float = 20.0,
    status: str = "scheduled",
    late_minutes: int = 0,
) -> Shift:
    return Shift(
        shift_id=shift_id,
        employee_name=employee_name,
        start_at=datetime.fromisoformat(start),
        end_at=datetime.fromisoformat(end),
        hourly_rate=rate,
        status=status,
        late_minutes=late_minutes,
    )


# Requirement: names are normalized and invalid shift data is rejected.
def test_shift_validation_and_normalization() -> None:
    shift = make_shift(employee_name="  Abanoub   Hanna  ", rate=25)
    assert shift.employee_name == "Abanoub Hanna"
    assert shift.duration_hours == 8.0
    assert isinstance(shift.hourly_rate, float)

    with pytest.raises(ShiftValidationError):
        make_shift(start="2026-12-17T17:00:00", end="2026-12-17T09:00:00")

    with pytest.raises(ShiftValidationError):
        make_shift(start="2026-12-17T00:00:00", end="2026-12-17T17:00:00")

    with pytest.raises(ShiftValidationError):
        make_shift(rate=0)

    with pytest.raises(ShiftValidationError):
        make_shift(status="unknown")


# Requirement: overtime, late penalty, bonus and cancelled pay are calculated correctly.
def test_overtime_late_penalty_and_bonus() -> None:
    completed_ot = make_shift(
        end="2026-12-17T18:00:00",
        rate=20.0,
        status="completed",
        late_minutes=10,
    )
    b1 = calculate_shift_breakdown(completed_ot)
    assert b1.regular_hours == 8.0
    assert b1.overtime_hours == 2.0
    assert b1.late_penalty == 0.0
    assert b1.bonus == 10.0
    assert b1.net_pay == 230.0

    late_shift = make_shift(status="late", late_minutes=25)
    b2 = calculate_shift_breakdown(late_shift)
    assert b2.late_penalty == 2.50
    assert b2.bonus == 0.0
    assert b2.net_pay == 157.50

    cancelled = make_shift(status="cancelled")
    b3 = calculate_shift_breakdown(cancelled)
    assert b3.net_pay == 0.0


# Requirement: overlapping shifts are rejected and summaries respect the cutoff date.
def test_overlap_detection_and_summary() -> None:
    s1 = make_shift(shift_id="S-1", start="2026-12-17T08:00:00", end="2026-12-17T12:00:00")
    s2 = make_shift(shift_id="S-2", start="2026-12-17T11:30:00", end="2026-12-17T15:00:00")
    assert shifts_overlap(s1, s2) is True

    with pytest.raises(ShiftValidationError):
        ensure_no_overlaps([s1, s2])

    s3 = make_shift(shift_id="S-3", start="2026-12-18T08:00:00", end="2026-12-18T16:00:00", status="completed")
    summary = summarize_employee([s1, s3], "abanoub hanna", as_of=datetime.fromisoformat("2026-12-18T00:00:00"))
    assert summary.shift_count == 1
    assert summary.total_hours == 4.0


# Requirement: shifts are saved and reloaded, and corrupted data is reported.
def test_storage_atomic_save_and_corruption_handling(tmp_path: Path) -> None:
    data_file = tmp_path / "shifts.json"
    storage = JsonShiftStorage(data_file)
    assert storage.load_shifts() == []

    shift = make_shift(shift_id="S-100", status="completed")
    storage.save_shifts([shift])
    loaded = storage.load_shifts()
    assert len(loaded) == 1
    assert loaded[0].shift_id == "S-100"

    data_file.write_text("{broken json", encoding="utf-8")
    with pytest.raises(ShiftStorageError):
        storage.load_shifts()


# Requirement: a shift can be added, completed and summarized from the CLI.
def test_cli_end_to_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data_file = tmp_path / "cli_shifts.json"

    code = cli_main([
        "--data-file",
        str(data_file),
        "add",
        "--id",
        "SH-1",
        "--employee",
        "Abanoub Hanna",
        "--start",
        "2026-12-17T08:00:00",
        "--end",
        "2026-12-17T16:00:00",
        "--rate",
        "20",
    ])
    assert code == 0

    code = cli_main(["--data-file", str(data_file), "complete", "--id", "SH-1"])
    assert code == 0

    code = cli_main(["--data-file", str(data_file), "summary", "--employee", "Abanoub Hanna"])
    assert code == 0
    out = capsys.readouterr().out
    assert "Net Pay: 170.00" in out


# Requirement: shifts can be exported to CSV.
def test_cli_export_csv(tmp_path: Path) -> None:
    data_file = tmp_path / "shifts.json"
    csv_file = tmp_path / "report.csv"

    assert cli_main([
        "--data-file",
        str(data_file),
        "add",
        "--id",
        "SH-10",
        "--employee",
        "Abanoub Hanna",
        "--start",
        "2026-12-17T08:00:00",
        "--end",
        "2026-12-17T16:00:00",
        "--rate",
        "20",
    ]) == 0

    assert cli_main([
        "--data-file",
        str(data_file),
        "export-csv",
        "--output",
        str(csv_file),
    ]) == 0

    content = csv_file.read_text(encoding="utf-8")
    assert "shift_id,employee_name,status" in content
    assert "SH-10,Abanoub Hanna,scheduled" in content


# Requirement: duplicate IDs are rejected and CSV export can filter by employee.
def test_cli_edge_cases(tmp_path: Path) -> None:
    data_file = tmp_path / "shifts.json"
    csv_file = tmp_path / "filtered.csv"

    assert cli_main([
        "--data-file",
        str(data_file),
        "add",
        "--id",
        "SH-20",
        "--employee",
        "Abanoub Hanna",
        "--start",
        "2026-12-17T08:00:00",
        "--end",
        "2026-12-17T16:00:00",
        "--rate",
        "20",
    ]) == 0

    # Duplicate shift ID should fail with exit code 1
    assert cli_main([
        "--data-file",
        str(data_file),
        "add",
        "--id",
        "SH-20",
        "--employee",
        "Other Employee",
        "--start",
        "2026-12-18T08:00:00",
        "--end",
        "2026-12-18T16:00:00",
        "--rate",
        "20",
    ]) == 1

    # Export filtered by employee should exclude non-matching names
    assert cli_main([
        "--data-file",
        str(data_file),
        "export-csv",
        "--output",
        str(csv_file),
        "--employee",
        "Abanoub",
    ]) == 0

    content = csv_file.read_text(encoding="utf-8")
    assert "SH-20,Abanoub Hanna,scheduled" in content
    assert "Other Employee" not in content


# Requirement: cancelled shifts do not overlap and shifts can be deleted.
def test_cancelled_overlap_and_cli_delete(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cancelled_shift = make_shift(
        shift_id="S-C1",
        start="2026-12-17T08:00:00",
        end="2026-12-17T12:00:00",
        status="cancelled",
    )
    active_shift = make_shift(
        shift_id="S-A1",
        start="2026-12-17T10:00:00",
        end="2026-12-17T14:00:00",
        status="scheduled",
    )
    assert shifts_overlap(cancelled_shift, active_shift) is False
    ensure_no_overlaps([cancelled_shift, active_shift])

    data_file = tmp_path / "delete_shifts.json"
    assert cli_main([
        "--data-file",
        str(data_file),
        "add",
        "--id",
        "SH-DEL",
        "--employee",
        "Abanoub Hanna",
        "--start",
        "2026-12-17T08:00:00",
        "--end",
        "2026-12-17T16:00:00",
        "--rate",
        "20",
    ]) == 0

    assert cli_main(["--data-file", str(data_file), "delete", "--id", "SH-DEL"]) == 0
    assert "Deleted shift SH-DEL." in capsys.readouterr().out

    # Deleting a non-existent ID should return exit code 1
    assert cli_main(["--data-file", str(data_file), "delete", "--id", "SH-DEL"]) == 1

# Requirement: the hourly rate must be a finite number.
@pytest.mark.parametrize("rate", [float("nan"), float("inf")])
def test_rejects_non_finite_rate(rate: float) -> None:
    with pytest.raises(ShiftValidationError):
        make_shift(rate=rate)

@pytest.fixture
def sample_shifts() -> list[Shift]:
    """Return a fresh list of three shifts for each test."""
    return [
        make_shift(shift_id=f"F-{day}", start=f"2026-12-{day}T08:00:00", end=f"2026-12-{day}T16:00:00")
        for day in (17, 18, 19)
    ]


# Requirement: a summary counts empty, single and multiple shift lists correctly.
@pytest.mark.parametrize("count", [0, 1, 3])
def test_summary_counts_shifts(sample_shifts: list[Shift], count: int) -> None:
    summary = summarize_employee(sample_shifts[:count], "Abanoub Hanna")
    assert summary.shift_count == count
    assert summary.total_hours == 8.0 * count


# Requirement: the first 15 late minutes are free, then each minute costs 0.25.
@pytest.mark.parametrize("minutes, penalty", [(0, 0.0), (15, 0.0), (16, 0.25), (25, 2.5)])
def test_late_penalty_boundaries(minutes: int, penalty: float) -> None:
    shift = make_shift(status="late", late_minutes=minutes)
    assert calculate_shift_breakdown(shift).late_penalty == penalty


# Requirement: overtime starts after 8 hours, and a 16-hour shift is allowed.
@pytest.mark.parametrize("end, overtime", [
    ("2026-12-17T16:00:00", 0.0),
    ("2026-12-17T16:30:00", 0.5),
    ("2026-12-18T00:00:00", 8.0),
])
def test_overtime_boundaries(end: str, overtime: float) -> None:
    assert calculate_shift_breakdown(make_shift(end=end)).overtime_hours == overtime


# Requirement: a blank employee name is rejected.
@pytest.mark.parametrize("name", ["", "   "])
def test_rejects_blank_employee_name(name: str) -> None:
    with pytest.raises(ShiftValidationError, match="non-empty"):
        make_shift(employee_name=name)