# 0018: v2のsubagent_tokens_estはCR+CCのみとし、v1のcontent自前トークン化分を含めない

## Status
Accepted

## Context
v1/v2の実データ突合(全55セッション、`/tmp/cc1_full`と`/tmp/cc2_full`のsessions.csv比較)で、`subagent_count`・`compaction_events`・`hit_rate_proxy`・`cache_read_total`等は全セッションで完全一致した一方、`subagent_tokens_est`は全セッションでv1がv2より大きい値になることが確認された。

原因を追跡した結果、v1の`build_profile`(`cc_profiler/metrics/session_metrics.py`)は`subagent_tokens_est = sub_cr + sub_cc + subagent_content_tokens`(サブエージェントturnsのcontent自前トークン化合計も加算)と定義しているのに対し、v2の`build_session_metrics`は`subagent_tokens_est = sub_cr + sub_cc`のみ(spec2 §9 C5の記述指標「Task回数 + サブエージェント帰属トークン(CR+CC)」の字面どおり)としていたためだった。

## Decision
v2はspec2 C5の記述指標定義(CR+CCのみ)をそのまま採用し、v1のcontent加算方式は踏襲しない。理由:
- spec2 C5は明示的に「サブエージェント帰属トークン(CR+CC)」と記述しており、v1のcontent加算はv1独自の拡張(design.md決定には無い実装判断)だった。
- CR+CCのみにすることで、親セッションの`throughput_tokens`(CR+CCベース)と同じ単位系になり、`hit_rate_proxy_with_subagents`の分子・分母(CR/CCベース)とも整合する。

## Consequences
- v1とv2の`subagent_tokens_est`は同一セッションで異なる値になる(v1の方が常に大きい)。両CLIの出力を横並びで比較する利用者は、この列が指標定義自体が異なることに注意する必要がある。schema.jsonの列説明に明記済み。
- 他の全共通列(cache_read_total等12列)は完全一致することを実データで確認済みであり、v1/v2間のロジック移植自体に誤りがないことの裏付けとなった。
