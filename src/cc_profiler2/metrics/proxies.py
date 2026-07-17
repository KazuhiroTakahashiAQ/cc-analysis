"""消費量プロキシ二系統(spec2 §6)の唯一の窓口。

- スループット系 = CR + CC(毎ターン文脈が運ぶ総量)[R]
- 新規生成系 = CC + uncached_est(キャッシュ再利用を除いた実増分)[P]

uncached_estはuserターンcontentの自前トークン化合計(v1決定7の定義を継承)。
レート制限へのCRの寄与重みが未確定のため、集計・findingsは必ず両系統を併記する。
"""

from __future__ import annotations

from cc_profiler2.models import TurnV2


def throughput_tokens(turns: list[TurnV2]) -> int:
    return sum(
        t.usage.cache_read_input_tokens + t.usage.cache_creation_input_tokens
        for t in turns
        if t.role == "assistant"
    )


def uncached_est(turns: list[TurnV2]) -> int:
    return sum(t.base.token_breakdown.total for t in turns if t.role == "user")


def newgen_tokens(turns: list[TurnV2]) -> int:
    cc = sum(
        t.usage.cache_creation_input_tokens for t in turns if t.role == "assistant"
    )
    return cc + uncached_est(turns)
