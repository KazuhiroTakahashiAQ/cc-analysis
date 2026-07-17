"""全dataclass定義。design.md 3.3節に対応。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


@dataclass
class UsageSnapshot:
    """1論理レコード代表の usage 値(決定1: 重複行の代表1行から採用)。"""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass
class TokenBreakdown:
    """本文由来トークンのcontent種別別内訳(決定3,12)。"""

    text_tokens: int = 0
    thinking_text_tokens: int = 0
    tool_use_tokens: int = 0
    tool_result_tokens: int = 0
    thinking_block_count: int = 0
    thinking_signature_bytes: int = 0

    @property
    def total(self) -> int:
        return (
            self.text_tokens
            + self.thinking_text_tokens
            + self.tool_use_tokens
            + self.tool_result_tokens
        )


@dataclass
class ToolUseCall:
    tool_use_id: str
    tool_name: str
    input: dict
    tokens: int = 0


@dataclass
class ToolResultBlock:
    tool_use_id: str
    tool_name: str | None
    tokens: int = 0


@dataclass
class LogicalTurn:
    """決定1で畳み込んだ1論理レコード。requestIdまたはuuid単位。"""

    logical_id: str
    uuid: str
    timestamp: datetime
    role: str
    model: str | None
    cc_version: str | None
    usage: UsageSnapshot
    token_breakdown: TokenBreakdown
    tool_use_calls: list[ToolUseCall] = field(default_factory=list)
    tool_results: list[ToolResultBlock] = field(default_factory=list)
    raw_line_count: int = 1


@dataclass
class SubagentRecord:
    """系統2(別ファイル + toolUseResult.agentId)のみサポート(ADR-0008)。"""

    agent_id: str
    agent_type: str | None
    turns: list[LogicalTurn] = field(default_factory=list)


@dataclass
class SessionRecord:
    session_id: str
    project: str
    file_path: str
    turns: list[LogicalTurn] = field(default_factory=list)
    subagent_sessions: list[SubagentRecord] = field(default_factory=list)


@dataclass
class SessionProfile:
    """7.1(sessions.csv)の1行。"""

    session_id: str
    project: str
    start_ts: str
    end_ts: str
    duration_min: float
    models: str
    turns: int
    hit_rate_proxy: float | None
    hit_rate_proxy_with_subagents: float | None
    hit_rate_strict: float | None
    cache_read_total: int
    cache_creation_total: int
    structural_baseline: int
    peak_context_est: int
    toolresult_token_share: float | None
    top_toolresult_tool: str | None
    top_toolresult_tokens: int
    repeated_cmd_top: str | None
    repeated_cmd_count: int
    repeated_cmd_cum_tokens: int
    thinking_block_count: int
    thinking_signature_bytes_est: int
    thinking_text_tokens_est: int
    subagent_count: int
    subagent_tokens_est: int
    compaction_suspected_events: int
    cc_version: str


@dataclass
class RepeatedCommandRow:
    """7.1b(repeated_commands.csv)の1行。"""

    session_id: str
    cmd_key: str
    example_command: str
    exec_count: int
    cum_tokens: int
    avg_tokens: float


@dataclass
class ToolResultTopRow:
    """H1a(最大tool_result)の1行。session_metricsが内部で使い、7.1の
    top_toolresult_tool/top_toolresult_tokens に集約される。"""

    session_id: str
    tool_name: str
    tokens: int
    turn_index: int


@dataclass
class DriftEvent:
    """environment_drift_log(決定6)の1行。"""

    project: str
    session_id: str
    timestamp: str
    field_name: Literal["model", "cc_version", "structural_baseline"]
    old_value: str
    new_value: str
    ratio_change: float | None = None


@dataclass
class MetricSummaryRow:
    """cross_summary.csv の1行: 指標1つの分布要約。"""

    metric: str
    median: float
    mean: float
    min: float
    max: float
    p90: float
    dominant_driver_session_count: int = 0


@dataclass
class CoverageRow:
    """coverage.csv の1行: 日付ごとのセッション有無。"""

    date: str
    session_count: int


@dataclass
class CrossSessionReport:
    """7.2横断集計の集約結果。writersが複数CSVに分解する。"""

    metric_summaries: list[MetricSummaryRow] = field(default_factory=list)
    coverage: list[CoverageRow] = field(default_factory=list)
    dominant_driver_by_session: dict[str, str] = field(default_factory=dict)
    outlier_sessions_by_metric: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class RunMeta:
    """run_meta.json の内容。監査ログ。"""

    started_at: str
    finished_at: str | None = None
    files_discovered: int = 0
    files_read: int = 0
    lines_skipped: int = 0
    sessions_emitted: int = 0
    sessions_excluded_empty_window: int = 0
    unresolved_agent_ids: list[str] = field(default_factory=list)
    tokenizer_encoding: str = ""
    tokenizer_fallback_used: bool = False
    issues: list[dict] = field(default_factory=list)
