from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.jsonl_reader import read_jsonl_records
from cc_profiler2.core.tokenizer import Tokenizer

from cc_profiler2.enrich import enrich_turns

FIXTURES = Path(__file__).parent / "fixtures"


def test_enrich_folds_duplicate_request_and_keeps_tool_result_detail():
    issues = IssueCollector()
    tokenizer = Tokenizer()
    records = list(read_jsonl_records(FIXTURES / "duplicate_request_group.jsonl", issues))

    turns = enrich_turns(records, tokenizer)

    assistant_turns = [t for t in turns if t.role == "assistant"]
    assert len(assistant_turns) == 1
    assert assistant_turns[0].base.raw_line_count == 3

    user_turns = [t for t in turns if t.role == "user"]
    assert len(user_turns) == 1
    details = user_turns[0].tool_result_details
    assert len(details) == 1
    assert details[0].is_error is False
    assert details[0].is_error_field_present is True
    assert details[0].content_text == "1 passed"
    assert details[0].tool_name == "Bash"
    assert len(details[0].content_hash) == 64
