"""schema.json(ADR-0010方式のv2版)。全CSVの列メタ+信頼度タグ+行数を別出しする。"""

from __future__ import annotations

import json
from pathlib import Path

from cc_profiler2 import schema_meta

_FILE_METAS = {
    "sessions.csv": schema_meta.SESSIONS_CSV,
    "repeated_commands.csv": schema_meta.REPEATED_COMMANDS_CSV,
    "subagents.csv": schema_meta.SUBAGENTS_CSV,
    "redundant_reads.csv": schema_meta.REDUNDANT_READS_CSV,
    "errors.csv": schema_meta.ERRORS_CSV,
    "cross_summary.csv": schema_meta.CROSS_SUMMARY_CSV,
    "trends.csv": schema_meta.TRENDS_CSV,
    "coverage.csv": schema_meta.COVERAGE_CSV,
    "concentration.csv": schema_meta.CONCENTRATION_CSV,
    "rate_timeline.csv": schema_meta.RATE_TIMELINE_CSV,
    "time_clusters.csv": schema_meta.TIME_CLUSTERS_CSV,
    "drift_log.csv": schema_meta.DRIFT_LOG_CSV,
}


def write_schema_json(path: Path, row_counts: dict[str, int]) -> None:
    files = {
        name: {**meta, "row_count": row_counts.get(name, 0)}
        for name, meta in _FILE_METAS.items()
    }
    payload = {
        "spec_version": "2.0",
        "reliability_legend": {
            "R": "正確(信頼できるusageフィールド or 自前トークン化)",
            "P": "プロキシ(方向は正しいが課金実額ではない)",
            "F": "ヒューリスティック(誤差大。単独で結論に使わない)",
            "X": "JSONL外(本ツールでは取得不能)",
        },
        "findings.md": schema_meta.FINDINGS_MD,
        "run_meta.json": schema_meta.RUN_META_JSON,
        "files": files,
        "reading_order_hint": schema_meta.READING_ORDER_HINT,
    }
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
