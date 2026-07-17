"""12.3横断集計群のCSV出力。"""

from __future__ import annotations

from pathlib import Path

from cc_profiler2.models import (
    ConcentrationRow,
    CoverageRowV2,
    MetricSummaryRowV2,
    RateTimelineRow,
    TimeClusterRow,
    TrendRow,
)
from cc_profiler2.writers.csv_writer import write_dataclass_rows


def write_cross_summary_csv(path: Path, rows: list[MetricSummaryRowV2]) -> None:
    write_dataclass_rows(path, rows, MetricSummaryRowV2)


def write_trends_csv(path: Path, rows: list[TrendRow]) -> None:
    write_dataclass_rows(path, rows, TrendRow)


def write_coverage_csv(path: Path, rows: list[CoverageRowV2]) -> None:
    write_dataclass_rows(path, rows, CoverageRowV2)


def write_concentration_csv(path: Path, rows: list[ConcentrationRow]) -> None:
    write_dataclass_rows(path, rows, ConcentrationRow)


def write_rate_timeline_csv(path: Path, rows: list[RateTimelineRow]) -> None:
    write_dataclass_rows(path, rows, RateTimelineRow)


def write_time_clusters_csv(path: Path, rows: list[TimeClusterRow]) -> None:
    write_dataclass_rows(path, rows, TimeClusterRow)
