---
name: analyze-cc-profiler2-output
description: cc_profiler2_out配下のcc-profiler2出力(sessions.csv/findings.md/schema.json等、spec2 v2.0形式)を分析する際に使う。「rate limitに早く到達する原因を調べて」「どのセッションが重いか」「サブエージェントの重複読込は多いか」等、cc_profiler2の実行結果を読んで診断する依頼で使用する。CSVを不要に全読みせず必要な範囲だけ読み込むための手順を示す。
---

# cc-profiler2出力の分析手順

cc-profiler2(spec2 v2.0、本プロジェクト)の出力は1回の実行あたり14ファイル・最大で数百行のCSVを含む。`docs/spec2`やmodels.pyを都度読んだり、CSVを無条件に全文Readするとコンテキストを不要に消費する。以下の順序で「小さいものから読み、大きいものは絞り込む」ことを徹底する。

単一指標の裸出しをせず、`findings.md`が記述指標+支持+反証+交絡の三点セットで結論を断定しない形式になっている(spec2 §7)。回答時もこの原則を引き継ぎ、支持シグナルだけを見て断定しない。

## 0. 対象run_dirの特定

```bash
ls -dt cc_profiler2_out/*/ | head -1   # 最新run。過去分と比較する場合は複数指定
```

## 1. 読む順序(小さい順)

1. **`run_meta.json`**(数十行) — 必ず最初に読む。`tokenizer_fallback_used`、`sessions_excluded_empty_window`、`unresolved_agent_ids`、`subagent_meta_missing`、`is_error_field_missing_results`、`issues`を確認し、以降の数値解釈に注意点がないか把握する。
2. **`schema.json`** — CSVの列名だけでは分からない「意味・単位・信頼度タグ」をここで把握する。`docs/spec2`や`src/cc_profiler2/models.py`を読みに行く前に、まずこれで済むか確認する。信頼度タグは4値:
   - `R` 正確(信頼できるusageフィールド or 自前トークン化)
   - `P` プロキシ(方向は正しいが課金実額ではない)
   - `F` ヒューリスティック(誤差大、**単独で結論に使わない**)
   - `X` JSONL外(本ツールでは取得不能。データが無いだけで「0」ではない)

   `reading_order_hint`キーに本手順と同趣旨の推奨順序が入っている。
3. **`coverage.csv`**(数十行以下、全読みしてよい) — 窓内の日付ごとのセッション有無。0の日はデータ欠落の可能性があり、以降の合計値・集中度が過小評価されうる。
4. **`concentration.csv`**(§0集中度、数十行) — **findings.mdより先にここを見る**。上位k件セッション/コマンドへの占有率(throughput系・newgen系・command系)。占有率が高い(episodic)なら該当セッションの個別候補を、低い(systemic)ならC2/操作習慣系の候補を優先して読む、という掘り下げ方針をここで決める。
5. **`findings.md`** — 三点セット形式の考察サマリー。**質問の多くはここで完結する**。候補ごとに`記述`/`支持`/`反証`/`交絡`/`状態`が並ぶ。`状態`が「未確定」のものは追加調査(目視・A/B実験)が必要という意味であり、断定して回答しない。
6. **小規模CSV**(`cross_summary.csv` / `trends.csv` / `drift_log.csv`、いずれも数十行以下) — 全読みして問題ない規模。

## 2. 大きい表は絞り込んでから読む

- **`sessions.csv`**(1行=1セッション、41列): concentration.csv/findings.mdで見当をつけた上で、必要な列・行だけ抜き出す。

  ```bash
  RUN=$(ls -dt cc_profiler2_out/*/ | head -1)

  # 特定セッションの全指標
  python3 -c "import csv; r=csv.DictReader(open('$RUN/sessions.csv'));
  [print(row) for row in r if row['session_id']=='<session_id>']"

  # 特定指標だけ全セッション横断(throughput/newgen両系統を必ず併記して見る)
  python3 -c "import csv; r=csv.DictReader(open('$RUN/sessions.csv'));
  [print(row['session_id'], row['throughput_tokens'], row['newgen_tokens'], row['hit_rate_proxy']) for row in r]"
  ```

- **`repeated_commands.csv`** / **`subagents.csv`** / **`redundant_reads.csv`** / **`errors.csv`**(いずれもセッション数×明細件数に比例して大きくなる表): **全文Readしない**。`session_id`で必ず絞り込む。

  ```bash
  awk -F, -v sid="<session_id>" '$1==sid' "$RUN/repeated_commands.csv"
  ```

- **`rate_timeline.csv`**(1時間バケット×窓日数に比例): 全期間のピーク位置を見たいだけなら`throughput_peak_ratio`/`newgen_peak_ratio`が1.0に近い行だけ抽出する。

  ```bash
  python3 -c "import csv; r=list(csv.DictReader(open('$RUN/rate_timeline.csv')));
  print(max(r, key=lambda x: float(x['throughput_peak_ratio'])))"
  ```

## 3. sub agentへの委譲判断

以下に該当する質問は、自分でCSVを読み進めるのではなく `cc-profiler2-analyst` サブエージェントに委譲する。理由: 生CSVを主スレッドに読み込まず、絞り込んだ結果だけを受け取れるため。

- 質問が特定session_idに閉じず、**全セッション・複数runディレクトリを横断**する(例:「直近30日で最も無駄なコマンドは何か」「サブエージェントの文脈重複率が高いセッションを全部挙げて」)。
- `repeated_commands.csv`/`subagents.csv`/`redundant_reads.csv`/`errors.csv`全体を対象にした集計・ソート・上位N抽出が必要(sessions.csvの`repeated_cmd_top`等は1セッション1行の要約に過ぎず、全件はここにしかない)。
- 複数の`cc_profiler2_out/<timestamp>/`を比較するトレンド分析。

該当しない(自分で完結させてよい)場合: findings.mdの特定候補の裏取り、単一session_idの深掘り、小規模CSVの参照。

## 4. 回答時の注意(spec2 §7の三点セット原則を引き継ぐ)

- `P`/`F`区分の指標(schema.json参照)を断定的に「正確な値」として述べない。`F`は単独で結論の根拠にせず、`R`区分の指標と一致したときのみ採用する(spec2 §13)。
- 「原因は」「犯人は」のような断定語を使わない。findings.mdの`状態`が「未確定」の候補は、そのまま「未確定」として回答する。反証・交絡を無視して支持シグナルだけを根拠にしない。
- 各所見にはsession_id(+日付)を必ず添える。
- 消費量に関する主張は throughput系(CR+CC)・newgen系(CC+uncached_est)の**両方**を確認し、乖離があれば「単系統では断定できない」旨を添える(spec2 §6)。
- データから判断できないこと(課金実額、H6相当の自動メモリfork、上限消化率%等)は「不可」と明言し、推測で埋めない。
