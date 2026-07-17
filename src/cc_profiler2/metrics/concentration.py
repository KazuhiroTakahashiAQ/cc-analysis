"""§0 集中度(spec2 §10): 総消費のうち上位kセッション/上位kコマンドの占有率。

上位数件に集中=episodic(特定作業が主犯、局所対策)、均等分散=systemic
(習慣・固定構成、恒常対策)。他候補の掘り下げ先を決めるため最初に読む指標。
両プロキシ系統それぞれで出す(spec2 §6: 単系統での断定禁止)。
"""

from __future__ import annotations

from collections import defaultdict

from cc_profiler2.models import ConcentrationRow, RepeatedCommandRowV2, SessionProfileV2

_DEFAULT_KS = (1, 3, 5, 10)


def _pareto_rows(
    dimension: str,
    proxy: str,
    values: dict[str, int],
    ks: tuple[int, ...],
) -> list[ConcentrationRow]:
    total = sum(values.values())
    if total <= 0:
        return []
    ranked = sorted(values.items(), key=lambda kv: kv[1], reverse=True)
    rows = []
    for k in ks:
        top = ranked[:k]
        rows.append(
            ConcentrationRow(
                dimension=dimension,
                proxy=proxy,
                k=k,
                top_share=sum(v for _, v in top) / total,
                top_keys=";".join(key for key, _ in top),
                total_tokens=total,
            )
        )
    return rows


def build_concentration(
    profiles: list[SessionProfileV2],
    repeated_rows: list[RepeatedCommandRowV2],
    top_k: int,
) -> list[ConcentrationRow]:
    ks = tuple(sorted(set(_DEFAULT_KS) | {top_k}))

    rows: list[ConcentrationRow] = []
    rows += _pareto_rows(
        "session",
        "throughput",
        {p.session_id: p.throughput_tokens for p in profiles},
        ks,
    )
    rows += _pareto_rows(
        "session",
        "newgen",
        {p.session_id: p.newgen_tokens for p in profiles},
        ks,
    )

    # コマンド軸はcmd_keyをセッション横断で合算。消費は自前トークン化ベース[P]の
    # cum_tokensしか無いため、両系統の区別なく"content"として1系統で出す。
    cmd_totals: dict[str, int] = defaultdict(int)
    for row in repeated_rows:
        cmd_totals[row.cmd_key] += row.cum_tokens
    rows += _pareto_rows("command", "content_est", dict(cmd_totals), ks)

    return rows
