"""argparse定義。spec2 §14 + v1引数踏襲。単一目的CLI、サブコマンドなし。"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from cc_profiler2.config import RunConfigV2
from cc_profiler2.pipeline import run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cc-profiler2",
        description=(
            "Claude Code 自己消費プロファイラ v2(spec2): 直近N日のセッションJSONLから"
            "三点セット(記述+支持+反証+交絡)で考察材料を提示する。"
        ),
    )
    parser.add_argument("--days", type=int, default=30, help="対象日数(既定30)")
    parser.add_argument(
        "--project",
        dest="project",
        action="append",
        default=None,
        help="プロジェクトディレクトリ名の部分一致フィルタ(複数指定可)。未指定時は全プロジェクト横断。",
    )
    parser.add_argument("--top-n", type=int, default=20, help="C1a/C1b共通の上位件数(既定20)")
    parser.add_argument("--min-repeat", type=int, default=3, help="C1b集計に含める最小実行回数(既定3)")
    parser.add_argument(
        "--compaction-drop-ratio", type=float, default=0.4, help="compaction疑い判定のCR急減閾値(既定0.4)"
    )
    parser.add_argument(
        "--drift-threshold", type=float, default=0.3, help="structural_baseline変化検出の閾値(既定0.3)"
    )
    parser.add_argument("--out-dir", type=Path, default=None, help="出力先ディレクトリ")
    parser.add_argument(
        "--projects-root",
        type=Path,
        default=Path.home() / ".claude" / "projects",
        help="セッションJSONL探索元(既定 ~/.claude/projects)",
    )
    parser.add_argument(
        "--include-subagents",
        dest="include_subagents",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="サブエージェントtranscriptを集計に含める(既定include)",
    )
    parser.add_argument(
        "--tokenizer-encoding",
        default="o200k_base",
        choices=["o200k_base", "cl100k_base"],
        help="トークナイザのエンコーディング(既定o200k_base)",
    )
    parser.add_argument(
        "--proxy",
        default="both",
        choices=["both", "throughput", "newgen"],
        help="ランキング・findings見出しの主系統選択(CSVは常に両系統併記、既定both)",
    )
    parser.add_argument("--retry-window", type=int, default=3, help="C6: リトライ探索ターン数(既定3)")
    parser.add_argument(
        "--similarity-threshold", type=float, default=0.8, help="C6: input類似度閾値(既定0.8)"
    )
    parser.add_argument("--gap-minutes", type=float, default=5.0, help="C8: ギャップ閾値・分(既定5)")
    parser.add_argument(
        "--spike-ratio", type=float, default=0.5, help="C8: ギャップ直後CCスパイク判定比(既定0.5)"
    )
    parser.add_argument(
        "--rolling-hours", type=float, default=5.0, help="レート力学のローリング窓・時間(既定5)"
    )
    parser.add_argument("--top-k", type=int, default=5, help="§0集中度の主要k(既定5)")
    parser.add_argument("--light-turns", type=int, default=3, help="C9: 軽作業判定のターン数閾値(既定3)")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    now = datetime.now(timezone.utc)
    out_dir = args.out_dir or Path("cc_profiler2_out") / now.strftime("%Y%m%dT%H%M%SZ")

    config = RunConfigV2(
        days=args.days,
        project_filters=args.project,
        top_n=args.top_n,
        min_repeat=args.min_repeat,
        compaction_drop_ratio=args.compaction_drop_ratio,
        drift_threshold=args.drift_threshold,
        out_dir=out_dir,
        projects_root=args.projects_root,
        include_subagents=args.include_subagents,
        tokenizer_encoding=args.tokenizer_encoding,
        quiet=args.quiet,
        verbose=args.verbose,
        proxy=args.proxy,
        retry_window=args.retry_window,
        similarity_threshold=args.similarity_threshold,
        gap_minutes=args.gap_minutes,
        spike_ratio=args.spike_ratio,
        rolling_hours=args.rolling_hours,
        top_k=args.top_k,
        light_turns=args.light_turns,
    )

    run_meta = run(config, now=now)

    if not config.quiet:
        print(f"出力先: {config.out_dir}")
        print(f"読込ファイル数: {run_meta.files_read} / 発見ファイル数: {run_meta.files_discovered}")
        print(f"出力セッション数: {run_meta.sessions_emitted}")
        print(f"スキップ行数: {run_meta.lines_skipped}")
        if run_meta.unresolved_agent_ids:
            print(f"未解決agentId: {len(run_meta.unresolved_agent_ids)}件")
        if run_meta.subagent_meta_missing:
            print(f"meta.json欠損: {run_meta.subagent_meta_missing}件")
        if run_meta.is_error_field_missing_results:
            print(f"is_errorフィールド欠損: {run_meta.is_error_field_missing_results}件(tool_error_rateから除外扱い)")
        if run_meta.tokenizer_fallback_used:
            print("警告: tiktokenロード失敗、簡易フォールバックトークナイザを使用しました")

    return 0


if __name__ == "__main__":
    sys.exit(main())
