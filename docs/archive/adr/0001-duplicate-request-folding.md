# 0001: リクエスト重複行の畳み込み方式

## Status
Accepted

## Context
セッションJSONLでは1つのAPIリクエストが複数行に分割されて記録される。spec.md(v1.1)4章は「1リクエスト1レコードに畳む。畳まないと合計が膨れる」とだけ述べており、具体的な畳み方(どの値を採用するか)は未定義だった。

実データを直接検証したところ、同一`requestId`を持つ複数行(通常3〜4行、それぞれ別の`uuid`)には次の構造があることが判明した。
- `message.usage`(`cache_read_input_tokens`, `cache_creation_input_tokens`, `output_tokens`, `input_tokens`)は**全行で完全に同一の値**が複製されている。
- `message.content`は**行ごとに1ブロックのみ**を持つ(例: 1行目=`thinking`、2行目=`text`、3〜4行目=`tool_use`)。1つのアシスタントターンの中身が複数行にストリーミング的に分割されている。

この構造を踏まえずに単純に「requestIdが同じ行のusageを合計する」実装をすると、CR/CCが行数倍(3〜4倍)に膨れ、hit_rate_proxy等の全指標が歪む。

## Decision
`requestId`(存在しない行は`message.uuid`)でグルーピングし、「論理レコード(LogicalTurn)」を1つ生成する。
- usageは代表1行(グループ内でタイムスタンプが最後の行)から採用する。合算はしない。
- content(text/thinking/tool_use)はグループ内の全行のcontentブロックを出現順に連結し、1ターン分の本文として扱う。
- `requestId`を持たない行(user入力、system、file-history-snapshot等)は単独レコードとして扱う。

## Consequences
- 全ての指標計算(H1〜H5)はこの畳み込み後のLogicalTurn単位でのみ行い、生JSONL行単位の再集計は行わない。
- 実装上、`merge.py`が最も実データ依存度の高いロジックになるため、実際に確認した重複requestIdグループを匿名化してテストfixture化し、最初に単体テストで検証する。
- 前提(全行のusageが同一値)が将来のClaude Codeバージョンで崩れる可能性はゼロではない。もし崩れた場合は代表1行方式が誤った値を拾うリスクがあるため、実装時にusage値が行ごとに異なるケースを検知したら警告を出し、run_meta.jsonに記録する防御的チェックを入れる。
