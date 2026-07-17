# Claude Code 自己消費プロファイラ 設計書

版: v1.0 / 対象: spec.md(v1.1)の実装設計 / 実装言語: Python 3.11+ (stdlib中心)

本書は `docs/spec.md` のレビューで見つかった曖昧点を、実際のセッションJSONLデータで裏取りしたうえで確定させた仕様決定と、それに基づく実装アーキテクチャをまとめたものである。個別のトレードオフの詳細な経緯は `docs/adr/` 配下の各ADRを参照。

## 1. 実データ検証で判明した事実(spec.mdの記述を上書きする一次情報)

`~/.claude/projects/` 配下の実JSONLを直接調査した結果、spec.mdの記述と食い違う、または未記載の重要事実が見つかった。以降の仕様決定はこの実データを優先する。

- **A. 重複行の実態**: 同一 `requestId` の複数行(3〜4行、各行は別 `uuid`)は、`message.usage`(CR/CC/output/input)が全行で完全に同一値の複製。一方 `message.content` は行ごとに1ブロックのみ(例: 1行目=thinking、2行目=text、3〜4行目=tool_use)に分割されている。
- **B. thinkingブロックがほぼ常に空**: `thinking` テキストフィールドは複数プロジェクト・複数ファイルを横断確認した結果、大半が空文字列。実体は同ブロックの `signature`(暗号署名、base64)のみ。spec.mdのH4(thinking自前トークン化)は実質機能しない(→ ADR-0004)。
- **C. compaction専用レコードが存在しない**: 観測された `type` 値(`user`/`assistant`/`system`/`attachment`/`file-history-snapshot` 等)にcompactionを示すものはない。H3の「compaction境界レコード数」は直接カウント不可(→ ADR-0005)。
- **D. サブエージェント紐付けフィールドが仕様書と不一致**: `parentToolUseId` というフィールドは見つからず。実際は次の2系統(→ ADR-0003)。
  - 系統1: 同一ファイル内 `isSidechain: true` + `parentUuid` によるチェーン
  - 系統2: 親側 `tool_result` に対応する `toolUseResult.agentId` と、別ファイル `<session-dir>/subagents/agent-<agentId>.jsonl` の突合
- **E. tool_resultの二重格納**: `tool_result.content`(文字列)と同じuser行内の `toolUseResult`(構造化stdout/stderr)が同一内容を指す。トークン化で両方数えると二重計上になる。
- **F. cc_versionは常時存在**: `version` フィールド(SemVer)が調査した全行に存在。欠損は未観測。

### 解決済み: 系統1(isSidechain)の実在確認(→ ADR-0008)
実装着手時に全セッションJSONL(18385行)を走査した結果、`isSidechain: true`は0件。系統2(`subagents/agent-<id>.jsonl`)は77ファイル実在を確認。よって系統1のコードパスは実装せず、系統2のみをサポートする方針に確定した(ADR-0003はADR-0008によりSuperseded)。

## 2. 仕様決定(レビュー指摘1〜9 + 実データA〜Fへの回答)

| # | 論点 | 決定 | 詳細 |
|---|---|---|---|
| 1 | 重複除去の畳み方 | requestId(無ければuuid)でグルーピングし論理レコード(LogicalTurn)化。usageは代表1行、contentは全行連結 | 指摘1・事実A |
| 2 | hit_rate_proxyの二重計上 | `hit_rate_proxy`(親単独)と`hit_rate_proxy_with_subagents`(合算)を別列で両方出す | 指摘2 |
| 3 | tool_result比率の分母 | text+thinking+tool_use+tool_result(content限定)の合計で固定。H1とH4が同じ分母を共有 | 指摘3 |
| 4 | 7.1bの行数上限 | `--top-n`(既定20)をH1a/H1b共通適用、`--min-repeat`(既定3)未満は除外 | 指摘4 |
| 5 | cc_version欠損時 | 実データで常時存在確認、必須列化。欠損時のみ空文字。混在時は最頻値+drift_log記録 | 指摘5・事実F |
| 6 | 環境ドリフト出力先 | 生値は7.1列、変化点検出は7.2新設`environment_drift_log`が担当 | 指摘6 |
| 7 | hit_rate_strictの範囲 | 直前user行のcontent(発話+新規tool_result)のみ対象、過去assistant contentは含めない | 指摘7 |
| 8 | H1bのBash限定理由 | v1では意図的にBash限定と明記。Read/Grep等は丸めキー定義が自然に拡張できないため | 指摘8・ADR-0007 |
| 9 | 参照issueの扱い | 本セッション実データを一次情報として優先、issue参照は未検証の補足情報 | 指摘9 |
| 10 | tool_result二重格納対処 | トークン化対象は`tool_result.content`のみ、`toolUseResult`は使わない | 事実E |
| 11 | サブエージェント紐付け方式 | isSidechain系統とsubagents/ファイル系統の両方を探索、突合キーはagentId | 事実D・ADR-0003 |
| 12 | H4指標の差し替え | thinking_block_count / thinking_signature_bytes_est / thinking_text_tokens_est の3指標に分割 | 事実B・ADR-0004(最重要判断) |
| 13 | H3のcompaction_events差し替え | 直接カウント不可のため`compaction_suspected_events`(CR急減の間接プロキシ)に差し替え | 事実C・ADR-0005 |

## 3. アーキテクチャ設計

### 3.1 モジュール構成
```
cc-analysis/
├── pyproject.toml            # 依存: tiktoken 1つ + stdlib
├── README.md
├── docs/
│   ├── spec.md
│   ├── design.md             # 本書
│   └── adr/
└── src/cc_profiler/
    ├── __main__.py            # `python -m cc_profiler`
    ├── cli.py                 # argparse定義
    ├── config.py              # RunConfig dataclass
    ├── discovery.py           # ~/.claude/projects探索、日付窓フィルタ
    ├── jsonl_reader.py        # 行読込、壊れた行のスキップ+記録
    ├── merge.py               # 決定1: requestId畳み込み→LogicalTurn
    ├── subagent_linker.py     # 決定11: isSidechain系統 + subagents/*.jsonl系統
    ├── tokenizer.py           # tiktoken初期化・トークン化の唯一の窓口
    ├── metrics/
    │   ├── session_metrics.py    # SessionProfile計算(決定2,3,12,13,7)
    │   ├── toolresult_metrics.py # H1a/H1b集計
    │   ├── drift.py               # 決定6: ドリフトログ
    │   └── aggregate.py           # 7.2横断集計
    ├── models.py               # 全dataclass定義
    ├── narrative.py            # 7.3生成(表データのみを入力とし生JSONLに触れない)
    ├── schema_meta.py           # 出力CSV/MDの列メタデータ定義(ADR-0010)
    ├── writers/
    │   ├── csv_writer.py         # 7.1/7.1b
    │   ├── aggregate_writer.py   # 7.2
    │   ├── narrative_writer.py   # 7.3
    │   └── schema_writer.py      # schema.json(ADR-0010)
    ├── errors.py               # IssueCollector
    └── pipeline.py             # オーケストレーション
└── tests/
    ├── fixtures/               # 匿名化した代表ケース(重複行/thinking空/subagent構造)
    └── test_*.py
```

`narrative.py` が生JSONLに触れず表データのみを入力とする制約は、spec.md 1章「定性文は表の要約に過ぎない」という原則をモジュール境界として強制するためのもの。

### 3.2 データフロー
1. `discovery`: `~/.claude/projects/**/*.jsonl` を列挙(mtimeでは絞らない)。`--project` 未指定時は全プロジェクト横断がデフォルト。指定時のみディレクトリ名の部分一致でフィルタ。
2. `jsonl_reader` で1行ずつ読み込み → `merge.fold_into_logical_turns` で決定1の畳み込み → `LogicalTurn[]`
3. 各 `LogicalTurn` のtimestampで時間窓フィルタ(ファイル単位でなく行単位、窓をまたぐファイルに対応)
4. `subagent_linker.attach_subagents` で系統1/系統2を探索し `SessionRecord.subagent_sessions` に統合(系統2は再帰的に `merge` を適用)
5. `tokenizer` で `LogicalTurn` ごとにcontent種別別トークン数を事前計算しキャッシュ
6. `metrics/session_metrics.build_profile` で `SessionProfile`(7.1の1行)を生成、内部で `toolresult_metrics` のH1a/H1bを呼ぶ
7. 全セッション分を `metrics/aggregate`(7.2)・`metrics/drift`(drift_log)に集約
8. `narrative.generate` で7.3のテキストを生成(各文にsession_id+指標値の根拠を埋め込む)
9. `writers/*` が `sessions.csv` / `repeated_commands.csv` / `cross_summary.csv` + `coverage.csv` + `drift_log.csv` / `narrative.md` を出力。加えて `run_meta.json`(実行メタ: 読込ファイル数、スキップ行数、エラー内訳、未解決agentId等)を出力し9章の限界説明を裏付ける。さらに `schema_writer.write_schema_json` が各CSVの列メタデータ(意味・単位・信頼性)と行数を `schema.json` に別出しする(ADR-0010)。分析エージェントはCSV本体より先にこれを読むことで、design.md/models.pyを読まずに列の意味を把握できる

### 3.3 主要データ構造(models.py、抜粋)
- `TokenBreakdown`: text/thinking/tool_use/tool_result別トークン数 + thinking_block_count + thinking_signature_bytes(決定3,12)
- `UsageSnapshot`: input/output/cache_read/cache_creation(決定1で代表1行から採用)
- `LogicalTurn`: request_id, timestamp, role, model, cc_version, content_blocks(連結済み), usage, token_breakdown, tool_use_calls, tool_results, is_sidechain
- `SessionRecord`: session_id, project, turns, subagent_sessions
- `SubagentRecord`: agent_id, agent_type, linked_via("sidechain"|"separate_file"), turns
- `SessionProfile`: 7.1の1行(spec.md既存列 + hit_rate_proxy_with_subagents + thinking 3指標 + compaction_suspected_events、cc_versionは必須)
- `RepeatedCommandRow`: 7.1bの1行
- `CrossSessionReport` / `DriftEvent`: 7.2用

### 3.4 CLI引数(cli.py)
```
--days INT (既定30)
--project TEXT (複数可、部分一致。未指定時は全プロジェクト横断がデフォルト)
--top-n INT (既定20、H1a/H1b共通)
--min-repeat INT (既定3、決定4)
--compaction-drop-ratio FLOAT (既定0.4、決定13)
--drift-threshold FLOAT (既定0.3、決定6)
--out-dir PATH (既定 ./cc_profiler_out/<実行時刻>/)
--projects-root PATH (既定 ~/.claude/projects、テスト用差し替え)
--include-subagents/--no-include-subagents (既定include)
--tokenizer-encoding TEXT (既定 o200k_base、cl100k_baseへ切替可)
--quiet/--verbose
```
サブコマンドは持たず単一目的CLIとする(spec.md 2章の非目標に合わせる)。7.1/7.1b/7.2/7.3は毎回セットで出力する(部分出力オプションは設けない)。

### 3.5 出力ファイル
```
<out-dir>/
├── sessions.csv
├── repeated_commands.csv
├── cross_summary.csv
├── coverage.csv
├── drift_log.csv
├── narrative.md
├── run_meta.json   # 監査ログ: スキップ行数/未解決agentId/使用トークナイザ等
└── schema.json     # 各CSVの列メタデータ(意味/単位/信頼性)+行数(ADR-0010)
```

### 3.6 外部依存
`tiktoken` のみ(+ stdlib)。既定エンコーディングは `o200k_base`、`--tokenizer-encoding` で `cl100k_base` にも切替可能。詳細な選定理由と完全オフライン運用時の扱いは ADR-0006 を参照。

### 3.7 エラーハンドリング方針(fail-soft)
個別行・個別ファイルの異常は集計全体を止めない。ただし「何件スキップしたか」は必ず `run_meta.json` に残す。

| 事象 | 対処 |
|---|---|
| JSON decode失敗行 | スキップしてIssueCollectorに記録(ファイル名・行番号・エラー種別のみ、内容は残さない) |
| requestId/uuid双方欠損 | 合成キーで単独レコード化 |
| usageなし(user/system行) | CR/CC系指標から自然に除外(非対象、0扱いではない) |
| content が単純文字列 | `[{"type":"text","text":...}]` に正規化 |
| 窓内レコード0件のセッション | sessions.csvから除外、run_meta.jsonにスキップ記録 |
| 未解決agentId | subagent_countはカウント、tokens_estは0、run_meta.jsonに記録 |

## 4. 実装順序
0. ドキュメント整備(完了): `docs/spec.md` 移動、本書配置、初期ADR作成
1. `models.py` → 2. `jsonl_reader.py`+`errors.py` → 3. `tokenizer.py` → 4. `merge.py`(最重要ロジック、実データfixtureで最初に検証) → 5. `subagent_linker.py` → 6. `metrics/session_metrics.py`+`toolresult_metrics.py` → 7. `metrics/aggregate.py`+`drift.py` → 8. `narrative.py` → 9. `writers/*` → 10. `cli.py`+`config.py`+`pipeline.py`結線

## 5. 検証方法
- `merge.py`: 実際に確認した重複requestIdグループ(3〜4行、usage同一・content分割)を匿名化してfixture化し、畳み込み結果が1論理レコードにまとまることを単体テストで確認
- `subagent_linker.py`: 系統2の実例を最低1件fixture化。系統1は自分のセッション群を再走査し実在確認してからfixture化するか判断
- 実データ全体に対して実行し、`sessions.csv`の行数・`run_meta.json`のスキップ件数が妥当か目視確認
- `hit_rate_proxy`等の指標値が、体感で重い/軽いと分かっているセッションと整合するかサンプル数件で答え合わせ

## 6. ドキュメント運用
実装を進める中で障害に遭遇した場合、またはトレードオフを伴う設計判断を行った場合は、都度 `docs/adr/NNNN-<slug>.md` に記録する。形式は Status / Context / Decision / Consequences。
