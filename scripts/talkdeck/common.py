"""Shared I/O and provenance helpers; no third-party dependencies."""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


class TalkError(Exception):
    """Expected, user-actionable failure."""

    def __init__(self, message: str, *, code: int = 2, category: str = "invalid_input") -> None:
        super().__init__(message)
        self.code = code
        self.category = category


def load_json(path: str | os.PathLike[str]) -> Any:
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise TalkError(f"缺少输入文件：{path}", code=2, category="missing_input") from exc
    except json.JSONDecodeError as exc:
        raise TalkError(f"JSON 无法解析：{path}（{exc}）", code=2) from exc


def dump_json(path: str | os.PathLike[str], value: Any) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def sha256(path: str | os.PathLike[str]) -> str | None:
    file_path = Path(path)
    if not file_path.is_file():
        return None
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def resolve_path(raw: str | os.PathLike[str] | None, bases: Iterable[Path]) -> Path | None:
    if raw is None or str(raw).strip() == "":
        return None
    path = Path(raw).expanduser()
    if path.is_absolute():
        return path.resolve()
    for base in bases:
        candidate = (base / path).resolve()
        if candidate.exists():
            return candidate
    return (next(iter(bases)) / path).resolve()


def relative_or_absolute(path: str | os.PathLike[str], root: str | os.PathLike[str]) -> str:
    try:
        return str(Path(path).resolve().relative_to(Path(root).resolve())).replace("\\", "/")
    except ValueError:
        return str(Path(path).resolve())


def stable_id(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", value))


def file_record(path: Path, root: Path) -> dict[str, Any]:
    return {
        "path": relative_or_absolute(path, root),
        "bytes": path.stat().st_size if path.is_file() else 0,
        "sha256": sha256(path),
    }


def collect_case_materials(case: dict[str, Any]) -> list[Any]:
    for key in ("materials", "source_material", "source_materials", "attachments"):
        value = case.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            return [value]
    return []
