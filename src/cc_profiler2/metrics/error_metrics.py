"""C6 失敗・手戻り: tool_result.is_error比率[P]と、エラー後の
同一tool+類似inputの反復(リトライ連鎖)検出[F](spec2 C6)。

類似度定義(ADR候補: 誤検出リスクあり、単独で結論に使わない):
- Bash: input.command同士のSequenceMatcher.ratio()
- Read/Edit/Write/NotebookEdit: file_path完全一致
- その他: json.dumps(input, sort_keys=True)同士のratio()
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from difflib import SequenceMatcher

from cc_profiler2.models import ErrorDetailRow, TurnV2

_PATH_TOOLS = {"Read", "Edit", "Write", "NotebookEdit", "MultiEdit"}


@dataclass
class _ToolEvent:
    tool_name: str
    input: dict
    is_error: bool
    tokens: int


def _build_events(turns: list[TurnV2]) -> list[_ToolEvent]:
    """tool_useとその結果を突合した時系列イベント列。結果が見つからない
    tool_use(実行中断等)は対象外。"""
    inputs_by_use_id: dict[str, dict] = {}
    for turn in turns:
        for call in turn.tool_use_calls:
            inputs_by_use_id[call.tool_use_id] = call.input

    events: list[_ToolEvent] = []
    for turn in turns:
        for detail in turn.tool_result_details:
            events.append(
                _ToolEvent(
                    tool_name=detail.tool_name,
                    input=inputs_by_use_id.get(detail.tool_use_id, {}),
                    is_error=detail.is_error,
                    tokens=detail.tokens,
                )
            )
    return events


def _similar(a: _ToolEvent, b: _ToolEvent, threshold: float) -> bool:
    if a.tool_name != b.tool_name:
        return False
    if a.tool_name == "Bash":
        cmd_a = a.input.get("command") or ""
        cmd_b = b.input.get("command") or ""
        return SequenceMatcher(None, cmd_a, cmd_b).ratio() >= threshold
    if a.tool_name in _PATH_TOOLS:
        path_a = a.input.get("file_path")
        return path_a is not None and path_a == b.input.get("file_path")
    dump_a = json.dumps(a.input, sort_keys=True, ensure_ascii=False)
    dump_b = json.dumps(b.input, sort_keys=True, ensure_ascii=False)
    return SequenceMatcher(None, dump_a, dump_b).ratio() >= threshold


def analyze_errors(
    session_id: str,
    turns: list[TurnV2],
    retry_window: int,
    similarity_threshold: float,
) -> tuple[list[ErrorDetailRow], float | None, int]:
    """戻り値: (errors.csv行リスト, tool_error_rate, is_errorフィールド欠損結果数)。

    tool_error_rate = エラー結果数 / 全tool_result数(結果0件ならNone)。
    """
    events = _build_events(turns)
    total_results = len(events)
    missing_is_error = sum(
        1
        for turn in turns
        for d in turn.tool_result_details
        if not d.is_error_field_present
    )

    # tool別集計: エラー数・トークン・最長リトライ連鎖
    per_tool: dict[str, dict] = {}

    def bucket(tool: str) -> dict:
        return per_tool.setdefault(
            tool, {"error_count": 0, "retry_loop_len": 0, "tokens": 0}
        )

    consumed_retries: set[int] = set()  # 連鎖の途中エラーを二重起点にしない

    for i, event in enumerate(events):
        if not event.is_error:
            continue
        b = bucket(event.tool_name)
        b["error_count"] += 1
        b["tokens"] += event.tokens
        if i in consumed_retries:
            continue

        # エラー起点からretry_window内の類似イベントを辿り連鎖を延長する
        chain_len = 0
        cursor = i
        while True:
            next_index = None
            for j in range(cursor + 1, min(cursor + 1 + retry_window, len(events))):
                if _similar(events[cursor], events[j], similarity_threshold):
                    next_index = j
                    break
            if next_index is None:
                break
            chain_len += 1
            if events[next_index].is_error:
                # このイベントのトークンはメインループがi=next_indexに到達した際に
                # 加算されるため、ここでは二重計上しない。
                consumed_retries.add(next_index)
                cursor = next_index
            else:
                b["tokens"] += events[next_index].tokens  # 成功で連鎖終端(この分だけ加算)
                break
        b["retry_loop_len"] = max(b["retry_loop_len"], chain_len)

    rows = [
        ErrorDetailRow(
            session_id=session_id,
            tool=tool,
            error_count=data["error_count"],
            retry_loop_len=data["retry_loop_len"],
            tokens=data["tokens"],
        )
        for tool, data in per_tool.items()
    ]
    rows.sort(key=lambda r: r.tokens, reverse=True)

    error_total = sum(r.error_count for r in rows)
    error_rate = (error_total / total_results) if total_results else None
    return rows, error_rate, missing_is_error
