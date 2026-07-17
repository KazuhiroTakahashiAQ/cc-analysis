# cc-analysis 開発ルール

## ADR運用規約

実装を進める中で以下に該当した場合は、都度 `docs/adr/NNNN-<slug>.md` に記録する。

- 何らかの障害・実データとの矛盾に遭遇した場合(仕様書の記述と実際のJSONL構造が食い違っていた等)
- トレードオフを伴う設計判断を行った場合(複数の実装方式が考えられ、one of themを選んだ場合)

### 記録タイミング

発生した時点で都度追加する。後からまとめて書き足さない。

### ファイル形式

- ファイル名: `NNNN-<slug>.md`(`NNNN`は0001から始まる連番、`slug`は英語ケバブケース)
- 本文構成: `## Status` / `## Context` / `## Decision` / `## Consequences` の4セクション
  - Status: `Accepted` / `Superseded by 000X` 等
  - Context: 何が問題だったか、実データや制約の根拠
  - Decision: 何を選び、なぜその代替案を選ばなかったか
  - Consequences: この決定によって生じる制約・既知の限界・将来の再検討条件

### 既存ADR

`docs/archive/adr/0001`〜`0010`(旧v1/cc-profiler、廃止済み・アーカイブ): 重複行畳み込み、hit_rate二系統化、サブエージェント紐付け〔0008でSuperseded〕、thinking指標差し替え、compaction間接プロキシ、トークナイザ選定、H1b Bash限定、sidechain不在確認、subagent meta.json、出力スキーマのメタデータ分離。

`docs/adr/0011`〜`0019`(cc-profiler2、spec2 v2.0対応): サブエージェント紐付け・Agentツール名継承、thinking/compaction代替指標継承、output_diff_score定義、類似inputリトライ検出定義、レート力学のTZ/バケット、信頼度タグR/P/F/X語彙化、newgen uncached_est定義継承、subagent_tokens_estの定義差異(v1はcontent込み・v2はCR+CCのみ)、findings.mdの[X]シグナル未確定表記運用。

`docs/adr/0020`: v1(旧`src/cc_profiler/`)廃止に伴い、v2が依存していた共有コア部品を`src/cc_profiler2/core/`へ物理移動した経緯。

実装再開時はまず `docs/spec2` と `docs/adr/` を読んで経緯を把握してから着手する。旧v1の仕様・設計判断の経緯を追う場合は `docs/archive/` を参照する。

## ドキュメント構成

- `docs/spec2` — 仕様書(v2.0、cc-profiler2対象。三点セット出力・信頼度タグ・C6〜C9候補追加)
- `docs/adr/` — 意思決定記録(0011〜がcc-profiler2、0020は旧v1コアのcc-profiler2への統合経緯)
- `docs/archive/` — 廃止済みv1(`spec.md`/`design.md`/ADR 0001〜0010)の保存先

## cc-profiler2の内部構成

`src/cc_profiler2/`は単独CLIとして完結する。`src/cc_profiler2/core/`配下(jsonl_reader/merge/tokenizer/discovery/errors/models/subagent_linker/metrics.session_metrics/metrics.toolresult_metrics/metrics.drift)は旧v1実装からの移植(経緯は[ADR-0020](docs/adr/0020-v1-removed-core-modules-relocated-under-cc-profiler2-core.md)参照)。出力先は`cc_profiler2_out/`。
