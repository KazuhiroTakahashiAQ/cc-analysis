"""トークン化の唯一の窓口。ADR-0006: tiktoken単一依存、既定o200k_base、
ロード失敗時は簡易カウンタにフォールバックする。"""

from __future__ import annotations

# 日本語混在テキストでの経験的な補正係数(空白区切り単語数 × 係数)。
# tiktoken自体が近似値である以上、フォールバックはさらに粗い近似で構わない。
FALLBACK_TOKENS_PER_WORD = 1.3


class Tokenizer:
    def __init__(self, encoding_name: str = "o200k_base") -> None:
        self.encoding_name = encoding_name
        self.fallback_used = False
        self._enc = None
        try:
            import tiktoken

            self._enc = tiktoken.get_encoding(encoding_name)
        except Exception:
            self.fallback_used = True

    def count(self, text: str | None) -> int:
        if not text:
            return 0
        if self._enc is not None:
            return len(self._enc.encode(text, disallowed_special=()))
        return self._fallback_count(text)

    @staticmethod
    def _fallback_count(text: str) -> int:
        word_count = len(text.split())
        return int(word_count * FALLBACK_TOKENS_PER_WORD)
