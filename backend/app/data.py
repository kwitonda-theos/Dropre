"""Access to the pipeline's data folder, read-only."""

import csv
import json
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.config import settings


def get_data_dir() -> Path:
    return settings.data_dir


def unreadable(what: str) -> HTTPException:
    return HTTPException(status_code=500, detail=f"{what} is unreadable")


def read_csv(path: Path, what: str) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise unreadable(what) from exc


def read_json(path: Path, what: str) -> Any:
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise unreadable(what) from exc
