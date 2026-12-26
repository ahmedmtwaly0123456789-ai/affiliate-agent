"""Shared helpers for the agents."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

LESSONS_PATH = ROOT / "data" / "lessons.md"
SECRET_RE = re.compile(
    r"(\d{6,}:[A-Za-z0-9_-]{30,}|AIza[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|(?i:bearer)\s+\S+|(?i:(?:key|token|secret))=[^&\s]+)"
)


def redact(text: str) -> str:
    """The repository is public, so strip anything that looks like a credential."""
    return SECRET_RE.sub("[redacted]", text)


def lessons(limit: int = 4000) -> str:
    return LESSONS_PATH.read_text(encoding="utf-8")[-limit:] if LESSONS_PATH.exists() else ""


def parse_json(text: str | None) -> dict:
    cleaned = re.sub(r"^\s*```(?:json)?|```\s*$", "", text or "").strip()
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}
