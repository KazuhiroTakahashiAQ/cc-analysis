# 0010: 出力スキーマのメタデータ分離とskill/sub agentによる分析時読込制御

## Status
Accepted

## Context
本ツールの出力(`sessions.csv`・`repeated_commands.csv`等)は別セッションのAI Agentが分析する前提だが、CSVヘッダは列名しか持たず、`hit_rate_proxy`が何か・estimateかexactか・どの仕様決定(design.md 2章の決定番号)に基づくかはCSV単体からは分からない。分析エージェントが都度`design.md`や`models.py`を読んで列の意味を把握すると、それ自体がコンテキストを消費する。

加えて`repeated_commands.csv`はセッション数×top-nに比例して行数が増える(実行時点で353行)最大の表であり、分析の都度全件Readするとコンテキストを不要に圧迫する。`sessions.csv`も列数が27あり、特定セッションの深掘り以外では全列が要らない場面が多い。

## Decision
- 列メタデータ(名前・型・単位・信頼性区分`exact`/`estimate`/`proxy`・説明文)を`src/cc_profiler/schema_meta.py`に静的定義として持ち、`writers/schema_writer.py`が実行時の行数と合成して`schema.json`を出力先ディレクトリに書き出す。
  - 代替案1: CSVヘッダ行にコメント埋め込み → CSV標準に反し、csvパーサ側で余計な処理が要るため却下。
  - 代替案2: 列メタデータをMarkdown表としてdesign.mdのみに置く(現状維持) → 実行結果ディレクトリと仕様書が分離しており、分析エージェントが2箇所を横断する必要があるため却下。
  - 採用: 実行結果と同じディレクトリに`schema.json`として同梱する。1回の実行が自己完結し、design.md/models.pyを読まずに済む。
- `schema.json`には列メタデータに加え、`reading_order_hint`(読む順序の推奨: run_meta.json → schema.json → narrative.md → 小規模CSV → sessions.csv → repeated_commands.csv)と、`dominant_driver_metrics`(cross_summary.csvのmetric列とH1〜H5仮説の対応表)を含める。分析エージェントが横断集計の意味を都度aggregate.pyのソースを読まなくても把握できるようにするため。
- 分析時の具体的な読込手順(いつ全読みしてよいか、いつgrep/awkで絞るか、いつsub agentに委譲するか)はコード側ではなく`.claude/skills/analyze-cc-profiler-output/SKILL.md`に記述する。ツール本体(cc_profiler)はCLIとして分析手順を強制する立場になく、spec.md 2章の非目標(常駐・リアルタイム制御)とも整合しないため、実行手順の強制はスキル側の責務とする。
- `repeated_commands.csv`のような無制限に増える表への開放的な横断質問(例:「全セッションを通じて最も無駄なコマンドは何か」)は、同skillから`cc-profiler-analyst` sub agentへの委譲を推奨する。sub agentは生CSVを主スレッドに転記せず、絞り込んだ結果のみを返す。

## Consequences
- `schema.json`はCSVスキーマ(dataclass定義)と手動で同期させる必要がある。`models.py`の`SessionProfile`等のフィールドを追加・変更した際は`schema_meta.py`の対応するcolumns定義を同時に更新しないと乖離する。CIでの自動検証は現状なし(将来的にdataclass fieldsとschema_meta.pyのキー集合を突き合わせるテストの追加を検討)。
- `aggregate.py`の`_METRIC_DEFS`と`schema_meta.py`の`DOMINANT_DRIVER_METRICS`も同様に手動同期が必要。
- skill/sub agentはClaude Code側の設定であり、本ツールをCLI単体で使う場合(Claude Code以外から実行する場合)には効果がない。その場合は従来通り`schema.json`を人間が読んで列の意味を把握する。
