# cc-profiler2

Claude Code 自己消費プロファイラ。自分自身のローカルセッションJSONL(`~/.claude/projects/`配下)から、直近N日の消費傾向を診断するCLIツール。

仕様は[docs/spec2](docs/spec2)(v2.0)。単一指標を裸で出さず「記述指標+支持+反証+交絡」の三点セットで考察材料を提示する。JSONL読込・重複畳み込み・トークナイザ等のコア部品は`src/cc_profiler2/core/`配下に実装している(旧v1実装からの移植、経緯は[ADR-0020](docs/adr/0020-v1-removed-core-modules-relocated-under-cc-profiler2-core.md)参照)。個別の設計判断は[docs/adr/0011](docs/adr/0011-v2-inherits-subagent-linking-and-agent-tool-name.md)〜[0020](docs/adr/0020-v1-removed-core-modules-relocated-under-cc-profiler2-core.md)を参照。旧v1(`cc-profiler`)は廃止済み、当時の仕様・設計・ADRは[docs/archive/](docs/archive/)に保存している。

出力先は`cc_profiler2_out/`。

## セットアップ

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

依存は`tiktoken`のみ(+ stdlib)。完全オフライン環境では、初回のtiktoken BPEデータ取得がネットワークを要求する点に注意([ADR-0006](docs/archive/adr/0006-tokenizer-selection.md))。あらかじめオンライン環境で`TIKTOKEN_CACHE_DIR`にキャッシュしておけば以降はオフラインで動作する。

```bash
export TIKTOKEN_CACHE_DIR=~/.cache/tiktoken
```

## 使い方

```bash
.venv/bin/python -m cc_profiler2
# または
.venv/bin/cc-profiler2
```

主な引数(既定値は`cc-profiler2 --help`参照): `--days`(既定30)/ `--project`(部分一致フィルタ、複数指定可、未指定時は全プロジェクト横断) / `--top-n` / `--min-repeat`(H1a/H1b集計) / `--out-dir` / `--include-subagents` / `--tokenizer-encoding`(`o200k_base`既定 / `cl100k_base`)。加えて以下を持つ:

- `--proxy {both,throughput,newgen}`: ランキング・findings見出しの主系統選択(CSVは常に両系統併記、既定both)
- `--retry-window` / `--similarity-threshold`: 失敗リトライ検出(C6)のパラメータ
- `--gap-minutes` / `--spike-ratio`: キャッシュチャーン検出(C8)のパラメータ
- `--rolling-hours`: レート力学のローリング窓・時間(既定5)
- `--top-k`: 集中度(§0)の主要k(既定5)
- `--light-turns`: モデルミスマッチ判定(C9)の軽作業閾値ターン数(既定3)

### 出力

`<out-dir>/`(既定 `cc_profiler2_out/<実行時刻>/`)配下に以下14ファイルを出力する。

- `sessions.csv` — セッション別プロファイル(12.1、両系統プロキシ・信頼度タグ付き41列)
- `repeated_commands.csv` / `subagents.csv` / `redundant_reads.csv` / `errors.csv` — 補助明細(12.2)
- `cross_summary.csv` / `trends.csv` / `coverage.csv` / `concentration.csv` / `rate_timeline.csv` / `time_clusters.csv` — 横断集計・トレンド(12.3、§0集中度・レート力学含む)
- `drift_log.csv` — 環境ドリフト検出ログ
- `findings.md` — **三点セット考察サマリー(12.4)**。候補ごとに記述指標+支持+反証+交絡を並置し、断定語を使わない
- `run_meta.json` — 実行監査ログ
- `schema.json` — 各CSVの列メタデータと信頼度タグ(`R`/`P`/`F`/`X`)

分析時の読み方は `.claude/skills/analyze-cc-profiler2-output/SKILL.md` を参照。全セッション横断・複数run比較等の開放的な質問は`cc-profiler2-analyst`サブエージェントに委譲する。

## テスト

```bash
.venv/bin/pytest
```
