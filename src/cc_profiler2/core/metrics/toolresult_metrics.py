"""H1a(単発型・最大tool_result)/H1b(反復型・Bash限定、ADR-0007)集計。
design.md 2章 #3,#4,#8。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from cc_profiler2.core.models import LogicalTurn, RepeatedCommandRow, ToolResultTopRow


def _resolve_tool_use_names(turns: list[LogicalTurn]) -> dict[str, str]:
    """tool_use_id -> tool_name のマップをセッション全体から構築する。"""
    mapping: dict[str, str] = {}
    for turn in turns:
        for call in turn.tool_use_calls:
            mapping[call.tool_use_id] = call.tool_name
    return mapping


def top_toolresults(
    session_id: str, turns: list[LogicalTurn], top_n: int
) -> list[ToolResultTopRow]:
    """H1a: tool_resultを自前トークン量で降順ソートし上位N件を返す。"""
    tool_names = _resolve_tool_use_names(turns)
    rows: list[ToolResultTopRow] = []
    for index, turn in enumerate(turns):
        for result in turn.tool_results:
            tool_name = tool_names.get(result.tool_use_id, "unknown")
            rows.append(
                ToolResultTopRow(
                    session_id=session_id,
                    tool_name=tool_name,
                    tokens=result.tokens,
                    turn_index=index,
                )
            )
    rows.sort(key=lambda r: r.tokens, reverse=True)
    return rows[:top_n]


@dataclass
class _CommandAccumulator:
    example_command: str
    exec_count: int = 0
    cum_tokens: int = 0


def round_command_key(command: str) -> str:
    """ADR-0007: Bashコマンドの丸めキー = 実行ファイル名 + サブコマンド。
    2番目のトークンがフラグ("-"始まり)やパス/ファイルらしき文字列
    ("/"や"."を含む)の場合は先頭トークンのみに丸める。"""
    tokens = command.strip().split()
    if not tokens:
        return ""
    key_tokens = [tokens[0]]
    if len(tokens) > 1:
        second = tokens[1]
        if not second.startswith("-") and "/" not in second and "." not in second:
            key_tokens.append(second)
    return " ".join(key_tokens)


def repeated_commands(
    session_id: str, turns: list[LogicalTurn], top_n: int, min_repeat: int
) -> list[RepeatedCommandRow]:
    """H1b: Bashのtool_use.input.commandを丸めキーでグルーピングし、
    (実行回数, 累積トークン, 平均トークン)を集計する。降順は累積トークン。"""
    tool_names_by_id: dict[str, str] = {}
    accumulators: dict[str, _CommandAccumulator] = {}

    for turn in turns:
        for call in turn.tool_use_calls:
            if call.tool_name != "Bash":
                continue
            command = call.input.get("command")
            if not isinstance(command, str) or not command.strip():
                continue
            key = round_command_key(command)
            tool_names_by_id[call.tool_use_id] = key
            if key not in accumulators:
                accumulators[key] = _CommandAccumulator(example_command=command)

    for turn in turns:
        for result in turn.tool_results:
            key = tool_names_by_id.get(result.tool_use_id)
            if key is None:
                continue
            acc = accumulators[key]
            acc.exec_count += 1
            acc.cum_tokens += result.tokens

    rows = [
        RepeatedCommandRow(
            session_id=session_id,
            cmd_key=key,
            example_command=acc.example_command,
            exec_count=acc.exec_count,
            cum_tokens=acc.cum_tokens,
            avg_tokens=(acc.cum_tokens / acc.exec_count) if acc.exec_count else 0.0,
        )
        for key, acc in accumulators.items()
        if acc.exec_count >= min_repeat
    ]
    rows.sort(key=lambda r: r.cum_tokens, reverse=True)
    return rows[:top_n]
