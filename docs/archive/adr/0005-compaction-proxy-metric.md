# 0005: compaction検出の間接プロキシ化(H3)

## Status
Accepted

## Context
spec.md 5章H3は「compaction境界レコード数」を指標の一つとして挙げている。実データで観測された`type`フィールドの値(`user`, `assistant`, `system`, `attachment`, `last-prompt`, `mode`, `permission-mode`, `file-history-snapshot`, `deferred_tools_delta`, `skill_listing`, `hook_success`, `hook_additional_context`, `plan_mode`, `auto_mode`等)の中に、compaction(要約による文脈圧縮)を直接示す専用のtype値やフラグは見つからなかった。

このため、compactionの発生回数を直接カウントする手段はJSONLには存在しない。

## Decision
直接カウントを諦め、間接プロキシ指標`compaction_suspected_events`に差し替える。
- 定義: セッション内の論理レコードをターン順に並べ、あるターンの`cache_read_input_tokens`が直前ターンの`cache_read_input_tokens`の一定割合(既定40%、CLI引数`--compaction-drop-ratio`で変更可)以下に急減した回数をカウントする。
- ただし、`model`列が変化したターン(モデル切替)と同時に起きたCR急減は、compactionではなくモデル切替起因の可能性が高いためカウントから除外する。
- 列名を`compaction_events`ではなく`compaction_suspected_events`とし、確定検出でないことを列名自体で示す。

9章「既知の限界」に「compactionを示す専用フィールドはJSONLに存在しないため、CR急減という間接シグナルによる推定値であり、実際のcompaction発生回数と一致する保証はない」と明記する。

## Consequences
- `compaction_suspected_events`はfalse positive(セッション再開など別要因によるCR急減)を含みうる。narrative.pyでこの指標を根拠に文を生成する際は必ず「疑い」「推定」という言葉を使う。
- `--compaction-drop-ratio`の既定値40%は経験則であり、実データでの検証(実装フェーズの検証手順を参照)を経て調整される可能性がある。
