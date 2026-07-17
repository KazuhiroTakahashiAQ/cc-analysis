from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.tokenizer import Tokenizer
from cc_profiler2.core.jsonl_reader import read_jsonl_records

from cc_profiler2.enrich import enrich_turns
from cc_profiler2.metrics.error_metrics import analyze_errors

FIXTURES = Path(__file__).parent / "fixtures_v2"


def test_error_metrics_detects_retry_chain_and_ignores_dissimilar_followup():
    issues = IssueCollector()
    tokenizer = Tokenizer()
    records = list(read_jsonl_records(FIXTURES / "error_retry.jsonl", issues))
    turns = enrich_turns(records, tokenizer)

    rows, error_rate, missing = analyze_errors(
        "sess1", turns, retry_window=3, similarity_threshold=0.8
    )

    assert missing == 0
    assert error_rate == 2 / 3  # 3 tool_result中2件がis_error
    bash_row = next(r for r in rows if r.tool == "Bash")
    assert bash_row.error_count == 2
    assert bash_row.retry_loop_len == 1  # e1→e2の類似リトライ1連鎖、e3は非類似で連鎖外
