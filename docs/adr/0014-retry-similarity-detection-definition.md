# 0014: 類似inputリトライ検出(C6)の類似度定義と誤検出リスク

## Status
Accepted

## Context
spec2 C6は「エラー後Nターン内の同一tool+類似input反復」を記述指標として要求するが、「類似」の定義・窓・閾値は仕様書に明記されていない。ツールごとにinputの構造が異なる(Bashは自由文字列のcommand、Read/Editはfile_path、その他は任意のJSON)ため、単一の類似度関数では意味のある判定ができない。

## Decision
`src/cc_profiler2/metrics/error_metrics.py`の`_similar`は、tool_nameで場合分けする。
- `Bash`: `input.command`同士を`difflib.SequenceMatcher(None, cmd_a, cmd_b).ratio()`(文字単位)で比較。
- `Read`/`Edit`/`Write`/`NotebookEdit`/`MultiEdit`: `input.file_path`の完全一致のみで判定(パスは自由記述でないため完全一致が最も誤検出が少ない)。
- その他のツール: `json.dumps(input, sort_keys=True)`同士のSequenceMatcher比較。

閾値は既定0.8(`--similarity-threshold`)、探索窓は既定3ターン(`--retry-window`)とし、共にCLI引数で調整可能にする。エラー起点から連鎖的に類似イベントを辿り、連鎖が別のエラーで継続する限り`retry_loop_len`を延長する。

この検出は信頼度タグ[F]とし、schema.json/findings.mdで「類似度閾値依存で誤検出しうる、単独で結論に使わない」ことを明記する(spec2 §9 C6の交絡欄の要求どおり)。

## Consequences
- Bash以外のツールでcommand相当の自由記述引数を持つもの(例: 将来追加されるカスタムMCPツール)は「その他」区分のJSON全体比較になり、無関係な引数(タイムスタンプ等)が混ざると類似度が下がり、実際にはリトライなのに未検出になりうる。
- 0.8という閾値は経験的な既定値であり、実データでの分布を見ての再調整が今後の課題(schema.jsonにも明記)。
