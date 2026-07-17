"""JSONLファイルを1行ずつ読み込み、壊れた行はスキップしてIssueCollectorに記録する。
生のdictを返すのみで、論理レコードへの畳み込みはmerge.pyの責務。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

from cc_profiler2.core.errors import IssueCollector


def _normalize_content(record: dict) -> None:
    """message.contentが単純文字列の場合、contentブロック配列に正規化する
    (design.md 3.7)。"""
    message = record.get("message")
    if not isinstance(message, dict):
        return
    content = message.get("content")
    if isinstance(content, str):
        message["content"] = [{"type": "text", "text": content}]


def read_jsonl_records(path: Path, issues: IssueCollector) -> Iterator[dict]:
    """1ファイルを走査し、正常にパースできたレコードを順に返す。"""
    try:
        fh = path.open("r", encoding="utf-8")
    except OSError as e:
        issues.record(file=str(path), kind="file_open_error", detail=type(e).__name__)
        return

    with fh:
        for lineno, raw_line in enumerate(fh, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                issues.record(file=str(path), kind="json_decode_error", line=lineno)
                continue
            if not isinstance(record, dict):
                issues.record(file=str(path), kind="non_object_record", line=lineno)
                continue
            _normalize_content(record)
            yield record
