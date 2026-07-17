"""決定1(docs/design.md 2章 #1, ADR-0001): requestId(無ければuuid)で複数行を
畳み込み、1論理レコード(LogicalTurn)を作る。usageは代表1行(タイムスタンプ最終行)、
contentは全行のブロックを出現順に連結する。"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Iterator
from datetime import datetime

from cc_profiler2.core.models import (
    LogicalTurn,
    TokenBreakdown,
    ToolResultBlock,
    ToolUseCall,
    UsageSnapshot,
)
from cc_profiler2.core.tokenizer import Tokenizer

# merge対象とするレコードtype。last-prompt/mode/attachment等の制御レコードは
# メッセージ本文を持たないためLogicalTurn化の対象外。
_MERGEABLE_TYPES = {"user", "assistant"}


def _parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _extract_tool_result_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
        return "".join(parts)
    return ""


def _group_key(record: dict) -> str:
    request_id = record.get("requestId")
    if request_id:
        return request_id
    return record["uuid"]


def group_records(records: Iterable[dict]) -> Iterator[list[dict]]:
    """merge対象レコードをrequestId(無ければuuid)でグルーピングする。
    出現順(グループの初出順・グループ内は出現順)を保つ。"""
    groups: dict[str, list[dict]] = defaultdict(list)
    order: list[str] = []
    for record in records:
        if record.get("type") not in _MERGEABLE_TYPES:
            continue
        if "message" not in record or "uuid" not in record or "timestamp" not in record:
            continue
        key = _group_key(record)
        if key not in groups:
            order.append(key)
        groups[key].append(record)
    for key in order:
        yield groups[key]


def _build_usage(record: dict) -> UsageSnapshot:
    usage = record.get("message", {}).get("usage")
    if not isinstance(usage, dict):
        return UsageSnapshot()
    return UsageSnapshot(
        input_tokens=usage.get("input_tokens", 0) or 0,
        output_tokens=usage.get("output_tokens", 0) or 0,
        cache_read_input_tokens=usage.get("cache_read_input_tokens", 0) or 0,
        cache_creation_input_tokens=usage.get("cache_creation_input_tokens", 0) or 0,
    )


def fold_group_into_turn(group: list[dict], tokenizer: Tokenizer) -> LogicalTurn:
    """1グループ(同一requestId/uuid)をLogicalTurnに畳み込む。"""
    representative = max(group, key=lambda r: r["timestamp"])

    breakdown = TokenBreakdown()
    tool_use_calls: list[ToolUseCall] = []
    tool_results: list[ToolResultBlock] = []

    for record in group:
        content = record.get("message", {}).get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            if block_type == "text":
                breakdown.text_tokens += tokenizer.count(block.get("text"))
            elif block_type == "thinking":
                breakdown.thinking_block_count += 1
                breakdown.thinking_signature_bytes += len(block.get("signature") or "")
                breakdown.thinking_text_tokens += tokenizer.count(block.get("thinking"))
            elif block_type == "tool_use":
                input_tokens = tokenizer.count(json.dumps(block.get("input", {}), ensure_ascii=False))
                breakdown.tool_use_tokens += input_tokens
                tool_use_calls.append(
                    ToolUseCall(
                        tool_use_id=block.get("id", ""),
                        tool_name=block.get("name", ""),
                        input=block.get("input", {}) or {},
                        tokens=input_tokens,
                    )
                )
            elif block_type == "tool_result":
                text = _extract_tool_result_text(block.get("content"))
                tokens = tokenizer.count(text)
                breakdown.tool_result_tokens += tokens
                tool_results.append(
                    ToolResultBlock(
                        tool_use_id=block.get("tool_use_id", ""),
                        tool_name=None,
                        tokens=tokens,
                    )
                )

    message = representative.get("message", {})
    return LogicalTurn(
        logical_id=_group_key(representative),
        uuid=representative["uuid"],
        timestamp=_parse_timestamp(representative["timestamp"]),
        role=message.get("role", representative.get("type", "")),
        model=message.get("model"),
        cc_version=representative.get("version"),
        usage=_build_usage(representative),
        token_breakdown=breakdown,
        tool_use_calls=tool_use_calls,
        tool_results=tool_results,
        raw_line_count=len(group),
    )


def fold_into_logical_turns(
    records: Iterable[dict], tokenizer: Tokenizer
) -> list[LogicalTurn]:
    turns = [fold_group_into_turn(group, tokenizer) for group in group_records(records)]
    turns.sort(key=lambda t: t.timestamp)
    return turns
