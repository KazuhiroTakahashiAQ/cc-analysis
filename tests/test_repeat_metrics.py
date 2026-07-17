from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.tokenizer import Tokenizer
from cc_profiler2.core.jsonl_reader import read_jsonl_records

from cc_profiler2.enrich import enrich_turns
from cc_profiler2.metrics.repeat_metrics import repeated_commands_v2

FIXTURES = Path(__file__).parent / "fixtures_v2"


def test_output_diff_score_is_low_for_mostly_identical_output():
    issues = IssueCollector()
    tokenizer = Tokenizer()
    records = list(read_jsonl_records(FIXTURES / "repeated_similar_output.jsonl", issues))
    turns = enrich_turns(records, tokenizer)

    rows = repeated_commands_v2("sess1", turns, top_n=20, min_repeat=3)

    assert len(rows) == 1
    row = rows[0]
    assert row.exec_count == 3
    assert row.output_diff_score is not None
    assert row.output_diff_score < 0.3  # 2/3回はほぼ同一出力
