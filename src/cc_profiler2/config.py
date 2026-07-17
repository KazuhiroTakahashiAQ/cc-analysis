"""RunConfigV2。spec2 §14 + v1引数踏襲。v1のRunConfigとは独立。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class RunConfigV2:
    days: int = 30
    project_filters: list[str] | None = None
    top_n: int = 20
    min_repeat: int = 3
    compaction_drop_ratio: float = 0.4
    drift_threshold: float = 0.3
    out_dir: Path = field(default_factory=lambda: Path("cc_profiler2_out"))
    projects_root: Path = field(default_factory=lambda: Path.home() / ".claude" / "projects")
    include_subagents: bool = True
    tokenizer_encoding: str = "o200k_base"
    quiet: bool = False
    verbose: bool = False
    # --- v2新規 ---
    proxy: str = "both"  # both|throughput|newgen(ランキング・findings主系統の選択のみ)
    retry_window: int = 3  # C6: エラー後に類似リトライを探すツールイベント数
    similarity_threshold: float = 0.8  # C6: input類似度閾値
    gap_minutes: float = 5.0  # C8: セッション間ギャップ閾値
    spike_ratio: float = 0.5  # C8: ギャップ直後CCスパイク判定(CC > 直前CR×ratio)
    rolling_hours: float = 5.0  # レート力学のローリング窓
    top_k: int = 5  # §0集中度の主要k
    light_turns: int = 3  # C9: 軽作業判定のターン数閾値
