# 0004: thinking量指標(H4)の差し替え

## Status
Accepted

## Context
spec.md 5章のH4は「thinkingブロックのcontentを自前トークン化して合計する(output_tokensがthinkingを除外するための代替計測)」と定義している。

実データを複数プロジェクト・複数ファイルにわたって横断確認したところ、`thinking`ブロックの`thinking`テキストフィールドは**大半のケースで空文字列**だった。実体は同じブロックの`signature`フィールド(検証用の暗号署名、base64エンコード)にのみ存在し、平文の思考内容はJSONLに記録されていない。8個のプロジェクトファイルを横断確認した限り、非空のサンプルは数件のみで、多くのファイルでは0件だった。

これは軽微な曖昧点ではなく、**指標そのものが実データ上ほぼ常にゼロを返す**という致命的な設計上の欠陥である。空文字をトークン化しても常に0になるだけで、H4は「thinkingが少ないから0」なのか「thinkingは発生しているが記録されていないから0」なのかを区別できない。

## Decision
`thinking_tokens_est`という単一指標を廃止し、以下3つの指標に分割して置き換える。
- `thinking_block_count`: セッション内でthinkingブロックが出現した回数(内容が空でもカウントする)。thinkingが働いたターンの頻度を示す構造シグナル。
- `thinking_signature_bytes_est`: 各thinkingブロックの`signature`(base64文字列)の長さの合計。トークン数への比例保証はない粗い代理指標であり、絶対量ではなくセッション間の相対比較にのみ使う旨を出力・ドキュメント双方に明記する。
- `thinking_text_tokens_est`: 旧指標をリネームして残す。非空のthinkingテキストが存在する場合のみそのトークン化値を合計する。ほとんどのセッションで0になることを見越した上で、「非計測」ではなく「実測ゼロ」であることを区別可能にするために残す。

9章「既知の限界」に以下を追記する: 「thinkingブロックの平文テキストはAPI設計上ほぼ常に空(署名のみ保持)であり、H4の正確なトークン量は原理的に取得不能。本ツールはthinking出現頻度とsignatureバイト長という間接プロキシのみを提供する。」

## Consequences
- 7.3の定性サマリーテンプレ(H4該当文)は「thinking量」ではなく「thinking発生頻度」「signatureサイズの相対順位」を根拠にする文言に変更する。
- `thinking_signature_bytes_est`は正確なトークン量ではないため、この値だけを根拠に「thinkingが多い/少ない」と断定する文言は narrative.py で避け、必ず「参考値」であることを明示する。
- 将来Anthropic API側でthinkingの平文が取得可能になった場合、この指標は再度単一の`thinking_tokens_est`に戻せる可能性がある。その際は新しいADRを作成し本ADRをSupersededとする。
