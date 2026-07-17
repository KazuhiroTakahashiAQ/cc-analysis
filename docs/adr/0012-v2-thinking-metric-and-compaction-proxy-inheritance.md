# 0012: v2のthinking指標(C4)とcompaction指標(C3/12.1)もv1の代替定義を継承する

## Status
Accepted

## Context
`docs/spec2` C4は「thinkingブロックの自前トークン化」を記述指標として定義しているが、v1実装時の実データ検証(ADR-0004、design.md事実B)で、`thinking`テキストフィールドは大半が空文字列であり、実体は同ブロックの`signature`(暗号署名、base64)のみであることが判明していた。同様にspec2 12.1の`compaction_events`列も、専用レコードが存在しない(ADR-0005、design.md事実C)という制約に抵触する。

## Decision
- v2の`thinking_tokens_est`列はspec2の列名をそのまま使うが、実体は`thinking`テキストの自前トークン化であり、ADR-0004の事実によりほぼ常に0に近い値になる。この限界をschema.jsonの列説明に明記し(`src/cc_profiler2/schema_meta.py`)、補助として`thinking_block_count`/`thinking_signature_bytes_est`という拡張列を12.1の末尾に追加する(v1のthinking 3指標分割方針の継承)。findings.mdのC4評価もブロック数を頻度の代理指標として扱い、「実額は復元不能[X]」と明示する。
- v2の`compaction_events`列は、v1の`compaction_suspected_events`(前ターン比でCRが閾値以下に急減した回数、モデル切替と同時のものは除外)をそのまま呼び出して充当する(`cc_profiler.metrics.session_metrics.compaction_suspected_events`をimport再利用)。列名はspec2準拠だが、schema.jsonで信頼度タグ[P]・「専用レコード不在のため間接プロキシ」である旨を明記する。

## Consequences
- v2のthinking_tokens_est/compaction_eventsの実データ値は、v1のthinking_text_tokens_est/compaction_suspected_eventsの値と(計算元が同一関数のため)完全に一致する。実データ突合で確認済み。
- spec2がC4/12.1で意図した「thinkingの実額」「compactionの直接カウント」は依然として測定不能。将来Claude CodeがJSONLにthinking全文やcompaction境界レコードを記録するようになった場合、本ADRをSupersededとして再実装する。
