"""オーケストレーション。discovery→enrich→窓フィルタ→サブエージェント→
metrics→findings→writers を結線する。

drift検出(detect_drift)はv1のコードをそのまま呼ぶ。SessionProfileV2は
v1 SessionProfileと同名の属性(project/session_id/start_ts/cc_version/
models/structural_baseline)を持つためduck typingで動作する。
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from cc_profiler2.core.discovery import discover_session_files
from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.jsonl_reader import read_jsonl_records
from cc_profiler2.core.metrics.drift import detect_drift
from cc_profiler2.core.models import DriftEvent
from cc_profiler2.core.tokenizer import Tokenizer

from cc_profiler2.config import RunConfigV2
from cc_profiler2.findings.catalog import build_findings
from cc_profiler2.findings.render import render_findings
from cc_profiler2.metrics.aggregate import build_coverage, build_metric_summaries, build_trends
from cc_profiler2.metrics.concentration import build_concentration
from cc_profiler2.metrics.rate_dynamics import (
    ConsumptionEvents,
    build_rate_timeline,
    build_time_clusters,
)
from cc_profiler2.metrics.session_metrics import build_session_metrics
from cc_profiler2.models import (
    ErrorDetailRow,
    RedundantReadRow,
    RepeatedCommandRowV2,
    RunMetaV2,
    SessionProfileV2,
    SubagentDetailRow,
)
from cc_profiler2.session_assembler import assemble_session
from cc_profiler2.writers.aggregate_writer import (
    write_concentration_csv,
    write_coverage_csv,
    write_cross_summary_csv,
    write_rate_timeline_csv,
    write_time_clusters_csv,
    write_trends_csv,
)
from cc_profiler2.writers.csv_writer import write_dataclass_rows
from cc_profiler2.writers.narrative_writer import write_findings_md
from cc_profiler2.writers.schema_writer import write_schema_json


def run(config: RunConfigV2, now: datetime | None = None) -> RunMetaV2:
    now = now or datetime.now(timezone.utc)
    started_at = now.isoformat()

    config.out_dir.mkdir(parents=True, exist_ok=True)

    issues = IssueCollector()
    tokenizer = Tokenizer(config.tokenizer_encoding)
    window_start = now - timedelta(days=config.days)

    discovered = discover_session_files(config.projects_root, config.project_filters)

    profiles: list[SessionProfileV2] = []
    all_repeated_rows: list[RepeatedCommandRowV2] = []
    all_subagent_rows: list[SubagentDetailRow] = []
    all_redundant_rows: list[RedundantReadRow] = []
    all_error_rows: list[ErrorDetailRow] = []
    unresolved_agent_ids: list[str] = []
    events = ConsumptionEvents()

    files_read = 0
    sessions_excluded_empty_window = 0
    subagent_meta_missing = 0
    is_error_field_missing_results = 0

    for item in discovered:
        raw_records = list(read_jsonl_records(item.session_file, issues))
        files_read += 1

        session_id = item.session_file.stem
        session_data, unresolved = assemble_session(
            session_id=session_id,
            project=item.project,
            session_file=item.session_file,
            raw_records=raw_records,
            tokenizer=tokenizer,
            issues=issues,
            config=config,
        )
        unresolved_agent_ids.extend(unresolved)

        session_data.turns = [
            t for t in session_data.turns if window_start <= t.timestamp <= now
        ]
        if not session_data.turns:
            sessions_excluded_empty_window += 1
            continue

        result = build_session_metrics(session_data, config)
        if result is None:
            sessions_excluded_empty_window += 1
            continue

        profiles.append(result.profile)
        all_repeated_rows.extend(result.repeated_rows)
        all_subagent_rows.extend(result.subagent_rows)
        all_redundant_rows.extend(result.redundant_rows)
        all_error_rows.extend(result.error_rows)
        is_error_field_missing_results += result.is_error_field_missing

        events.add_turns(session_data.turns)
        for sa in session_data.subagents:
            events.add_turns(sa.turns)

    subagent_meta_missing = issues.count("subagent_meta_missing")

    date_range = [
        (window_start + timedelta(days=offset)).date()
        for offset in range((now.date() - window_start.date()).days + 1)
    ]

    metric_summaries = build_metric_summaries(profiles)
    trends = build_trends(profiles)
    coverage = build_coverage(profiles, date_range)
    concentration = build_concentration(profiles, all_repeated_rows, config.top_k)
    rate_timeline = build_rate_timeline(events, config.rolling_hours)
    time_clusters = build_time_clusters(events)
    drift_events = detect_drift(profiles, config.drift_threshold)

    findings = build_findings(
        profiles=profiles,
        repeated_rows=all_repeated_rows,
        subagent_rows=all_subagent_rows,
        redundant_rows=all_redundant_rows,
        error_rows=all_error_rows,
        concentration_rows=concentration,
        config=config,
    )
    findings_text = render_findings(findings)

    write_dataclass_rows(config.out_dir / "sessions.csv", profiles, SessionProfileV2)
    write_dataclass_rows(
        config.out_dir / "repeated_commands.csv", all_repeated_rows, RepeatedCommandRowV2
    )
    write_dataclass_rows(config.out_dir / "subagents.csv", all_subagent_rows, SubagentDetailRow)
    write_dataclass_rows(
        config.out_dir / "redundant_reads.csv", all_redundant_rows, RedundantReadRow
    )
    write_dataclass_rows(config.out_dir / "errors.csv", all_error_rows, ErrorDetailRow)
    write_cross_summary_csv(config.out_dir / "cross_summary.csv", metric_summaries)
    write_trends_csv(config.out_dir / "trends.csv", trends)
    write_coverage_csv(config.out_dir / "coverage.csv", coverage)
    write_concentration_csv(config.out_dir / "concentration.csv", concentration)
    write_rate_timeline_csv(config.out_dir / "rate_timeline.csv", rate_timeline)
    write_time_clusters_csv(config.out_dir / "time_clusters.csv", time_clusters)
    write_dataclass_rows(config.out_dir / "drift_log.csv", drift_events, DriftEvent)
    write_findings_md(config.out_dir / "findings.md", findings_text)
    write_schema_json(
        config.out_dir / "schema.json",
        row_counts={
            "sessions.csv": len(profiles),
            "repeated_commands.csv": len(all_repeated_rows),
            "subagents.csv": len(all_subagent_rows),
            "redundant_reads.csv": len(all_redundant_rows),
            "errors.csv": len(all_error_rows),
            "cross_summary.csv": len(metric_summaries),
            "trends.csv": len(trends),
            "coverage.csv": len(coverage),
            "concentration.csv": len(concentration),
            "rate_timeline.csv": len(rate_timeline),
            "time_clusters.csv": len(time_clusters),
            "drift_log.csv": len(drift_events),
        },
    )

    run_meta = RunMetaV2(
        started_at=started_at,
        finished_at=datetime.now(timezone.utc).isoformat(),
        files_discovered=len(discovered),
        files_read=files_read,
        lines_skipped=len(issues.issues),
        sessions_emitted=len(profiles),
        sessions_excluded_empty_window=sessions_excluded_empty_window,
        unresolved_agent_ids=unresolved_agent_ids,
        subagent_meta_missing=subagent_meta_missing,
        is_error_field_missing_results=is_error_field_missing_results,
        tokenizer_encoding=config.tokenizer_encoding,
        tokenizer_fallback_used=tokenizer.fallback_used,
        proxy_primary=config.proxy,
        issues=issues.as_dicts(),
    )
    with (config.out_dir / "run_meta.json").open("w", encoding="utf-8") as fh:
        json.dump(run_meta.__dict__, fh, ensure_ascii=False, indent=2, default=str)

    return run_meta
