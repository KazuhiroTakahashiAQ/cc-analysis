"""12.3 横断集計: 各記述指標の分布要約+合計(cross_summary.csv)、
日次/週次トレンド(trends.csv)、カバレッジ(coverage.csv)。

分布要約は数値列すべてを対象とし、信頼度タグはschema_metaの定義と一致させる。
トレンド対象はspec2 12.3指定の hit_rate_proxy / structural_baseline /
toolresult_token_share。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime

from cc_profiler2.models import (
    CoverageRowV2,
    MetricSummaryRowV2,
    SessionProfileV2,
    TrendRow,
)

# (指標名, 取得関数, 信頼度タグ)
_METRIC_DEFS: list[tuple[str, Callable[[SessionProfileV2], float | None], str]] = [
    ("throughput_tokens", lambda p: float(p.throughput_tokens), "R"),
    ("newgen_tokens", lambda p: float(p.newgen_tokens), "P"),
    ("cache_read_total", lambda p: float(p.cache_read_total), "R"),
    ("cache_creation_total", lambda p: float(p.cache_creation_total), "R"),
    ("hit_rate_proxy", lambda p: p.hit_rate_proxy, "R"),
    ("structural_baseline", lambda p: float(p.structural_baseline), "P"),
    ("peak_context_est", lambda p: float(p.peak_context_est), "P"),
    ("toolresult_token_share", lambda p: p.toolresult_token_share, "P"),
    ("repeated_cmd_cum_tokens", lambda p: float(p.repeated_cmd_cum_tokens), "R"),
    ("redundant_read_tokens", lambda p: float(p.redundant_read_tokens), "R"),
    ("thinking_tokens_est", lambda p: float(p.thinking_tokens_est), "P"),
    ("subagent_tokens_est", lambda p: float(p.subagent_tokens_est), "R"),
    ("subagent_ctx_overlap_rate", lambda p: p.subagent_ctx_overlap_rate, "P"),
    ("tool_error_rate", lambda p: p.tool_error_rate, "P"),
    ("talk_to_action_ratio", lambda p: p.talk_to_action_ratio, "R"),
    ("tokens_per_edit", lambda p: p.tokens_per_edit, "P"),
    ("compaction_events", lambda p: float(p.compaction_events), "P"),
    ("cc_churn_turns", lambda p: float(p.cc_churn_turns), "R"),
    ("cc_gap_spike_count", lambda p: float(p.cc_gap_spike_count), "R"),
    ("duration_min", lambda p: p.duration_min, "R"),
    ("turns", lambda p: float(p.turns), "R"),
]

_TREND_METRICS = ["hit_rate_proxy", "structural_baseline", "toolresult_token_share"]


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    k = (len(sorted_values) - 1) * pct
    lower = int(k)
    upper = min(lower + 1, len(sorted_values) - 1)
    if lower == upper:
        return sorted_values[lower]
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * (k - lower)


def build_metric_summaries(
    profiles: list[SessionProfileV2],
) -> list[MetricSummaryRowV2]:
    summaries: list[MetricSummaryRowV2] = []
    for name, getter, reliability in _METRIC_DEFS:
        values = sorted(v for p in profiles if (v := getter(p)) is not None)
        if not values:
            continue
        summaries.append(
            MetricSummaryRowV2(
                metric=name,
                reliability=reliability,
                median=percentile(values, 0.5),
                mean=sum(values) / len(values),
                min=values[0],
                max=values[-1],
                p90=percentile(values, 0.9),
                total=sum(values),
                session_count=len(values),
            )
        )
    return summaries


def _getter(metric: str) -> Callable[[SessionProfileV2], float | None]:
    for name, getter, _ in _METRIC_DEFS:
        if name == metric:
            return getter
    raise KeyError(metric)


def build_trends(profiles: list[SessionProfileV2]) -> list[TrendRow]:
    rows: list[TrendRow] = []
    for period_type in ("daily", "weekly"):
        by_period: dict[str, list[SessionProfileV2]] = {}
        for p in profiles:
            ts = datetime.fromisoformat(p.start_ts)
            if period_type == "daily":
                key = ts.date().isoformat()
            else:
                iso = ts.isocalendar()
                key = f"{iso.year}-W{iso.week:02d}"
            by_period.setdefault(key, []).append(p)

        for period in sorted(by_period):
            group = by_period[period]
            for metric in _TREND_METRICS:
                getter = _getter(metric)
                values = sorted(v for p in group if (v := getter(p)) is not None)
                if not values:
                    continue
                rows.append(
                    TrendRow(
                        period_type=period_type,
                        period=period,
                        metric=metric,
                        median=percentile(values, 0.5),
                        session_count=len(values),
                    )
                )
    return rows


def build_coverage(
    profiles: list[SessionProfileV2], date_range: list[date]
) -> list[CoverageRowV2]:
    counts: dict[str, int] = {}
    for p in profiles:
        day = p.start_ts[:10]
        counts[day] = counts.get(day, 0) + 1
    return [
        CoverageRowV2(date=d.isoformat(), session_count=counts.get(d.isoformat(), 0))
        for d in date_range
    ]
