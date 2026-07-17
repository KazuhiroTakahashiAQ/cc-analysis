"""dataclass行→CSVの汎用出力(v1 csv_writer._write_dataclass_rowsと同義の再実装)。"""

from __future__ import annotations

import csv
from dataclasses import asdict, fields
from pathlib import Path


def write_dataclass_rows(path: Path, rows: list, dataclass_type) -> None:
    fieldnames = [f.name for f in fields(dataclass_type)]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))
