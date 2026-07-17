"""出力CSV/MDの列メタデータ(ADR-0010方式のv2版)。

信頼度タグ(spec2 §4):
  R = 正確(信頼できるusageフィールド or 現存contentの自前トークン化)
  P = プロキシ(方向は正しいが課金実額ではない/内訳は近似)
  F = ヒューリスティック(推論・誤差大。単独で結論に使わない)
  X = JSONL外(本ツールでは取得不能)

分析エージェントはCSV本体より先にschema.jsonを読むことを想定し、
列の意味・単位・限界をここに集約する。
"""

from __future__ import annotations

from typing import TypedDict


class ColumnMeta(TypedDict):
    name: str
    type: str
    reliability: str  # "R" | "P" | "F" | "X"
    description: str


class FileMeta(TypedDict):
    description: str
    primary_key: str | None
    columns: list[ColumnMeta]


def _col(name: str, type_: str, reliability: str, description: str) -> ColumnMeta:
    return {"name": name, "type": type_, "reliability": reliability, "description": description}


SESSIONS_CSV: FileMeta = {
    "description": (
        "セッション別プロファイル(spec2 12.1)。1行=1セッション。"
        "spec2列リスト準拠+末尾にv2拡張列。単一列を裸で読まず、findings.mdの"
        "三点セットと突き合わせること。"
    ),
    "primary_key": "session_id",
    "columns": [
        _col("session_id", "str", "R", "セッションJSONLファイル名(拡張子除く)"),
        _col("project", "str", "R", "プロジェクトディレクトリ名(エンコード済みパス)"),
        _col("start_ts", "str(ISO8601)", "R", "窓内最初のLogicalTurnのtimestamp"),
        _col("end_ts", "str(ISO8601)", "R", "窓内最後のLogicalTurnのtimestamp"),
        _col("duration_min", "float", "R", "end_ts - start_ts(分)"),
        _col("models", "str", "R", "セッション内で使われた全モデル名(カンマ区切り)"),
        _col("turns", "int", "R", "LogicalTurn数(requestId畳み込み後)"),
        _col("throughput_tokens", "int", "R", "スループット系プロキシ = Σ(CR+CC)。毎ターン文脈が運ぶ総量"),
        _col("newgen_tokens", "int", "P", "新規生成系プロキシ = ΣCC + uncached_est(userターンcontentの自前トークン化)"),
        _col("cache_read_total", "int", "R", "Σ cache_read_input_tokens"),
        _col("cache_creation_total", "int", "R", "Σ cache_creation_input_tokens"),
        _col("hit_rate_proxy", "float|null", "R", "CR/(CR+CC)。低いほど文脈再送が多い"),
        _col("structural_baseline", "int", "P", "初回リクエストのCC。固定オーバーヘッド総量プロキシ(H2)。内訳分離は不能[X]"),
        _col("peak_context_est", "int", "P", "max(CR)。文脈上限への接近度"),
        _col("toolresult_token_share", "float|null", "P", "tool_resultトークン/全content種別合計(自前トークン化)"),
        _col("top_toolresult_tool", "str|null", "P", "最大tool_resultのツール名(C1a)"),
        _col("top_toolresult_tokens", "int", "R", "最大tool_resultの自前トークン数(C1a)"),
        _col("repeated_cmd_top", "str|null", "R", "累積トークン最大の反復Bashコマンド丸めキー(C1b)"),
        _col("repeated_cmd_count", "int", "R", "上記の実行回数"),
        _col("repeated_cmd_cum_tokens", "int", "R", "上記の累積出力トークン"),
        _col("redundant_read_tokens", "int", "R", "同一内容(ハッシュ一致)の再Readで再ロードされたトークン合計(C7)。編集後再読は除外済み"),
        _col("thinking_tokens_est", "int", "P", "thinkingテキストの自前トークン化。実データではthinkingテキストがほぼ空(ADR-0004)のため大半0。実額は復元不能[X]"),
        _col("subagent_count", "int", "R", "紐付いたサブエージェント数(subagents/ファイル方式)"),
        _col("subagent_tokens_est", "int", "R", "サブエージェント帰属 Σ(CR+CC)"),
        _col("subagent_ctx_overlap_rate", "float|null", "P", "サブエージェントのReadのうち起動前に親が読んでいたpathの率(C5)。高い=文脈再取得の重複"),
        _col("tool_error_rate", "float|null", "P", "is_error結果数/全tool_result数(C6)。is_error欠損分はrun_meta.jsonに記録"),
        _col("talk_to_action_ratio", "float|null", "R", "Edit/Write/NotebookEditを含まないassistantターン比率。Bash経由編集を取りこぼすため過大に出うる"),
        _col("edit_count", "int", "R", "Edit/Write/NotebookEdit(+MultiEdit)のtool_use数"),
        _col("compaction_events", "int", "P", "compaction疑い回数。専用レコード不在(ADR-0005)のためCR急減(モデル切替と同時は除外)の間接プロキシ"),
        _col("cc_churn_turns", "int", "R", "初回assistantターン以降でCC>0のターン数(C8)"),
        _col("model_mismatch_flag", "str", "F", "opus_on_light / haiku_high_error(C9)。複雑度プロキシは粗く単独で結論に使わない"),
        _col("cwd", "str", "R", "セッション内最頻cwd。変化回数はcwd_change_count"),
        _col("gitBranch", "str", "R", "セッション内最頻gitBranch"),
        _col("cc_version", "str", "R", "Claude Codeバージョン(最頻値)"),
        _col("thinking_block_count", "int", "R", "[拡張] thinkingブロック数(頻度の代理指標、ADR-0004)"),
        _col("thinking_signature_bytes_est", "int", "R", "[拡張] thinking signatureのバイト数合計"),
        _col("hit_rate_proxy_with_subagents", "float|null", "R", "[拡張] サブエージェント込みhit_rate(親単独との二重計上回避のため別列)"),
        _col("cwd_change_count", "int", "R", "[拡張] セッション内cwd変化回数(C3: 話題転換の示唆)"),
        _col("branch_change_count", "int", "R", "[拡張] セッション内gitBranch変化回数"),
        _col("cc_gap_spike_count", "int", "R", "[拡張] 5分超ギャップ直後にCC>直前CR×spike_ratioとなった回数(C8)"),
        _col("cc_decay_ratio", "float|null", "P", "[拡張] CC/(CR+1)の後半平均÷前半平均。0.8以上=後半でもCCが減衰しない(C8支持)"),
        _col("tokens_per_edit", "float|null", "P", "[拡張] throughput_tokens/edit_count(効率レンズ。高消費でも高アウトプットなら正当)"),
    ],
}

REPEATED_COMMANDS_CSV: FileMeta = {
    "description": "反復コマンド明細(spec2 12.2)。Bash限定(ADR-0007)、丸めキー=実行ファイル+サブコマンド。",
    "primary_key": None,
    "columns": [
        _col("session_id", "str", "R", "親セッション"),
        _col("cmd_key", "str", "R", "丸めキー"),
        _col("example_command", "str", "R", "実例コマンド(初出)"),
        _col("exec_count", "int", "R", "実行回数"),
        _col("cum_tokens", "int", "R", "累積出力トークン(自前トークン化)"),
        _col("avg_tokens", "float", "R", "平均出力トークン"),
        _col("output_diff_score", "float|null", "F", "1-mean(連続出力ペアの行単位SequenceMatcher.ratio)。0近傍=毎回ほぼ同一ログ(C1b支持)、1近傍=毎回異なる(反証)。50k文字/2000行切詰め後の比較"),
    ],
}

SUBAGENTS_CSV: FileMeta = {
    "description": "サブエージェント明細(spec2 12.2)。紐付けはtoolUseResult.agentId→subagents/agent-<id>.jsonl(ADR-0009)。",
    "primary_key": None,
    "columns": [
        _col("session_id", "str", "R", "親セッション"),
        _col("agent_id", "str", "R", "agentId"),
        _col("agent_type", "str", "R", "meta.jsonのagentType(欠損時は空)"),
        _col("turns", "int", "R", "サブエージェントのLogicalTurn数。1〜2は浅い(C5支持)、5以上は深い(反証)"),
        _col("tokens", "int", "R", "帰属 Σ(CR+CC)"),
        _col("parent_ctx_overlap_rate", "float|null", "P", "このエージェントのRead pathのうち起動前に親が読んでいた率"),
        _col("exclusive_files", "int", "P", "親にも他エージェントにも読まれていないpath数(並列分業の実体、C5反証)"),
        _col("read_count", "int", "R", "このエージェントのRead path数(重複率の分母)"),
        _col("overlap_basis", "str", "R", "spawn_ts=起動時刻基準 / all_parent_reads=起動時刻不明のため親全Read比較(F格下げ)"),
    ],
}

REDUNDANT_READS_CSV: FileMeta = {
    "description": "冗長読込明細(spec2 12.2、C7)。read_count>=2のファイルのみ。",
    "primary_key": None,
    "columns": [
        _col("session_id", "str", "R", "親セッション"),
        _col("file_path", "str", "R", "Read対象パス"),
        _col("read_count", "int", "R", "セッション内Read回数"),
        _col("redundant_count", "int", "R", "同一内容(ハッシュ一致・編集なし)での再Read回数"),
        _col("reloaded_tokens", "int", "R", "冗長再Readで再ロードされたトークン"),
        _col("justified_count", "int", "R", "編集後/内容変化後の正当な再読回数(反証側)"),
    ],
}

ERRORS_CSV: FileMeta = {
    "description": "エラー明細(spec2 12.2、C6)。tool別集計。",
    "primary_key": None,
    "columns": [
        _col("session_id", "str", "R", "親セッション"),
        _col("tool", "str", "R", "ツール名"),
        _col("error_count", "int", "P", "is_error=trueのtool_result数"),
        _col("retry_loop_len", "int", "F", "エラー後retry_window内の類似input反復の最長連鎖。類似度閾値依存で誤検出しうる"),
        _col("tokens", "int", "P", "エラー結果+リトライ結果のトークン合計"),
    ],
}

CROSS_SUMMARY_CSV: FileMeta = {
    "description": "横断集計(spec2 12.3)。各記述指標の分布要約+合計。",
    "primary_key": "metric",
    "columns": [
        _col("metric", "str", "R", "指標名(sessions.csvの列に対応)"),
        _col("reliability", "str", "R", "その指標の信頼度タグ(R/P/F)"),
        _col("median", "float", "R", "中央値"),
        _col("mean", "float", "R", "平均"),
        _col("min", "float", "R", "最小"),
        _col("max", "float", "R", "最大"),
        _col("p90", "float", "R", "90パーセンタイル"),
        _col("total", "float", "R", "合計(比率系指標では意味を持たない)"),
        _col("session_count", "int", "R", "非nullセッション数"),
    ],
}

TRENDS_CSV: FileMeta = {
    "description": "日次/週次トレンド(spec2 12.3): hit_rate_proxy / structural_baseline / toolresult_token_share の期間中央値。",
    "primary_key": None,
    "columns": [
        _col("period_type", "str", "R", "daily | weekly"),
        _col("period", "str", "R", "YYYY-MM-DD | YYYY-Www"),
        _col("metric", "str", "R", "指標名"),
        _col("median", "float", "R", "期間内セッションの中央値"),
        _col("session_count", "int", "R", "期間内セッション数"),
    ],
}

COVERAGE_CSV: FileMeta = {
    "description": "データカバレッジ(spec2 §3/§13)。日付ごとのセッション有無。0の日はデータ欠落(mtime誤判定・-p上書き・クラウド同期)の可能性があり、復元不能。",
    "primary_key": "date",
    "columns": [
        _col("date", "str", "R", "対象日(UTC)"),
        _col("session_count", "int", "R", "その日に開始したセッション数"),
    ],
}

CONCENTRATION_CSV: FileMeta = {
    "description": "集中度§0(spec2 §10)。上位k件のパレート占有率。episodic/systemicの判定材料で、最初に読む。",
    "primary_key": None,
    "columns": [
        _col("dimension", "str", "R", "session | command"),
        _col("proxy", "str", "R", "throughput | newgen | content_est(コマンド軸は自前トークン化1系統)"),
        _col("k", "int", "R", "上位件数"),
        _col("top_share", "float", "P", "上位k件の占有率(0〜1)。0.5以上でepisodicの目安"),
        _col("top_keys", "str", "R", "上位k件のsession_id/cmd_key(セミコロン区切り)"),
        _col("total_tokens", "int", "P", "分母となる総トークン"),
    ],
}

RATE_TIMELINE_CSV: FileMeta = {
    "description": "レート力学(spec2 §10)。1時間バケット×ローリング和(既定5時間)。上限%は非目標のため相対ピークのみ。",
    "primary_key": "bucket_ts",
    "columns": [
        _col("bucket_ts", "str(ISO8601)", "R", "バケット終端(UTC)"),
        _col("throughput_rolling", "int", "R", "ローリング窓内のスループット系合計"),
        _col("newgen_rolling", "int", "P", "ローリング窓内の新規生成系合計"),
        _col("throughput_peak_ratio", "float", "P", "期間内最大値に対する相対値(1.0=最も窓を焼いた時間帯)"),
        _col("newgen_peak_ratio", "float", "P", "同上(新規生成系)"),
    ],
}

TIME_CLUSTERS_CSV: FileMeta = {
    "description": "時間帯/曜日クラスタ(spec2 §10)。ローカル時刻で集計。",
    "primary_key": None,
    "columns": [
        _col("cluster_type", "str", "R", "hour_of_day | weekday"),
        _col("key", "str", "R", "00-23 | Mon-Sun"),
        _col("throughput_tokens", "int", "R", "スループット系合計"),
        _col("newgen_tokens", "int", "P", "新規生成系合計"),
        _col("turn_count", "int", "R", "イベント数"),
    ],
}

DRIFT_LOG_CSV: FileMeta = {
    "description": "環境ドリフトログ。model/cc_version/structural_baselineの変化点。C8の交絡照合と§8環境要因の確認に使う。",
    "primary_key": None,
    "columns": [
        _col("project", "str", "R", "プロジェクト"),
        _col("session_id", "str", "R", "変化が観測されたセッション"),
        _col("timestamp", "str", "R", "変化時刻(セッション開始)"),
        _col("field_name", "str", "R", "model | cc_version | structural_baseline"),
        _col("old_value", "str", "R", "変化前"),
        _col("new_value", "str", "R", "変化後"),
        _col("ratio_change", "float|null", "R", "structural_baselineの変化率"),
    ],
}

FINDINGS_MD = {
    "description": (
        "考察サマリー(spec2 12.4)。候補ごとに記述/支持/反証/交絡の三点セットを並置。"
        "結論ではなく考察材料。断定語は禁止(生成時にガードで検査)。"
        "各行はsession_id+指標値で明細CSVにトレース可能。"
    ),
}

RUN_META_JSON = {
    "description": (
        "実行監査ログ。読込ファイル数・スキップ行数・未解決agentId・is_error欠損数・"
        "使用トークナイザ等。spec2 §13の限界言明を裏付ける。"
    ),
}

READING_ORDER_HINT = [
    "schema.json(本ファイル)で列の意味と信頼度タグを把握",
    "coverage.csv でデータ欠落を確認(欠落日があれば以降の合計は過小)",
    "concentration.csv(§0)で episodic/systemic を判定し掘り下げ先を決める",
    "findings.md の三点セットを読む(支持だけで確定しない)",
    "sessions.csv で該当セッションの列値を確認、明細CSVで裏付ける",
    "結論は throughput/newgen 両系統で照合(§6)。[F]は[R]と一致したときのみ採用(§13)",
]
