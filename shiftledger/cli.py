from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path
from typing import Sequence

from shiftledger.engine import calculate_shift_breakdown, ensure_no_overlaps, summarize_employee
from shiftledger.models import Shift, ShiftValidationError, parse_iso_datetime
from shiftledger.storage import JsonShiftStorage, ShiftStorageError

DEFAULT_DATA_FILE = Path("data") / "shifts.json"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shiftledger",
        description="ShiftLedger CLI for managing employee shifts, attendance, and pay summaries.",
    )
    parser.add_argument(
        "--data-file",
        default=str(DEFAULT_DATA_FILE),
        help="Path to the JSON storage file (default: data/shifts.json).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    add_parser = subparsers.add_parser("add", help="Add a new shift.")
    add_parser.add_argument("--id", required=True, dest="shift_id", help="Unique shift ID.")
    add_parser.add_argument("--employee", required=True, help="Employee full name.")
    add_parser.add_argument("--start", required=True, help="Start time in ISO format (e.g., 2026-12-17T08:00:00).")
    add_parser.add_argument("--end", required=True, help="End time in ISO format (e.g., 2026-12-17T16:30:00).")
    add_parser.add_argument("--rate", required=True, type=float, help="Base hourly rate.")

    list_parser = subparsers.add_parser("list", help="List shifts and pay breakdowns.")
    list_parser.add_argument("--employee", default=None, help="Filter by employee name.")
    list_parser.add_argument("--status", default=None, help="Filter by shift status.")

    late_parser = subparsers.add_parser("mark-late", help="Record late arrival minutes for a shift.")
    late_parser.add_argument("--id", required=True, dest="shift_id", help="Target shift ID.")
    late_parser.add_argument("--minutes", required=True, type=int, help="Late arrival minutes.")

    complete_parser = subparsers.add_parser("complete", help="Mark a shift as completed.")
    complete_parser.add_argument("--id", required=True, dest="shift_id", help="Target shift ID.")

    cancel_parser = subparsers.add_parser("cancel", help="Mark a shift as cancelled.")
    cancel_parser.add_argument("--id", required=True, dest="shift_id", help="Target shift ID.")

    delete_parser = subparsers.add_parser("delete", help="Delete a shift by ID.")
    delete_parser.add_argument("--id", required=True, dest="shift_id", help="Target shift ID.")

    summary_parser = subparsers.add_parser("summary", help="Show pay and hours summary for an employee.")
    summary_parser.add_argument("--employee", required=True, help="Employee full name.")
    summary_parser.add_argument(
        "--as-of",
        default=None,
        help="Optional ISO cutoff datetime for reporting (e.g., 2026-12-18T00:00:00).",
    )

    export_parser = subparsers.add_parser("export-csv", help="Export shift breakdowns to a CSV file.")
    export_parser.add_argument("--output", required=True, help="Destination CSV file path.")
    export_parser.add_argument("--employee", default=None, help="Optional employee name filter.")

    return parser


def _find_shift(shifts: list[Shift], shift_id: str) -> Shift:
    target = shift_id.strip()
    for shift in shifts:
        if shift.shift_id == target:
            return shift
    raise ShiftValidationError(f"Shift not found: {target!r}.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    storage = JsonShiftStorage(args.data_file)

    try:
        shifts = storage.load_shifts()

        if args.command == "add":
            shift_id = args.shift_id.strip()
            if any(s.shift_id == shift_id for s in shifts):
                raise ShiftValidationError(f"Duplicate shift ID: {shift_id!r}.")

            new_shift = Shift(
                shift_id=shift_id,
                employee_name=args.employee,
                start_at=parse_iso_datetime(args.start, "start"),
                end_at=parse_iso_datetime(args.end, "end"),
                hourly_rate=args.rate,
                status="scheduled",
                late_minutes=0,
            )
            candidate_shifts = [*shifts, new_shift]
            ensure_no_overlaps(candidate_shifts)
            storage.save_shifts(candidate_shifts)
            print(f"Added shift {new_shift.shift_id} for {new_shift.employee_name}.")
            return 0

        if args.command == "list":
            filtered = shifts
            if args.employee:
                emp_filter = args.employee.strip().lower()
                filtered = [s for s in filtered if emp_filter in s.employee_name.lower()]
            if args.status:
                status_filter = args.status.strip().lower()
                filtered = [s for s in filtered if s.status.lower() == status_filter]

            if not filtered:
                print("No matching shifts found.")
                return 0

            for shift in filtered:
                breakdown = calculate_shift_breakdown(shift)
                print(
                    f"{shift.shift_id} | {shift.employee_name} | {shift.status} | "
                    f"hours={breakdown.total_hours:.2f} (OT={breakdown.overtime_hours:.2f}) | "
                    f"late={shift.late_minutes}m | net_pay={breakdown.net_pay:.2f}"
                )
            return 0

        if args.command == "mark-late":
            if args.minutes < 0:
                raise ShiftValidationError("Late minutes cannot be negative.")
            shift = _find_shift(shifts, args.shift_id)
            if shift.status == "cancelled":
                raise ShiftValidationError("Cannot mark a cancelled shift as late.")
            shift.late_minutes = args.minutes
            shift.status = "late" if args.minutes > 0 else "scheduled"
            storage.save_shifts(shifts)
            print(f"Updated shift {shift.shift_id}: status={shift.status}, late_minutes={shift.late_minutes}.")
            return 0

        if args.command == "complete":
            shift = _find_shift(shifts, args.shift_id)
            if shift.status == "cancelled":
                raise ShiftValidationError("Cannot complete a cancelled shift.")
            shift.status = "completed"
            storage.save_shifts(shifts)
            print(f"Marked shift {shift.shift_id} as completed.")
            return 0

        if args.command == "cancel":
            shift = _find_shift(shifts, args.shift_id)
            shift.status = "cancelled"
            storage.save_shifts(shifts)
            print(f"Marked shift {shift.shift_id} as cancelled.")
            return 0

        if args.command == "delete":
            shift = _find_shift(shifts, args.shift_id)
            remaining = [s for s in shifts if s.shift_id != shift.shift_id]
            storage.save_shifts(remaining)
            print(f"Deleted shift {shift.shift_id}.")
            return 0

        if args.command == "summary":
            as_of_dt: datetime | None = None
            if args.as_of:
                as_of_dt = parse_iso_datetime(args.as_of, "as-of")
            summary = summarize_employee(shifts, args.employee, as_of=as_of_dt)
            print(
                f"Employee: {summary.employee_name} | Shifts: {summary.shift_count} | "
                f"Total Hours: {summary.total_hours:.2f} | Regular: {summary.regular_hours:.2f} | "
                f"Overtime: {summary.overtime_hours:.2f} | Net Pay: {summary.net_pay:.2f}"
            )
            return 0

        if args.command == "export-csv":
            rows_source = shifts
            if args.employee:
                emp_filter = args.employee.strip().lower()
                rows_source = [s for s in rows_source if emp_filter in s.employee_name.lower()]

            out_path = Path(args.output)
            try:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                with out_path.open("w", newline="", encoding="utf-8") as fh:
                    writer = csv.writer(fh)
                    writer.writerow([
                        "shift_id",
                        "employee_name",
                        "status",
                        "total_hours",
                        "regular_hours",
                        "overtime_hours",
                        "late_minutes",
                        "gross_pay",
                        "late_penalty",
                        "bonus",
                        "net_pay",
                    ])
                    for shift in rows_source:
                        b = calculate_shift_breakdown(shift)
                        writer.writerow([
                            shift.shift_id,
                            shift.employee_name,
                            shift.status,
                            f"{b.total_hours:.2f}",
                            f"{b.regular_hours:.2f}",
                            f"{b.overtime_hours:.2f}",
                            shift.late_minutes,
                            f"{b.gross_pay:.2f}",
                            f"{b.late_penalty:.2f}",
                            f"{b.bonus:.2f}",
                            f"{b.net_pay:.2f}",
                        ])
            except OSError as exc:
                raise ShiftStorageError(f"Failed to export CSV file: {out_path}") from exc

            print(f"Exported {len(rows_source)} shift(s) to {out_path}.")
            return 0

    except (ShiftValidationError, ShiftStorageError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())