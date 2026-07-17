# Claude Code 自己消費プロファイラ 仕様書

版: v1.1 / 想定言語: Python(stdlib 中心)/ 実行形態: ローカル・バッチ・手動起動

変更履歴: v1.1 — H1 を H1a(単発)/H1b(反復)に分割。反復コマンド累積の指標・出力表(7.1b)を追加。

---

## 1. 目的

自分自身の Claude Code の使い方について、「なぜ rate limit に早く到達するのか」の**構造的原因を、直近30日ぶんのセッション記録から事後に特定する**診断ツール。出力は次の2種を対にする。

- 定性サマリー:「あるセッションでは○○が多い」「直近30日を通して△△が膨れ上がっている」
- その根拠となる、行単位でトレース可能な定量データ(表)

定性文は必ず定量表の行(session_id + 指標値)に還元できること。定性文は表の要約に過ぎない、という構造を守る。

## 2. スコープと非目標

### スコープ
- 対象は**自分1人**のローカルセッション。人と人の比較はしない。
- 分析範囲は**直近30日**(転がりながら自壊する窓)。長期トレンドは追わない。
- 実行は**気になった時に適宜**。常駐・リアルタイム監視はしない。
- 完全ローカル・オフライン。外部バックエンド(Prometheus/Loki/OTel)も、独自のアーカイブも持たない。

### 非目標(明示的にやらないこと)
- リアルタイム防止・ガードレール(実行中に消費を止める機能)。これは別レイヤ(statusline 閾値警告 / OTel ライブアラート)の仕事。
- 上限消化率(プラン使用率の何%)。これはローカルデータからは算出不可能で、API 応答ヘッダ経由でしか取れない。本ツールは「消費源の相対的な帰属とセッション比較」までを担う。
- 何ヶ月にもわたる長期比較。skill / agent / CLAUDE.md の追記と Claude Code 本体更新が頻繁で、長期比較は環境要因(環境ドリフト)が支配的になり信頼できないため、意図的に範囲外とする。
- チーム横断・多人数集計。

## 3. 入力

- 主入力: `~/.claude/projects/<エンコード済みプロジェクトパス>/<session-id>.jsonl`(1行1 JSON の append-only)。
- サブエージェント: セッション配下のサブエージェント transcript も読み、`parentToolUseId` / `agentId` / `agentType` で親セッションに帰属させる。
- 時間窓フィルタ: 各レコードの `timestamp` が `[now - 30日, now]` に入るものだけを分析対象にする。**ファイルの mtime は判定に使わない**(mtime は外部要因で書き換わり信頼できない)。

### 入力に関する既知の前提(重要)
- 直近30日より古いセッションは、そもそも Claude Code 既定の `cleanupPeriodDays: 30` により起動時に削除済みの可能性が高い。よって「30日窓」はデータ側の制約とも一致する。
- ただし mtime 基準の誤削除、`claude -p --setting-sources local` による保持設定の無視、クラウド同期(iCloud/OneDrive 等)配下での mtime 書き換えにより、**30日未満でも欠落している場合がある**。本ツールは欠落を検知できないため、対象期間内のファイル数・日付カバレッジを出力に含め、抜けがあれば明示する。

## 4. データ信頼性の前提(設計の要)

JSONL のトークン会計フィールドは信頼できるものと壊れているものが明確に分かれる。**壊れたフィールドに依存しない**ことを設計原則とする。

| フィールド | 信頼性 | 扱い |
|---|---|---|
| `usage.cache_read_input_tokens` (CR) | 正確 | そのまま使う |
| `usage.cache_creation_input_tokens` (CC) | 正確 | そのまま使う |
| `usage.input_tokens` | **不正確**(ストリーミング中のプレースホルダ、多くは1) | 使わない |
| `usage.output_tokens` | **不正確**(途中スナップショット、thinking を除外) | 使わない |
| メッセージ本文(text / thinking / tool_use / tool_result の content) | 正確 | 自前トークン化して使う |
| 構造(tool 名、timestamp、model、サブエージェント連鎖) | 正確 | そのまま使う |

### 必須の前処理
- **重複除去**: 1リクエストが同一 `requestId`(なければ `message.uuid`)で複数行に分割される。集計前に必ず1リクエスト1レコードに畳む。畳まないと合計が膨れる。
- **自前トークン化**: 本文由来のトークン量は usage フィールドではなく、content を tiktoken 等で数えた推定値を使う。output/thinking の正確な課金トークンは JSONL からは復元不能なので、本文ベースの推定であることを出力に明記する。

## 5. 派生指標の定義

すべて第4章の「正確」フィールドと自前トークン化のみから算出する。

- **cache 再利用率(主要指標)**
  `hit_rate_proxy = CR / (CR + CC)`(セッション合計で算出)
  正確フィールドのみで計算できる近似。低いほど「毎ターン文脈を焼き直している」= 上限に早く到達するの直接シグナル。
  補助: 新規入力 content を自前トークン化して `uncached_est` を得られる場合、`hit_rate_strict = CR / (CR + CC + uncached_est)` も併記(推定であることを明示)。
- **構造ベースライン(H2 プロキシ)**
  `structural_baseline = セッション最初のリクエストの CC`。初回のキャッシュ書き込み ≈ system prompt + tools + MCP + CLAUDE.md + 初期文脈の固定プレフィックス量の近似。
- **ピーク文脈量(推定)**
  `peak_context_est = セッション内の max(CR)`。ターンごとの CR ≈ その時点で再読込された文脈量なので、その最大値でセッションの文脈上限に近づく。
- **tool_result トークン比率(H1)**
  各 tool_result の content を自前トークン化して合計し、`sum(tool_result_tokens) / sum(全 content tokens)`。
- **最大 tool_result(単発型 H1a)**
  tool_result を自前トークン量で降順ソートし、上位N件を「どのツール(Bash/Read/Grep/Task 等)・どのターン・何トークン」で記録。**1回の巨大出力**を捕まえる軸。
- **反復ツール呼び出しの累積(反復型 H1b)**
  `Bash` の tool_use が持つ `input.command` でグルーピングし、`(実行回数, 累積トークン, 平均トークン)` を集計。降順は**累積トークン**で取る。中サイズ×高頻度(例: 自動テストの反復実行)が、単発サイズ順では上位に来ないまま累積では最大の圧迫源になるケースを捕捉する軸。
  - 正規化ルール: 引数・パスが毎回変わりうるため完全一致だと取りこぼす。既定はコマンド先頭トークン(実行ファイル名 + サブコマンド、例 `pytest`・`npm test`・`cargo test`)で丸める。丸め前後の両方を保持し、丸めキーで集計・元コマンドを代表例として1件添える。
  - 単発型(H1a)と反復型(H1b)の分離が目的。両者は対策が正反対(H1a=1回の出力量を削る / H1b=反復自体をやめる・要約・キャッシュ・出力抑制)なので、必ず区別して出す。
- **thinking 量(H4)**
  thinking ブロックの content を自前トークン化して合計(output_tokens が thinking を除外するための代替計測)。
- **サブエージェント量(H5)**
  親セッションの `Task` tool_use 回数、および連鎖するサブエージェント transcript の (CR+CC) と content トークンを親に帰属して合計。
- **セッション長 / 成長(H3)**
  ターン数、`duration = last_ts - first_ts`、ターン index に対する CR の増加傾き(単調増加 = 文脈蓄積)、compaction 境界レコード数。

## 6. 仮説マッピング(仮説 → シグナル → 指標 / 可否)

| 仮説 | シグナル | 指標 | 本ツールでの可否 |
|---|---|---|---|
| H1a ツール出力の蓄積(単発) | 大きな tool_result 直後に文脈が階段状増加・高止まり | tool_result トークン比率、最大 tool_result、CR 成長傾き | 可(主対象) |
| H1b ツール出力の蓄積(反復) | 同一コマンドの反復実行でログが累積(例: 自動テストの繰り返し) | 反復コマンド累積(コマンド別 実行回数・累積トークン) | 可(主対象) |
| H2 固定オーバーヘッド過大 | 初回から文脈が重い | structural_baseline(初回 CC) | 一部可(プロキシ)。厳密内訳は `/context` が正。 |
| H3 セッション未整理 | 文脈が多ターンで単調増加、compaction 多発 | ターン数、CR 傾き、compaction 数 | 可 |
| H4 thinking 予算過大 | 可視応答に不釣り合いな thinking 量 | thinking 量(自前計測) | 可(推定) |
| H5 サブエージェント過剰委譲 | Task 多用、サブエージェントが大量消費 | Task 回数、サブエージェント帰属トークン | 可 |
| H6 自動メモリ fork | 入力実消費が想定の約2倍 | — | **不可**(並列の不可視呼び出しで JSONL に現れない)。`/memory` オフや `DISABLE_NON_ESSENTIAL_MODEL_CALLS=1` の on/off 比較で別途検証。 |

## 7. 出力仕様

### 7.1 セッション別プロファイル(軸1)
CSV(または DataFrame)。1行=1セッション。列:
`session_id, project, start_ts, end_ts, duration_min, models, turns, hit_rate_proxy, cache_read_total, cache_creation_total, structural_baseline, peak_context_est, toolresult_token_share, top_toolresult_tool, top_toolresult_tokens, repeated_cmd_top, repeated_cmd_count, repeated_cmd_cum_tokens, thinking_tokens_est, subagent_count, subagent_tokens_est, compaction_events, cc_version(取得できれば)`

`repeated_cmd_*` は反復型(H1b)を1行に代表させる要約: `repeated_cmd_top`=累積トークン最大のコマンド丸めキー、`repeated_cmd_count`=その実行回数、`repeated_cmd_cum_tokens`=その累積トークン。

用途: 外れ値セッションの特定 →「session X は tool_result が文脈の60%、再利用率40%」「session Y は `pytest` 反復で累積が最大」。

### 7.1b 反復コマンド明細(軸1の補助表)
セッション × コマンド丸めキー単位。列:
`session_id, cmd_key, example_command, exec_count, cum_tokens, avg_tokens`
用途: 単発サイズ順では埋もれる「中サイズ×高頻度」を顕在化し、H1a と H1b を分離する。

### 7.2 横断集計・トレンド(軸2)
- 直近30日の各指標の中央値・分布・合計。
- 日次/週次のトレンド: 特に `hit_rate_proxy`、`structural_baseline`、`toolresult_token_share`。
- 外れ値フラグ: 各ドライバーの最悪デシルに入るセッション。
- 支配ドライバー分類: 各セッションで、高消費を最も説明する単一指標をラベル付け。
- データカバレッジ: 対象期間の日付ごとのセッション有無(欠落の明示)。

### 7.3 定性サマリー(トレース必須)
表から機械生成。各文に根拠(session_id/日付 + 指標値)を必ず添える。テンプレ例:
- セッション単位(単発 H1a): 「session {id}({date}, {project}): tool_result が全 content の {x}%、最大は単発の {tool} 出力 {n} tokens、cache 再利用率 {hr}% → H1a 該当」
- セッション単位(反復 H1b): 「session {id}({date}): `{cmd_key}` を {cnt} 回実行、累積 {cum} tokens(1回平均 {avg})。単発最大より大きく、圧迫源は反復実行 → H1b 該当」
- 横断: 「直近30日で cache 再利用率の中央値 {m}%、{k} セッションが {th}% 未満 → 文脈再送が恒常化」
- トレンド: 「structural_baseline が {d1}→{d2} で {p}% 増 → 固定オーバーヘッドの漸増(CLAUDE.md/MCP 追加の疑い)」

## 8. 環境ドリフトの扱い

長期比較は範囲外だが、30日窓の内側でも skill/agent/CLAUDE.md の追記や本体更新は起こる。分析者がドリフトを使用パターンの変化と誤認しないよう、**環境マーカーをセッションごとに記録**する。

- `model`(切替の可視化)
- `structural_baseline`(CLAUDE.md/MCP 量の変化プロキシ)
- `cc_version`(JSONL に含まれる場合)

指標のジャンプが環境マーカーの変化と同時に起きていれば、それは使い方ではなく環境要因と判別する。判別材料を出力に載せることまでが本ツールの責務で、環境要因の除去(正規化)まではしない。

## 9. 既知の限界

- output / thinking の**正確な課金トークンは算出できない**(JSONL 制約)。本ツールの thinking 量・content トークンは自前推定値。絶対額が要る場面では `/context`・statusline・Console と突き合わせる。
- H2 の厳密な内訳(system/tools/MCP/CLAUDE.md 別)は JSONL に現れない。`structural_baseline` は総量プロキシに留まる。厳密には `/context` が一次情報。
- H6(自動メモリ fork)は原理的に検出不可。
- 上限消化率(%)は出せない(API ヘッダ必須)。
- 30日窓内でも、mtime 誤判定・`-p` 上書き・クラウド同期により欠落しうる。カバレッジ出力で抜けは可視化するが、消えたデータは復元できない。

## 10. 実行運用

- CLI として手動起動。引数例: 対象日数(既定30)、プロジェクト絞り込み、上位 tool_result 件数 N、出力先。
- 依存は最小(stdlib + トークン推定用ライブラリ1つ程度)。ネットワーク不要。
- ツール自身は状態を持たない(毎回その時点の JSONL を読む)。独自アーカイブはしない — 30日窓・適宜実行の運用方針に従う。

---

## 参照(load-bearing な事実の根拠)

- 30日既定保持と `cleanupPeriodDays`、起動時 cleanup: Claude Code 公式 Data usage ドキュメント、および GitHub issues #59248 / #62959 / #64999。
- `cleanupPeriodDays: 0` が永久保持ではなく persistence 無効になる: GitHub issue #23710。
- `-p --setting-sources local` が保持設定を無視し30日既定で全消し: GitHub issue #45903。
- `input_tokens` プレースホルダ / `output_tokens` の thinking 除外・途中値、cache 系は正確、要重複除去: GitHub issues #27361 / #28197、および JSONL 解析検証記事(gille.ai)。
- JSONL スキーマ(content ブロック、tool_use/tool_result、usage、サブエージェント連鎖 parentToolUseId/agentId): claude-dev.tools JSONL format、session file format 解説。
- 上限消化率はローカル不可・API ヘッダ必須: GitHub issue #33978。
