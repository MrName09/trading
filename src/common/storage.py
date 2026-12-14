"""Citire/scriere atomică a fișierelor JSON și CSV din data/."""

from __future__ import annotations

import csv
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime | None = None) -> str:
    return (dt or utc_now()).astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON invalid în {path}: {exc}") from exc


def write_json(path: Path, payload: Any) -> None:
    """Scriere atomică (fișier temporar + rename), ca site-ul să nu citească un fișier pe jumătate."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def envelope(items_key: str, items: list[Any], **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"schema_version": SCHEMA_VERSION, "generated_at": iso()}
    payload.update(extra)
    payload[items_key] = items
    return payload


def read_items(path: Path, items_key: str) -> list[dict[str, Any]]:
    data = read_json(path, default=None)
    if not data:
        return []
    items = data.get(items_key, [])
    return items if isinstance(items, list) else []


def append_csv_unique(path: Path, header: list[str], rows: list[dict[str, Any]], key_fields: list[str]) -> int:
    """Adaugă rânduri într-un CSV, sărind peste cele cu aceeași cheie (idempotent). Întoarce nr. adăugat."""
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: set[tuple[str, ...]] = set()
    if path.exists():
        with path.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                existing.add(tuple(str(row.get(k, "")) for k in key_fields))
    new_rows = []
    for row in rows:
        key = tuple(str(row.get(k, "")) for k in key_fields)
        if key not in existing:
            existing.add(key)
            new_rows.append(row)
    if not new_rows:
        return 0
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerows(new_rows)
    return len(new_rows)
