"""v1 mergeの畳み込みをそのまま使い、v1が捨てる素データを同じ生レコード
グループから追加抽出してTurnV2に合成する境界モジュール。

v1のfold_group_into_turnはtool_resultをトークン数のみに落とすため、
C6(is_error)/C7(contentハッシュ)/output_diff_score(本文)/12.1列(cwd/gitBranch)
はここで二周目の走査で拾う。v1コードは無変更。
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

from cc_profiler2.core.merge import fold_group_into_turn, group_records
from cc_profiler2.core.tokenizer import Tokenizer

from cc_profiler2.models import ToolResultDetail, TurnV2

# diff計算用に保持する本文の上限文字数。ハッシュは切詰め前の全文で計算する。
CONTENT_TEXT_MAX_CHARS = 50_000


def extract_tool_result_text(content) -> str:
    """tool_result.contentからテキストを抽出する(v1 merge._extract_tool_result_text
    と同義の再実装。アンダースコアAPIへの依存を作らない)。"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
        return "".join(parts)
    return ""


def _first_non_null(group: list[dict], key: str) -> str | None:
    for record in group:
        value = record.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def enrich_turns(raw_records: Iterable[dict], tokenizer: Tokenizer) -> list[TurnV2]:
    """生レコード群をv1のグルーピング+畳み込みに通し、TurnV2列を返す。

    tool_result.contentのみをトークン化・本文保持の対象とし、
    toolUseResultは使わない(v1決定10の継承)。
    """
    turns: list[TurnV2] = []

    for group in group_records(raw_records):
        base = fold_group_into_turn(group, tokenizer)

        details: list[ToolResultDetail] = []
        for record in group:
            content = record.get("message", {}).get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "tool_result":
                    continue
                text = extract_tool_result_text(block.get("content"))
                is_error_present = "is_error" in block
                details.append(
                    ToolResultDetail(
                        tool_use_id=block.get("tool_use_id", ""),
                        tool_name="unknown",
                        tokens=tokenizer.count(text),
                        is_error=bool(block.get("is_error")),
                        is_error_field_present=is_error_present,
                        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                        content_text=text[:CONTENT_TEXT_MAX_CHARS],
                        timestamp=base.timestamp,
                    )
                )

        turns.append(
            TurnV2(
                base=base,
                cwd=_first_non_null(group, "cwd"),
                git_branch=_first_non_null(group, "gitBranch"),
                tool_result_details=details,
            )
        )

    turns.sort(key=lambda t: t.base.timestamp)
    _resolve_tool_names(turns)
    return turns


def _resolve_tool_names(turns: list[TurnV2]) -> None:
    """tool_use_id -> tool_name をセッション全体から構築し、
    ToolResultDetail.tool_nameとturn_indexを埋める。"""
    names: dict[str, str] = {}
    for turn in turns:
        for call in turn.base.tool_use_calls:
            names[call.tool_use_id] = call.tool_name
    for index, turn in enumerate(turns):
        for detail in turn.tool_result_details:
            detail.tool_name = names.get(detail.tool_use_id, "unknown")
            detail.turn_index = index
