"""v2専用dataclass定義。spec2 12.1〜12.4に対応。

v1のLogicalTurnは合成(TurnV2.base)で抱え、v1に無い素データ
(tool_result本文・is_error・cwd/gitBranch)をv2側フィールドで補う。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from cc_profiler2.core.models import LogicalTurn


@dataclass
class ToolResultDetail:
    """tool_result 1件の完全情報。C6(is_error)/C7(content_hash)/
    output_diff_score(content_text)の素データ。

    content_hashは切詰め前の全文で計算し、content_textはdiff用に
    上限文字数で切詰めて保持する。
    """

    tool_use_id: str
    tool_name: str  # セッション全tool_useマップから解決。不明時 "unknown"
    tokens: int
    is_error: bool
    is_error_field_present: bool  # is_errorフィールド自体の有無(欠損時はF格下げ判断用)
    content_hash: str
    content_text: str
    timestamp: datetime
    turn_index: int = -1  # セッション内LogicalTurnのindex(後段で付与)


@dataclass
class TurnV2:
    """v1 LogicalTurnに、spec2新指標が要求する素データを合成したターン。"""

    base: LogicalTurn
    cwd: str | None = None
    git_branch: str | None = None
    tool_result_details: list[ToolResultDetail] = field(default_factory=list)

    # baseへの委譲プロパティ(頻用フィールドのみ)
    @property
    def timestamp(self) -> datetime:
        return self.base.timestamp

    @property
    def role(self) -> str:
        return self.base.role

    @property
    def model(self) -> str | None:
        return self.base.model

    @property
    def usage(self):
        return self.base.usage

    @property
    def tool_use_calls(self):
        return self.base.tool_use_calls


@dataclass
class SubagentRecordV2:
    """subagents/agent-<id>.{jsonl,meta.json} 由来(ADR-0009方式をv2でも継承)。"""

    agent_id: str
    agent_type: str | None
    description: str | None
    tool_use_id: str | None
    spawn_depth: int | None
    turns: list[TurnV2] = field(default_factory=list)
    spawn_ts: datetime | None = None  # 親側toolUseResult行のtimestamp


@dataclass
class SessionDataV2:
    """1セッションの組み立て結果。metrics各モジュールへの入力。"""

    session_id: str
    project: str
    file_path: str
    turns: list[TurnV2] = field(default_factory=list)
    subagents: list[SubagentRecordV2] = field(default_factory=list)


@dataclass
class SessionProfileV2:
    """sessions.csv(spec2 12.1)の1行。列順はspec2の列リストに厳密一致させ、
    末尾にv2拡張列(schema.jsonでextensionと明示)を置く。"""

    session_id: str
    project: str
    start_ts: str
    end_ts: str
    duration_min: float
    models: str
    turns: int
    throughput_tokens: int  # CR+CC(スループット系プロキシ)
    newgen_tokens: int  # CC+uncached_est(新規生成系プロキシ)
    cache_read_total: int
    cache_creation_total: int
    hit_rate_proxy: float | None
    structural_baseline: int
    peak_context_est: int
    toolresult_token_share: float | None
    top_toolresult_tool: str | None
    top_toolresult_tokens: int
    repeated_cmd_top: str | None
    repeated_cmd_count: int
    repeated_cmd_cum_tokens: int
    redundant_read_tokens: int
    thinking_tokens_est: int
    subagent_count: int
    subagent_tokens_est: int
    subagent_ctx_overlap_rate: float | None
    tool_error_rate: float | None
    talk_to_action_ratio: float | None
    edit_count: int
    compaction_events: int  # 実体はCR急減プロキシ(ADR-0005継承、schema.jsonで[P]明示)
    cc_churn_turns: int
    model_mismatch_flag: str
    cwd: str
    gitBranch: str
    cc_version: str
    # --- v2拡張列(spec2 12.1に無い補助列) ---
    thinking_block_count: int = 0
    thinking_signature_bytes_est: int = 0
    hit_rate_proxy_with_subagents: float | None = None
    cwd_change_count: int = 0
    branch_change_count: int = 0
    cc_gap_spike_count: int = 0
    cc_decay_ratio: float | None = None  # 後半CC/(CR+1)平均 ÷ 前半平均(C8支持判断)
    tokens_per_edit: float | None = None  # (CR+CC)/edit_count(効率レンズ)


@dataclass
class RepeatedCommandRowV2:
    """repeated_commands.csv(spec2 12.2)の1行。output_diff_score付き。"""

    session_id: str
    cmd_key: str
    example_command: str
    exec_count: int
    cum_tokens: int
    avg_tokens: float
    output_diff_score: float | None  # 1-mean(SequenceMatcher.ratio)。0近傍=毎回同一ログ


@dataclass
class SubagentDetailRow:
    """subagents.csv(spec2 12.2)の1行。"""

    session_id: str
    agent_id: str
    agent_type: str
    turns: int
    tokens: int  # サブエージェント帰属 CR+CC
    parent_ctx_overlap_rate: float | None
    exclusive_files: int
    read_count: int
    overlap_basis: str  # "spawn_ts" | "all_parent_reads"(spawn_ts不明時のF格下げ明示)


@dataclass
class RedundantReadRow:
    """redundant_reads.csv(spec2 12.2)の1行。"""

    session_id: str
    file_path: str
    read_count: int
    redundant_count: int
    reloaded_tokens: int
    justified_count: int  # 編集後/内容変化後の正当な再読(反証側)


@dataclass
class ErrorDetailRow:
    """errors.csv(spec2 12.2)の1行。"""

    session_id: str
    tool: str
    error_count: int
    retry_loop_len: int  # 最長リトライ連鎖
    tokens: int  # エラー結果+リトライ結果のトークン合計


@dataclass
class MetricSummaryRowV2:
    """cross_summary.csv(spec2 12.3)の1行: 指標1つの分布要約+合計。"""

    metric: str
    reliability: str  # R/P/F
    median: float
    mean: float
    min: float
    max: float
    p90: float
    total: float
    session_count: int


@dataclass
class TrendRow:
    """trends.csv(spec2 12.3)の1行: 日次/週次トレンド。"""

    period_type: str  # "daily" | "weekly"
    period: str  # "2026-07-08" | "2026-W27"
    metric: str
    median: float
    session_count: int


@dataclass
class CoverageRowV2:
    date: str
    session_count: int


@dataclass
class ConcentrationRow:
    """concentration.csv(spec2 §0)の1行: パレート占有率。"""

    dimension: str  # "session" | "command"
    proxy: str  # "throughput" | "newgen"
    k: int
    top_share: float  # 上位k件の占有率(0〜1)
    top_keys: str  # 上位k件のsession_id/cmd_key(セミコロン区切り)
    total_tokens: int


@dataclass
class RateTimelineRow:
    """rate_timeline.csv(spec2 §10)の1行: 1時間バケット×ローリング和。"""

    bucket_ts: str  # バケット終端(ISO8601, UTC)
    throughput_rolling: int
    newgen_rolling: int
    throughput_peak_ratio: float  # 期間内最大値に対する相対値(上限%は非目標)
    newgen_peak_ratio: float


@dataclass
class TimeClusterRow:
    """time_clusters.csv(spec2 §10)の1行: 時間帯/曜日クラスタ。"""

    cluster_type: str  # "hour_of_day" | "weekday"
    key: str  # "00".."23" | "Mon".."Sun"
    throughput_tokens: int
    newgen_tokens: int
    turn_count: int


@dataclass
class FindingBlock:
    """findings.md(spec2 12.4)の1ブロック: 三点セット。

    spec2 §7: 記述・支持・反証・交絡を必ず組で出す。反証・交絡が
    未評価の候補はstatusで「未確定」を明示する。
    """

    candidate_id: str  # "C1a".."C9" | "S0"(集中度) 等
    title: str
    session_id: str | None  # Noneなら横断ブロック
    date: str
    project: str
    description: list[str] = field(default_factory=list)  # 記述指標(タグ付き)
    supports: list[str] = field(default_factory=list)
    refutes: list[str] = field(default_factory=list)
    confounds: list[str] = field(default_factory=list)
    status: str = "未確定"  # "候補" | "反証あり" | "未確定(要目視)" 等
    note: str = ""  # 「→ 断定しない。…」行


@dataclass
class RunMetaV2:
    """run_meta.json。監査ログ(fail-soft方針の裏付け)。"""

    started_at: str
    finished_at: str | None = None
    spec_version: str = "2.0"
    files_discovered: int = 0
    files_read: int = 0
    lines_skipped: int = 0
    sessions_emitted: int = 0
    sessions_excluded_empty_window: int = 0
    unresolved_agent_ids: list[str] = field(default_factory=list)
    subagent_meta_missing: int = 0
    is_error_field_missing_results: int = 0
    tokenizer_encoding: str = ""
    tokenizer_fallback_used: bool = False
    proxy_primary: str = "both"
    issues: list[dict] = field(default_factory=list)
