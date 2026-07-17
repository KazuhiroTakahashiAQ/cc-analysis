from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.tokenizer import Tokenizer
from cc_profiler2.core.jsonl_reader import read_jsonl_records

from cc_profiler2.enrich import enrich_turns
from cc_profiler2.metrics.redundant_read import analyze_redundant_reads

FIXTURES = Path(__file__).parent / "fixtures_v2"


def test_redundant_read_detects_same_hash_reload_and_justified_reread():
    issues = IssueCollector()
    tokenizer = Tokenizer()
    records = list(read_jsonl_records(FIXTURES / "redundant_read.jsonl", issues))
    turns = enrich_turns(records, tokenizer)

    rows, total = analyze_redundant_reads("sess1", turns)

    assert len(rows) == 1
    row = rows[0]
    assert row.file_path == "/tmp/a.py"
    assert row.read_count == 3
    assert row.redundant_count == 1  # 2回目の同一内容Read
    assert row.justified_count == 1  # Edit後の3回目Read(内容変化)
    assert row.reloaded_tokens > 0
    assert total == row.reloaded_tokens
