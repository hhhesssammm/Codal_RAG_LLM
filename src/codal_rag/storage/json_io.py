"""UTF-8 JSON artifacts with atomic replacement and strict finite numbers."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any


def load_json(path: str | Path) -> Any:
    path = Path(path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path} (line {exc.lineno})") from exc


def save_json(data: Any, path: str | Path) -> Path:
    path = Path(path)
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path


def digest(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def save_once(data: Any, path: str | Path) -> Path:
    """Publish a complete file exclusively, including under concurrent writers."""
    from uuid import uuid4

    path = Path(path)
    tmp = path.with_name(uuid4().hex + ".tmp")
    try:
        save_json(data, tmp)
        os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path
