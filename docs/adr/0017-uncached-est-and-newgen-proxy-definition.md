# 0017: newgen_tokens(新規生成系プロキシ)のuncached_est定義はv1決定7を継承する

## Status
Accepted

## Context
spec2 §6は新規生成系プロキシを`CC + uncached_est`と定義するが、`uncached_est`(キャッシュ非経由の新規入力content自前トークン化)の具体的な算出範囲は明記していない。v1はdesign.md決定7で「hit_rate_strict」計算のために「直前user行のcontent(発話+新規tool_result)のみを対象、過去assistant contentは含めない」という範囲を確定していた。

## Decision
`src/cc_profiler2/metrics/proxies.py`の`uncached_est`は、v1決定7と同じ範囲を採用する: 各`user`ロールのLogicalTurnのcontent自前トークン化合計(`token_breakdown.total`)をセッション全体で合算する。assistant側のtext/thinking/tool_use分は含めない(それらはCC/CRで別途課金されるため、userターンのみがキャッシュ非経由の新規入力の代理として意味を持つ)。

## Consequences
- v1の`hit_rate_strict`とv2の`newgen_tokens`は同じ`uncached_est`定義を共有するため、両CLIで同一セッションに対する新規生成系の傾向は一貫する。
- サブエージェントのuserターン(タスク指示文)もuncached_estの対象に含めるかは明示していないが、v2の`newgen_tokens`は親セッションのターンのみを対象とし、サブエージェント分は`subagent_tokens_est`(CR+CCのみ)で別枠管理する(spec2 12.1列構成に合わせた設計判断)。
