# 0009: サブエージェント紐付けの実装確定(meta.json発見、ADR-0008の走査範囲訂正)

## Status
Accepted

## Context
`subagent_linker.py`実装にあたり、実際のサブエージェントリンク(`toolUseResult.agentId`)の実例を1件深掘りした結果、ADR-0008の前提に誤りがあったことと、新たな有用フィールドが判明した。

1. **ADR-0008の走査範囲の誤り**: ADR-0008は「`isSidechain: true`が全セッション18385行中0件」としたが、この走査は`subagents/*.jsonl`を除外した親ファイルのみを対象にしていた。`subagents/`配下のファイルを含めて再走査すると、親ファイル側(61ファイル、18523行)は引き続き0件だが、**サブエージェント別ファイル側(77ファイル、2933行)は100%が`isSidechain: true`**だった。
   → `isSidechain`は「同一ファイル内で親行とサブエージェント行が混在する」ことを示すマーカーではなく、「このJSONLファイル自体がサブエージェントのトランスクリプトである」という自己申告マーカーだった。ADR-0003が想定した「系統1(同一ファイル内isSidechain混在)」は実在せず、独立した紐付け系統ではない。ADR-0008の「系統1は実装しない」という結論(系統2のみをサポートする)自体は変わらないが、その理由付けを訂正する。
2. **`agent-<id>.meta.json`の発見**: `<session-dir>/subagents/`配下には`agent-<agentId>.jsonl`と対になる`agent-<agentId>.meta.json`が存在し、`{"agentType": "...", "description": "...", "toolUseId": "...", "spawnDepth": N}`という構造化データを直接持っていた。ADR-0003は「agentType相当は親側`Task`(実際のツール名は`Agent`)の`tool_use.input.subagent_type`から取得する」としていたが、meta.jsonから直接取得する方が単純かつ確実(親側tool_useを探索する必要がない)。
3. 親側でサブエージェントを起動するツールの実際の名前は`Task`ではなく`Agent`だった(spec.md/design.mdの記述`Task`はGitHub Issue等の一般名称に基づく想定であり、本環境の実データでは異なる)。ただし本ツールはmeta.jsonからagentTypeを取得するため、この名前の違いはロジックに影響しない。

## Decision
- `subagent_linker.py`は`agent-<agentId>.meta.json`を優先的に読み、`agentType`を取得する。meta.jsonが存在しない/壊れている場合のみ、親セッション側で`tool_use_id`が一致する`tool_use`ブロックの`input.subagent_type`を探すフォールバックを用意する。
- 親行 → 子ファイルの突合は、親の`tool_result`行が持つ`toolUseResult.agentId`を鍵に`<session-dir>/subagents/agent-<agentId>.jsonl`を読む、というADR-0003/0008の方針のまま変更しない。
- サブエージェントファイル自体の`isSidechain`値は紐付けロジックでは参照しない(常にtrueであり判別に使えないため)。将来的にサブエージェント判定の妥当性検証(念のためのアサーション)に使う程度に留める。

## Consequences
- ADR-0003は「Superseded by 0008」のままで問題ないが、0008の理由付け(系統1が0件)は本ADRにより「親ファイル内では0件、ただし別ファイル内では100%」という正確な理解に訂正される。
- meta.jsonを主経路にすることで、`subagent_type`解決のために親ファイル全体を逆引きする処理が不要になり実装が単純化される。
- meta.jsonが見つからない場合(将来のバージョンでフォーマットが変わった場合等)はagentTypeが空文字のまま出力される。run_meta.jsonに件数を記録する。
