"""C8 キャッシュ失効・チャーン(spec2 C8)。

- cc_churn_turns [R]: 初回assistantターン以降でCC>0になったターン数
- cc_gap_spike_count [R]: 前assistantターンからgap_minutes超のギャップ直後に
  CC > max(直前CR,1)×spike_ratio となった回数(5分TTL失効による満額再課金の疑い)
- cc_decay_ratio [P]: CC/(CR+1)の後半平均÷前半平均。1付近以上=後半でもCCが
  減衰しない=構造的にキャッシュが効いていない(C8支持)。1未満=減衰(反証)
"""

from __future__ import annotations

from dataclasses import dataclass

from cc_profiler2.models import TurnV2


@dataclass
class ChurnStats:
    cc_churn_turns: int
    cc_gap_spike_count: int
    cc_decay_ratio: float | None


def analyze_cache_churn(
    turns: list[TurnV2], gap_minutes: float, spike_ratio: float
) -> ChurnStats:
    assistant_turns = [t for t in turns if t.role == "assistant"]
    if not assistant_turns:
        return ChurnStats(0, 0, None)

    churn = sum(
        1 for t in assistant_turns[1:] if t.usage.cache_creation_input_tokens > 0
    )

    spikes = 0
    for prev, cur in zip(assistant_turns, assistant_turns[1:]):
        gap_min = (cur.timestamp - prev.timestamp).total_seconds() / 60
        if gap_min <= gap_minutes:
            continue
        prev_cr = max(prev.usage.cache_read_input_tokens, 1)
        if cur.usage.cache_creation_input_tokens > prev_cr * spike_ratio:
            spikes += 1

    ratios = [
        t.usage.cache_creation_input_tokens / (t.usage.cache_read_input_tokens + 1)
        for t in assistant_turns
    ]
    decay: float | None = None
    if len(ratios) >= 4:
        mid = len(ratios) // 2
        first_half = sum(ratios[:mid]) / mid
        second_half = sum(ratios[mid:]) / (len(ratios) - mid)
        decay = (second_half / first_half) if first_half > 0 else None

    return ChurnStats(
        cc_churn_turns=churn,
        cc_gap_spike_count=spikes,
        cc_decay_ratio=decay,
    )
