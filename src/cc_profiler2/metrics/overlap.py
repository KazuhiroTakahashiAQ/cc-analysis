"""C5 サブエージェント文脈重複: 親子で同一file_pathのReadが重複している率と、
サブエージェント間で排他的なファイル集合(spec2 C5)。

parent_ctx_overlap_rate = |spawn_ts以前に親が読んだpath ∩ agentのRead path|
                          / |agentのRead path|
spawn_tsが取れない場合は親の全Readと比較し、overlap_basisで[F]格下げを明示する。
"""

from __future__ import annotations

from datetime import datetime

from cc_profiler2.models import SubagentDetailRow, SubagentRecordV2, TurnV2


def _read_paths_with_ts(turns: list[TurnV2]) -> list[tuple[str, datetime]]:
    paths: list[tuple[str, datetime]] = []
    for turn in turns:
        for call in turn.tool_use_calls:
            if call.tool_name == "Read":
                path = call.input.get("file_path")
                if isinstance(path, str) and path:
                    paths.append((path, turn.timestamp))
    return paths


def _read_paths(turns: list[TurnV2]) -> set[str]:
    return {p for p, _ in _read_paths_with_ts(turns)}


def analyze_subagent_overlap(
    session_id: str,
    parent_turns: list[TurnV2],
    subagents: list[SubagentRecordV2],
) -> tuple[list[SubagentDetailRow], float | None]:
    """戻り値: (subagents.csv行リスト, セッション列subagent_ctx_overlap_rate)。

    セッション列 = 全エージェントの重複Read path数合計 ÷ 全エージェントRead path数合計。
    Read 0件のエージェントは分母に入れない。全員0件ならNone。
    """
    parent_reads = _read_paths_with_ts(parent_turns)
    reads_by_agent: dict[str, set[str]] = {
        sa.agent_id: _read_paths(sa.turns) for sa in subagents
    }

    rows: list[SubagentDetailRow] = []
    overlap_sum = 0
    reads_sum = 0

    for sa in subagents:
        agent_reads = reads_by_agent[sa.agent_id]
        tokens = sum(
            t.usage.cache_read_input_tokens + t.usage.cache_creation_input_tokens
            for t in sa.turns
            if t.role == "assistant"
        )
        other_reads: set[str] = set()
        for other_id, other in reads_by_agent.items():
            if other_id != sa.agent_id:
                other_reads |= other
        parent_all = {p for p, _ in parent_reads}
        exclusive = len(agent_reads - parent_all - other_reads)

        if agent_reads:
            if sa.spawn_ts is not None:
                basis = "spawn_ts"
                parent_before = {p for p, ts in parent_reads if ts < sa.spawn_ts}
            else:
                basis = "all_parent_reads"
                parent_before = parent_all
            overlap_count = len(agent_reads & parent_before)
            rate = overlap_count / len(agent_reads)
            overlap_sum += overlap_count
            reads_sum += len(agent_reads)
        else:
            basis = "spawn_ts" if sa.spawn_ts is not None else "all_parent_reads"
            rate = None

        rows.append(
            SubagentDetailRow(
                session_id=session_id,
                agent_id=sa.agent_id,
                agent_type=sa.agent_type or "",
                turns=len(sa.turns),
                tokens=tokens,
                parent_ctx_overlap_rate=rate,
                exclusive_files=exclusive,
                read_count=len(agent_reads),
                overlap_basis=basis,
            )
        )

    session_rate = (overlap_sum / reads_sum) if reads_sum else None
    return rows, session_rate
