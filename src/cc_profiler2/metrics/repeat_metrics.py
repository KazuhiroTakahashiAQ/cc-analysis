"""C1b 反復ツール出力 + output_diff_score(spec2 12.2)。

丸めキーはv1のround_command_key(ADR-0007、Bash限定)を再利用。
output_diff_scoreは同一cmd_keyの時系列出力の連続ペアを行単位
SequenceMatcherで比較し 1 - mean(ratio)。0近傍=毎回ほぼ同一ログ(C1b支持)、
1近傍=毎回異なる(反証)。exec_count<2はNone。信頼度[F]。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher

from cc_profiler2.core.metrics.toolresult_metrics import round_command_key

from cc_profiler2.models import RepeatedCommandRowV2, TurnV2

# diff比較に使う出力の先頭行数上限(巨大ログでの二次関数的コスト回避)
DIFF_MAX_LINES = 2000
# 行数がこれを超えるペアはquick_ratioで近似
QUICK_RATIO_THRESHOLD = 800


@dataclass
class _CmdGroup:
    example_command: str
    exec_count: int = 0
    cum_tokens: int = 0
    outputs: list[str] = field(default_factory=list)  # 時系列順


def _pair_ratio(text_a: str, text_b: str) -> float:
    lines_a = text_a.splitlines()[:DIFF_MAX_LINES]
    lines_b = text_b.splitlines()[:DIFF_MAX_LINES]
    matcher = SequenceMatcher(None, lines_a, lines_b, autojunk=False)
    if max(len(lines_a), len(lines_b)) > QUICK_RATIO_THRESHOLD:
        return matcher.quick_ratio()
    return matcher.ratio()


def output_diff_score(outputs: list[str]) -> float | None:
    if len(outputs) < 2:
        return None
    ratios = [
        _pair_ratio(outputs[i], outputs[i + 1]) for i in range(len(outputs) - 1)
    ]
    return 1.0 - (sum(ratios) / len(ratios))


def repeated_commands_v2(
    session_id: str, turns: list[TurnV2], top_n: int, min_repeat: int
) -> list[RepeatedCommandRowV2]:
    key_by_use_id: dict[str, str] = {}
    groups: dict[str, _CmdGroup] = {}

    for turn in turns:
        for call in turn.tool_use_calls:
            if call.tool_name != "Bash":
                continue
            command = call.input.get("command")
            if not isinstance(command, str) or not command.strip():
                continue
            key = round_command_key(command)
            key_by_use_id[call.tool_use_id] = key
            if key not in groups:
                groups[key] = _CmdGroup(example_command=command)

    for turn in turns:
        for detail in turn.tool_result_details:
            key = key_by_use_id.get(detail.tool_use_id)
            if key is None:
                continue
            group = groups[key]
            group.exec_count += 1
            group.cum_tokens += detail.tokens
            group.outputs.append(detail.content_text)

    rows = [
        RepeatedCommandRowV2(
            session_id=session_id,
            cmd_key=key,
            example_command=group.example_command,
            exec_count=group.exec_count,
            cum_tokens=group.cum_tokens,
            avg_tokens=(group.cum_tokens / group.exec_count) if group.exec_count else 0.0,
            output_diff_score=output_diff_score(group.outputs),
        )
        for key, group in groups.items()
        if group.exec_count >= min_repeat
    ]
    rows.sort(key=lambda r: r.cum_tokens, reverse=True)
    return rows[:top_n]
