# 0016: v2の信頼度タグ語彙をspec2準拠のR/P/F/Xに変更し、v1 schema.jsonと共存させる

## Status
Accepted

## Context
v1の`schema_meta.py`(ADR-0010)は信頼度を`exact`/`estimate`/`proxy`の3値で表現していたが、`docs/spec2` §4は`[R]`(正確)/`[P]`(プロキシ)/`[F]`(ヒューリスティック)/`[X]`(JSONL外)の4値タグを仕様として定義している。両者は概念的に近いが1対1対応ではない(v1にはヒューリスティック相当の明示区分がなく、JSONL外を表す値も無い)。

## Decision
`src/cc_profiler2/schema_meta.py`は独立した新モジュールとし、`reliability`フィールドの値をspec2準拠の`"R"|"P"|"F"|"X"`の文字列にする。v1の`exact`/`estimate`/`proxy`語彙とは変換対応表を作らず、v2側で全列を仕様書の定義に沿って新規に判定し直す(v1列との機械的対応付けは行わない)。
出力先(`cc_profiler2_out/`)がv1(`cc_profiler_out/`)と分離されているため、両者のschema.jsonが異なる語彙を使っていても実行時に衝突しない。

## Consequences
- 同じ意味の列(例: `structural_baseline`)がv1では`proxy`、v2では`P`と表記され、文字列としては異なるが意味は同一。将来v1とv2のschema.jsonを機械的に比較・統合したい場合は変換表を別途用意する必要がある。
- v2のみ「単独で結論に使わない」ヒューリスティック区分[F]を明示的に持つため、C6のリトライ検出やC9のモデルミスマッチのような弱い指標をv1より正確に分類できる。
