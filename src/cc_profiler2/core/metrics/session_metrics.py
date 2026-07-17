"""SessionProfile(7.1の1行)計算。design.md 2章の決定2,3,7,12,13を実装する。"""

from __future__ import annotations

from collections import Counter

from cc_profiler2.core.metrics.toolresult_metrics import repeated_commands, top_toolresults
from cc_profiler2.core.models import LogicalTurn, SessionProfile, SubagentRecord

DEFAULT_COMPACTION_DROP_RATIO = 0.4


def _content_total_tokens(turn: LogicalTurn) -> int:
    return turn.token_breakdown.total


def compaction_suspected_events(
    turns: list[LogicalTurn], drop_ratio: float = DEFAULT_COMPACTION_DROP_RATIO
) -> int:
    """決定13/ADR-0005: 前ターン比でCRが閾値以下に急減した回数。
    model変化と同時に起きたCR急減はモデル切替起因の可能性が高いため除外する。"""
    assistant_turns = [t for t in turns if t.role == "assistant"]
    count = 0
    prev_cr: int | None = None
    prev_model: str | None = None
    for turn in assistant_turns:
        cr = turn.usage.cache_read_input_tokens
        if prev_cr is not None and prev_cr > 0 and turn.model == prev_model:
            if cr <= prev_cr * drop_ratio:
                count += 1
        prev_cr = cr
        prev_model = turn.model
    return count


def build_profile(
    session_id: str,
    project: str,
    turns: list[LogicalTurn],
    subagent_sessions: list[SubagentRecord],
    top_n: int,
    min_repeat: int,
    compaction_drop_ratio: float,
) -> SessionProfile | None:
    if not turns:
        return None

    assistant_turns = [t for t in turns if t.role == "assistant"]
    user_turns = [t for t in turns if t.role == "user"]

    cr_total = sum(t.usage.cache_read_input_tokens for t in assistant_turns)
    cc_total = sum(t.usage.cache_creation_input_tokens for t in assistant_turns)
    uncached_est = sum(_content_total_tokens(t) for t in user_turns)

    sub_cr = sum(
        t.usage.cache_read_input_tokens for sa in subagent_sessions for t in sa.turns
    )
    sub_cc = sum(
        t.usage.cache_creation_input_tokens for sa in subagent_sessions for t in sa.turns
    )
    subagent_content_tokens = sum(
        _content_total_tokens(t) for sa in subagent_sessions for t in sa.turns
    )
    subagent_tokens_est = sub_cr + sub_cc + subagent_content_tokens

    hit_rate_proxy = (cr_total / (cr_total + cc_total)) if (cr_total + cc_total) else None
    hit_rate_proxy_with_subagents = (
        (cr_total + sub_cr) / (cr_total + cc_total + sub_cr + sub_cc)
        if (cr_total + cc_total + sub_cr + sub_cc)
        else None
    )
    hit_rate_strict = (
        cr_total / (cr_total + cc_total + uncached_est)
        if (cr_total + cc_total + uncached_est)
        else None
    )

    structural_baseline = assistant_turns[0].usage.cache_creation_input_tokens if assistant_turns else 0
    peak_context_est = max((t.usage.cache_read_input_tokens for t in assistant_turns), default=0)

    all_content_tokens = sum(_content_total_tokens(t) for t in turns)
    tool_result_tokens_total = sum(
        result.tokens for t in turns for result in t.tool_results
    )
    toolresult_token_share = (
        tool_result_tokens_total / all_content_tokens if all_content_tokens else None
    )

    top_results = top_toolresults(session_id, turns, top_n=1)
    top_tool = top_results[0].tool_name if top_results else None
    top_tokens = top_results[0].tokens if top_results else 0

    repeated = repeated_commands(session_id, turns, top_n=top_n, min_repeat=min_repeat)
    top_repeated = repeated[0] if repeated else None

    thinking_block_count = sum(t.token_breakdown.thinking_block_count for t in assistant_turns)
    thinking_signature_bytes_est = sum(
        t.token_breakdown.thinking_signature_bytes for t in assistant_turns
    )
    thinking_text_tokens_est = sum(
        t.token_breakdown.thinking_text_tokens for t in assistant_turns
    )

    models = sorted({t.model for t in assistant_turns if t.model})
    versions = [t.cc_version for t in turns if t.cc_version]
    cc_version = Counter(versions).most_common(1)[0][0] if versions else ""

    start_ts = min(t.timestamp for t in turns)
    end_ts = max(t.timestamp for t in turns)
    duration_min = (end_ts - start_ts).total_seconds() / 60

    return SessionProfile(
        session_id=session_id,
        project=project,
        start_ts=start_ts.isoformat(),
        end_ts=end_ts.isoformat(),
        duration_min=duration_min,
        models=",".join(models),
        turns=len(turns),
        hit_rate_proxy=hit_rate_proxy,
        hit_rate_proxy_with_subagents=hit_rate_proxy_with_subagents,
        hit_rate_strict=hit_rate_strict,
        cache_read_total=cr_total,
        cache_creation_total=cc_total,
        structural_baseline=structural_baseline,
        peak_context_est=peak_context_est,
        toolresult_token_share=toolresult_token_share,
        top_toolresult_tool=top_tool,
        top_toolresult_tokens=top_tokens,
        repeated_cmd_top=top_repeated.cmd_key if top_repeated else None,
        repeated_cmd_count=top_repeated.exec_count if top_repeated else 0,
        repeated_cmd_cum_tokens=top_repeated.cum_tokens if top_repeated else 0,
        thinking_block_count=thinking_block_count,
        thinking_signature_bytes_est=thinking_signature_bytes_est,
        thinking_text_tokens_est=thinking_text_tokens_est,
        subagent_count=len(subagent_sessions),
        subagent_tokens_est=subagent_tokens_est,
        compaction_suspected_events=compaction_suspected_events(turns, compaction_drop_ratio),
        cc_version=cc_version,
    )
