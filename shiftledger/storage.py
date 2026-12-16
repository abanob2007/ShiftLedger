from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from shiftledger.models import Shift, ShiftValidationError


class ShiftStorageError(RuntimeError):
    """Raised when reading or writing shift data fails."""


class JsonShiftStorage:
    def __init__(self, file_path: str | Path) -> None:
        self.file_path = Path(file_path)

    def load_shifts(self) -> list[Shift]:
        if not self.file_path.exists():
            return []

        try:
            raw_text = self.file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ShiftStorageError(f"Failed to read shifts file: {self.file_path}") from exc

        if not raw_text.strip():
            return []

        try:
            payload: Any = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ShiftStorageError(f"Corrupted JSON in shifts file: {self.file_path}") from exc

        if not isinstance(payload, dict) or "shifts" not in payload or not isinstance(payload["shifts"], list):
            raise ShiftStorageError(f"Invalid shifts data structure in: {self.file_path}")

        shifts: list[Shift] = []
        for item in payload["shifts"]:
            try:
                shifts.append(Shift.from_dict(item))
            except ShiftValidationError as exc:
                raise ShiftStorageError(f"Invalid shift record in storage: {exc}") from exc
        return shifts

    def save_shifts(self, shifts: list[Shift]) -> None:
        parent_dir = self.file_path.parent
        try:
            parent_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ShiftStorageError(f"Failed to create data directory: {parent_dir}") from exc

        temp_path = parent_dir / f".{self.file_path.name}.tmp"
        serialized = {
            "version": 1,
            "shifts": [shift.to_dict() for shift in shifts],
        }

        try:
            temp_path.write_text(json.dumps(serialized, indent=2), encoding="utf-8")
            os.replace(temp_path, self.file_path)
        except OSError as exc:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
            raise ShiftStorageError(f"Failed to save shifts file: {self.file_path}") from exc