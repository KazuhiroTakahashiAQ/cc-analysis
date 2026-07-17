"""C7 冗長読込: (file_path, contentハッシュ)をセッション内で時系列追跡し、
既に文脈にある同一内容ファイルの再Readを検出する(spec2 C7)。

反証の扱い: 前回Read以降に同pathへのEdit/Write/NotebookEditがある、または
内容ハッシュが変わっている再Readは「正当」(justified)として別カウントし、
reloaded_tokensに含めない。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cc_profiler2.models import RedundantReadRow, TurnV2

_EDIT_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}


@dataclass
class _PathState:
    last_hash: str | None = None
    dirty: bool = False  # 前回Read以降に編集された
    read_count: int = 0
    redundant_count: int = 0
    reloaded_tokens: int = 0
    justified_count: int = 0
    example_tokens: list[int] = field(default_factory=list)


def analyze_redundant_reads(
    session_id: str, turns: list[TurnV2]
) -> tuple[list[RedundantReadRow], int]:
    """戻り値: (redundant_reads.csvの行リスト, セッション合計reloaded_tokens)。"""
    read_paths_by_use_id: dict[str, str] = {}
    for turn in turns:
        for call in turn.tool_use_calls:
            if call.tool_name == "Read":
                path = call.input.get("file_path")
                if isinstance(path, str) and path:
                    read_paths_by_use_id[call.tool_use_id] = path

    states: dict[str, _PathState] = {}

    for turn in turns:
        # 同一ターン内はtool_use(編集)がtool_result(Read結果)より論理的に先行し得ないため
        # 順序は「結果を先に処理→編集マークを後に」でなく出現順で十分。
        # ただしdirtyマークはRead結果の判定前に立ってはいけないので、
        # まずtool_result(Read)を処理し、その後にこのターンの編集を反映する。
        for detail in turn.tool_result_details:
            path = read_paths_by_use_id.get(detail.tool_use_id)
            if path is None:
                continue
            state = states.setdefault(path, _PathState())
            state.read_count += 1
            if state.last_hash is not None:
                if state.dirty or detail.content_hash != state.last_hash:
                    state.justified_count += 1
                else:
                    state.redundant_count += 1
                    state.reloaded_tokens += detail.tokens
            state.last_hash = detail.content_hash
            state.dirty = False

        for call in turn.tool_use_calls:
            if call.tool_name in _EDIT_TOOLS:
                path = call.input.get("file_path")
                if isinstance(path, str) and path in states:
                    states[path].dirty = True

    rows = [
        RedundantReadRow(
            session_id=session_id,
            file_path=path,
            read_count=state.read_count,
            redundant_count=state.redundant_count,
            reloaded_tokens=state.reloaded_tokens,
            justified_count=state.justified_count,
        )
        for path, state in states.items()
        if state.read_count >= 2
    ]
    rows.sort(key=lambda r: r.reloaded_tokens, reverse=True)
    total = sum(r.reloaded_tokens for r in rows)
    return rows, total
