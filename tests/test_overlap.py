from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.tokenizer import Tokenizer
from cc_profiler2.core.jsonl_reader import read_jsonl_records

from cc_profiler2.enrich import enrich_turns
from cc_profiler2.metrics.overlap import analyze_subagent_overlap
from cc_profiler2.subagent_loader import load_subagents_v2

FIXTURES = Path(__file__).parent / "fixtures_v2"


def test_subagent_overlap_detects_shared_and_exclusive_files():
    session_file = FIXTURES / "overlap_session" / "session-with-overlap.jsonl"
    issues = IssueCollector()
    tokenizer = Tokenizer()
    raw_records = list(read_jsonl_records(session_file, issues))
    parent_turns = enrich_turns(raw_records, tokenizer)

    subagents, unresolved = load_subagents_v2(session_file, raw_records, tokenizer, issues)
    assert unresolved == []
    assert len(subagents) == 1

    rows, session_rate = analyze_subagent_overlap("sess1", parent_turns, subagents)

    assert len(rows) == 1
    row = rows[0]
    assert row.read_count == 2  # fileA, fileB
    assert row.parent_ctx_overlap_rate == 0.5  # fileAのみ起動前に親が読んでいた
    assert row.exclusive_files == 1  # fileBは親にも他エージェントにも無い
    assert row.overlap_basis == "spawn_ts"
    assert session_rate == 0.5
