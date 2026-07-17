"""findings.md(spec2 12.4)の生成。三点セットをテンプレに整形する。

原則(spec2 §7): 支持と反証は必ず対で提示し、片方だけを見せない。
断定語は禁止(出力前にガードで検査し、混入したら例外で落とす)。
各行はsession_id+指標値にトレース可能な形で書く。
"""

from __future__ import annotations

from cc_profiler2.models import FindingBlock

# spec2 12.4: 断定語(「原因は」「犯人は」)を使わない。生成文がテンプレ固定でも
# 将来の文言追加での混入をビルド時に防ぐ。
FORBIDDEN_WORDS = ["原因は", "犯人は", "主犯は", "が原因だ", "確定した"]

_HEADER = """# cc-profiler2 考察サマリー(三点セット)

**本ファイルは結論ではなく考察材料である(spec2 §1)。** 各候補は
「記述指標 + 支持シグナル + 反証シグナル + 交絡候補」の組で提示する(§7)。
支持だけを読んで候補を確定しないこと。反証・交絡が未評価の候補は
「未確定」と明示している。

信頼度タグ: [R] 正確 / [P] プロキシ(方向は正しいが実額ではない) /
[F] ヒューリスティック(単独で結論に使わない) / [X] JSONL外(本ツールで取得不能)。

消費量は二系統プロキシ(スループット系=CR+CC / 新規生成系=CC+uncached_est)で、
結論は両系統で照合する(§6)。数値の裏付けは sessions.csv / repeated_commands.csv /
subagents.csv / redundant_reads.csv / errors.csv / concentration.csv を参照。
"""


def _render_block(block: FindingBlock) -> str:
    if block.session_id:
        heading = (
            f"[候補 {block.candidate_id} {block.title}] "
            f"session {block.session_id} ({block.date}, {block.project})"
        )
    else:
        heading = f"[{block.title}] {block.project}"

    lines = [f"```", heading]
    for desc in block.description:
        lines.append(f"  記述: {desc}")
    if block.supports:
        for s in block.supports:
            lines.append(f"  支持: {s}")
    else:
        lines.append("  支持: (該当する支持シグナルなし)")
    if block.refutes:
        for r in block.refutes:
            lines.append(f"  反証: {r}")
    else:
        lines.append("  反証: (該当する反証シグナルなし)")
    if block.confounds:
        for c in block.confounds:
            lines.append(f"  交絡: {c}")
    else:
        lines.append("  交絡: (未評価)")
    lines.append(f"  状態: {block.status}")
    if block.note:
        lines.append(f"  {block.note}")
    lines.append("```")
    return "\n".join(lines)


def render_findings(blocks: list[FindingBlock]) -> str:
    parts = [_HEADER]

    cross = [b for b in blocks if b.session_id is None]
    per_session = [b for b in blocks if b.session_id is not None]

    if cross:
        parts.append("## 横断メタ観点(候補の読み方を決める)\n")
        parts.extend(_render_block(b) + "\n" for b in cross)

    if per_session:
        parts.append("## ボトルネック候補(C1a〜C9)\n")
        current_id = None
        for block in per_session:
            if block.candidate_id != current_id:
                current_id = block.candidate_id
                parts.append(f"### {block.candidate_id} {block.title}\n")
            parts.append(_render_block(block) + "\n")
    else:
        parts.append("## ボトルネック候補\n\n(窓内に該当セッションなし)\n")

    parts.append(
        "---\n\n真の反実仮想(「〜すればXトークン削れた」)は観測から数値化できない"
        "(spec2 §11)。上記の削減余地シグナルは方向の示唆であり量の断定ではない。"
        "確定には同種タスクの有/無A/B比較(手動)を用いる。\n"
    )

    text = "\n".join(parts)
    for word in FORBIDDEN_WORDS:
        if word in text:
            raise ValueError(f"findings.mdに断定語が混入: {word!r}")
    return text
