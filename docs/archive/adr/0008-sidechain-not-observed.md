# 0008: 系統1(isSidechain)の実在確認結果

## Status
Accepted

## Context
ADR-0003で「系統1(isSidechain+parentUuid)の実在比率は未確定、実装着手時に再走査して判断する」としていた。`jsonl_reader.py`/`subagent_linker.py`実装着手にあたり、`~/.claude/projects/`配下の全JSONLファイル(`subagents/`配下を除く)を対象に、`isSidechain`フィールドの値を全数走査した。

- 走査対象: 全セッションJSONLファイル、合計18385行
- `isSidechain: true` の出現数: **0件**
- 一方で系統2(`subagents/agent-<id>.jsonl`形式の別ファイル)は77ファイル実在を確認

`isSidechain`フィールド自体はほぼ全行に存在するが、観測された値は常に`false`だった。

## Decision
- 系統2(別ファイル + `toolUseResult.agentId`)を唯一の実運用経路として実装する。
- 系統1(isSidechain方式)のコードパスは実装しない。ADR-0003で「保険として実装する」としていた方針を撤回する。理由: 実データで1件も観測されない仕組みに実装・テストコストをかけるのは過剰設計であり、YAGNIに反する。将来`isSidechain: true`を持つ行が確認された場合、そのときのデータ構造を見てから実装する方が確実。
- `subagent_linker.py`は系統2のみをサポートする単純な実装とする。

## Consequences
- 将来Claude Code側の仕様変更で`isSidechain: true`が実際に使われるようになった場合、本ツールはそのサブエージェント連鎖を検出できない(捕捉漏れ)。`docs/spec.md` 9章の限界に追記が必要になった時点で対応する。
- ADR-0003の「系統1を保険として実装する」という決定はこのADRにより上書きされる(ADR-0003のStatusを更新)。
