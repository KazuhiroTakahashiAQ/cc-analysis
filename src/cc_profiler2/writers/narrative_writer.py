"""findings.md書込み。"""

from __future__ import annotations

from pathlib import Path


def write_findings_md(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
