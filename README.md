# ShiftLedger - Attendance, Overtime and Payroll CLI

Command-line tool (CLI) in Python for managing employee shifts, attendance statuses, overtime and penalty calculations, employee summaries, and CSV reporting.

## Project Structure

* `shiftledger/models.py`: Shift entity, validation rules, status lifecycle, and datetime/name normalization.
* `shiftledger/storage.py`: Atomic JSON storage with corruption and schema error handling.
* `shiftledger/engine.py`: Overlap detection (ignoring cancelled shifts), overtime/penalty/bonus calculations, and employee summaries.
* `shiftledger/cli.py`: Command-line interface (`add`, `list`, `mark-late`, `complete`, `cancel`, `delete`, `summary`, `export-csv`).
* `tests/test_shiftledger.py`: Automated pytest suite covering validation, engine logic, storage, and CLI workflows.

## Pay & Shift Rules

* **Standard & Overtime Hours**: Up to `8.0` hours at base rate; hours above `8.0` use a `1.5x` multiplier (up to a maximum `16.0`-hour shift).
* **Late Penalty & Completion Bonus**: First `15` late minutes are grace period; each additional minute incurs a `0.25` penalty. Completed shifts with `0` chargeable late minutes receive a `10.0` bonus; net pay never drops below `0.0`.
* **Cancelled Shifts**: Produce `0.0` hours and `0.0` net pay, and do not trigger overlap conflicts.

## CLI Usage

```powershell
.\.venv\Scripts\python.exe -m shiftledger.cli --data-file data/shifts.json add --id SH-1 --employee "Abanoub Hanna" --start 2026-12-17T08:00:00 --end 2026-12-17T16:30:00 --rate 20
.\.venv\Scripts\python.exe -m shiftledger.cli --data-file data/shifts.json list
.\.venv\Scripts\python.exe -m shiftledger.cli --data-file data/shifts.json mark-late --id SH-1 --minutes 20
.\.venv\Scripts\python.exe -m shiftledger.cli --data-file data/shifts.json complete --id SH-1
.\.venv\Scripts\python.exe -m shiftledger.cli --data-file data/shifts.json cancel --id SH-1
.\.venv\Scripts\python.exe -m shiftledger.cli --data-file data/shifts.json delete --id SH-1
.\.venv\Scripts\python.exe -m shiftledger.cli --data-file data/shifts.json summary --employee "Abanoub Hanna"
.\.venv\Scripts\python.exe -m shiftledger.cli --data-file data/shifts.json export-csv --output report.csv
```

## Running Tests

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install pytest
python -m pytest -v
```

See `MAINTENANCE.md` for the maintenance record.
