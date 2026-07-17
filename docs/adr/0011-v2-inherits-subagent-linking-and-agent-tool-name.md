# 0011: cc-profiler2はサブエージェント紐付け方式(ADR-0008/0009)をそのまま継承する

## Status
Accepted

## Context
`docs/spec2` §3/§5は`parentToolUseId`というフィールドでサブエージェントを親に紐付けると記述しているが、v1実装時の実データ検証(ADR-0003/0008/0009)で、このフィールドは実在せず、実際は`toolUseResult.agentId` + `<session-dir>/subagents/agent-<id>.jsonl` + `agent-<id>.meta.json`の系統2のみが機能することが確定済みだった。またサブエージェント起動ツールの実際の名前も`Task`ではなく`Agent`であることが判明していた(ADR-0009)。

cc-profiler2(v2)を新規実装するにあたり、spec2の字面をそのまま実装すると同じ不整合(存在しないフィールドへの依存)を再現することになる。

## Decision
v2でもv1のADR-0008/0009の結論をそのまま採用する。
- `cc_profiler2.subagent_loader.load_subagents_v2`は`cc_profiler.subagent_linker.find_agent_ids`(toolUseResult.agentId収集)をそのまま呼び出す。
- 子ファイルの発見・meta.json読込はv1と同じディレクトリ規約(`<session-dir>/subagents/agent-<id>.{jsonl,meta.json}`)に従う。
- v1との差分は、meta.jsonから`agentType`だけでなく`description`/`toolUseId`/`spawnDepth`も読み、親側`toolUseResult`行のtimestampを`spawn_ts`として保持する点のみ(C5のctx_overlap_rate計算に必要なため)。
- `Agent`ツール名の実データ確認もv1と同じであり、v2側でツール名に依存するロジック(サブエージェント起動検出)は持たない(agentIdの存在のみで判定するため影響なし)。

spec2の字面(`parentToolUseId`、`Task`)は仕様書側の記述として残っているが、実装はADR-0008/0009の実データ確認を優先する(既存CLAUDE.md運用ルール、および本プロジェクトのユーザー決定「spec2仕様優先、物理的に不能な箇所は実データ検証済み代替」に基づく)。

## Consequences
- spec2の`parentToolUseId`という語をそのまま検索してもコード上には出てこない。将来spec2を改訂する際は、この語を`toolUseResult.agentId`方式に修正すべきである。
- v1/v2で紐付け方式が同一のため、両CLIのsubagent_count列は同一セッションに対して常に一致する(実データで確認済み)。
