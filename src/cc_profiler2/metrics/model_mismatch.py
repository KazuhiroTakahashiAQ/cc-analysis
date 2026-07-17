"""C9 モデル選択ミスマッチ [F](spec2 C9)。

複雑度プロキシ(ターン数・編集数・エラー率)自体が粗いため、フラグは
ヒューリスティックであり単独で結論に使わない(schema.jsonで[F]明示)。
- "opus_on_light": 軽作業(turns < light_turns かつ 編集0)にOpus
- "haiku_high_error": Haiku使用でtool_error_rate > 0.2(再試行多発の疑い)
"""

from __future__ import annotations


def model_mismatch_flag(
    models: list[str],
    turn_count: int,
    edit_count: int,
    tool_error_rate: float | None,
    light_turns: int,
) -> str:
    joined = ",".join(models).lower()
    flags: list[str] = []
    if "opus" in joined and turn_count < light_turns and edit_count == 0:
        flags.append("opus_on_light")
    if "haiku" in joined and tool_error_rate is not None and tool_error_rate > 0.2:
        flags.append("haiku_high_error")
    return ";".join(flags)
