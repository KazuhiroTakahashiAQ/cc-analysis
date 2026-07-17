from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.tokenizer import Tokenizer
from cc_profiler2.core.jsonl_reader import read_jsonl_records

from cc_profiler2.enrich import enrich_turns
from cc_profiler2.metrics.cache_churn import analyze_cache_churn

FIXTURES = Path(__file__).parent / "fixtures_v2"


def test_cache_churn_detects_gap_spike_and_churn_turn():
    issues = IssueCollector()
    tokenizer = Tokenizer()
    records = list(read_jsonl_records(FIXTURES / "churn_gap.jsonl", issues))
    turns = enrich_turns(records, tokenizer)

    stats = analyze_cache_churn(turns, gap_minutes=5.0, spike_ratio=0.5)

    assert stats.cc_churn_turns == 1  # 3ターン目のみ初回以降でCC>0
    assert stats.cc_gap_spike_count == 1  # 6.5分ギャップ直後にCCスパイク
    assert stats.cc_decay_ratio is not None
