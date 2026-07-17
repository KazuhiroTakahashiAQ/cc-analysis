"""SessionProfileV2(sessions.csv 12.1の1行)と12.2明細行の組み立て。

v1のtop_toolresults/compaction_suspected_eventsはLogicalTurn列を取るため、
TurnV2のbaseを渡して再利用する。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from cc_profiler2.core.metrics.session_metrics import compaction_suspected_events
from cc_profiler2.core.metrics.toolresult_metrics import top_toolresults

from cc_profiler2.config import RunConfigV2
from cc_profiler2.metrics import proxies
from cc_profiler2.metrics.cache_churn import analyze_cache_churn
from cc_profiler2.metrics.error_metrics import analyze_errors
from cc_profiler2.metrics.model_mismatch import model_mismatch_flag
from cc_profiler2.metrics.overlap import analyze_subagent_overlap
from cc_profiler2.metrics.redundant_read import analyze_redundant_reads
from cc_profiler2.metrics.repeat_metrics import repeated_commands_v2
from cc_profiler2.models import (
    ErrorDetailRow,
    RedundantReadRow,
    RepeatedCommandRowV2,
    SessionDataV2,
    SessionProfileV2,
    SubagentDetailRow,
)

_EDIT_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}


@dataclass
class SessionMetricsResult:
    profile: SessionProfileV2
    repeated_rows: list[RepeatedCommandRowV2] = field(default_factory=list)
    subagent_rows: list[SubagentDetailRow] = field(default_factory=list)
    redundant_rows: list[RedundantReadRow] = field(default_factory=list)
    error_rows: list[ErrorDetailRow] = field(default_factory=list)
    is_error_field_missing: int = 0


def _mode_and_changes(values: list[str]) -> tuple[str, int]:
    """最頻値と変化回数(連続する異なる値への遷移数)。"""
    non_empty = [v for v in values if v]
    if not non_empty:
        return "", 0
    mode = Counter(non_empty).most_common(1)[0][0]
    changes = sum(1 for a, b in zip(non_empty, non_empty[1:]) if a != b)
    return mode, changes


def build_session_metrics(
    session: SessionDataV2, config: RunConfigV2
) -> SessionMetricsResult | None:
    turns = session.turns
    if not turns:
        return None

    base_turns = [t.base for t in turns]
    assistant_turns = [t for t in turns if t.role == "assistant"]

    cr_total = sum(t.usage.cache_read_input_tokens for t in assistant_turns)
    cc_total = sum(t.usage.cache_creation_input_tokens for t in assistant_turns)
    throughput = proxies.throughput_tokens(turns)
    newgen = proxies.newgen_tokens(turns)
    hit_rate = (cr_total / (cr_total + cc_total)) if (cr_total + cc_total) else None

    sub_cr = sum(
        t.usage.cache_read_input_tokens
        for sa in session.subagents
        for t in sa.turns
        if t.role == "assistant"
    )
    sub_cc = sum(
        t.usage.cache_creation_input_tokens
        for sa in session.subagents
        for t in sa.turns
        if t.role == "assistant"
    )
    hit_rate_with_sub = (
        (cr_total + sub_cr) / (cr_total + cc_total + sub_cr + sub_cc)
        if (cr_total + cc_total + sub_cr + sub_cc)
        else None
    )

    structural_baseline = (
        assistant_turns[0].usage.cache_creation_input_tokens if assistant_turns else 0
    )
    peak_context = max(
        (t.usage.cache_read_input_tokens for t in assistant_turns), default=0
    )

    all_content = sum(t.base.token_breakdown.total for t in turns)
    tool_result_total = sum(d.tokens for t in turns for d in t.tool_result_details)
    toolresult_share = (tool_result_total / all_content) if all_content else None

    top_results = top_toolresults(session.session_id, base_turns, top_n=1)
    top_tool = top_results[0].tool_name if top_results else None
    top_tokens = top_results[0].tokens if top_results else 0

    repeated_rows = repeated_commands_v2(
        session.session_id, turns, top_n=config.top_n, min_repeat=config.min_repeat
    )
    top_repeated = repeated_rows[0] if repeated_rows else None

    redundant_rows, redundant_total = analyze_redundant_reads(session.session_id, turns)
    error_rows, error_rate, missing_is_error = analyze_errors(
        session.session_id,
        turns,
        retry_window=config.retry_window,
        similarity_threshold=config.similarity_threshold,
    )
    subagent_rows, ctx_overlap_rate = analyze_subagent_overlap(
        session.session_id, turns, session.subagents
    )
    churn = analyze_cache_churn(
        turns, gap_minutes=config.gap_minutes, spike_ratio=config.spike_ratio
    )

    edit_count = sum(
        1 for t in turns for c in t.tool_use_calls if c.tool_name in _EDIT_TOOLS
    )
    if assistant_turns:
        action_turns = sum(
            1
            for t in assistant_turns
            if any(c.tool_name in _EDIT_TOOLS for c in t.tool_use_calls)
        )
        talk_to_action = 1 - (action_turns / len(assistant_turns))
    else:
        talk_to_action = None
    tokens_per_edit = (throughput / edit_count) if edit_count else None

    subagent_tokens = sub_cr + sub_cc

    thinking_tokens = sum(
        t.base.token_breakdown.thinking_text_tokens for t in assistant_turns
    )
    thinking_blocks = sum(
        t.base.token_breakdown.thinking_block_count for t in assistant_turns
    )
    thinking_sig_bytes = sum(
        t.base.token_breakdown.thinking_signature_bytes for t in assistant_turns
    )

    models = sorted({t.model for t in assistant_turns if t.model})
    mismatch = model_mismatch_flag(
        models,
        turn_count=len(turns),
        edit_count=edit_count,
        tool_error_rate=error_rate,
        light_turns=config.light_turns,
    )

    cwd_mode, cwd_changes = _mode_and_changes([t.cwd or "" for t in turns])
    branch_mode, branch_changes = _mode_and_changes([t.git_branch or "" for t in turns])
    versions = [t.base.cc_version for t in turns if t.base.cc_version]
    cc_version = Counter(versions).most_common(1)[0][0] if versions else ""

    start_ts = min(t.timestamp for t in turns)
    end_ts = max(t.timestamp for t in turns)

    profile = SessionProfileV2(
        session_id=session.session_id,
        project=session.project,
        start_ts=start_ts.isoformat(),
        end_ts=end_ts.isoformat(),
        duration_min=(end_ts - start_ts).total_seconds() / 60,
        models=",".join(models),
        turns=len(turns),
        throughput_tokens=throughput,
        newgen_tokens=newgen,
        cache_read_total=cr_total,
        cache_creation_total=cc_total,
        hit_rate_proxy=hit_rate,
        structural_baseline=structural_baseline,
        peak_context_est=peak_context,
        toolresult_token_share=toolresult_share,
        top_toolresult_tool=top_tool,
        top_toolresult_tokens=top_tokens,
        repeated_cmd_top=top_repeated.cmd_key if top_repeated else None,
        repeated_cmd_count=top_repeated.exec_count if top_repeated else 0,
        repeated_cmd_cum_tokens=top_repeated.cum_tokens if top_repeated else 0,
        redundant_read_tokens=redundant_total,
        thinking_tokens_est=thinking_tokens,
        subagent_count=len(session.subagents),
        subagent_tokens_est=subagent_tokens,
        subagent_ctx_overlap_rate=ctx_overlap_rate,
        tool_error_rate=error_rate,
        talk_to_action_ratio=talk_to_action,
        edit_count=edit_count,
        compaction_events=compaction_suspected_events(
            base_turns, config.compaction_drop_ratio
        ),
        cc_churn_turns=churn.cc_churn_turns,
        model_mismatch_flag=mismatch,
        cwd=cwd_mode,
        gitBranch=branch_mode,
        cc_version=cc_version,
        thinking_block_count=thinking_blocks,
        thinking_signature_bytes_est=thinking_sig_bytes,
        hit_rate_proxy_with_subagents=hit_rate_with_sub,
        cwd_change_count=cwd_changes,
        branch_change_count=branch_changes,
        cc_gap_spike_count=churn.cc_gap_spike_count,
        cc_decay_ratio=churn.cc_decay_ratio,
        tokens_per_edit=tokens_per_edit,
    )

    return SessionMetricsResult(
        profile=profile,
        repeated_rows=repeated_rows,
        subagent_rows=subagent_rows,
        redundant_rows=redundant_rows,
        error_rows=error_rows,
        is_error_field_missing=missing_is_error,
    )
