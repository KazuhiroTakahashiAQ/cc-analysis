from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.jsonl_reader import read_jsonl_records
from cc_profiler2.core.merge import fold_into_logical_turns
from cc_profiler2.core.tokenizer import Tokenizer

FIXTURES = Path(__file__).parent / "fixtures"


def test_duplicate_request_id_folds_into_single_logical_turn():
    issues = IssueCollector()
    tokenizer = Tokenizer()
    records = list(read_jsonl_records(FIXTURES / "duplicate_request_group.jsonl", issues))

    turns = fold_into_logical_turns(records, tokenizer)

    assistant_turns = [t for t in turns if t.role == "assistant"]
    assert len(assistant_turns) == 1

    turn = assistant_turns[0]
    assert turn.raw_line_count == 3
    # usageは複製されている値がそのまま代表1行から採用される
    assert turn.usage.cache_read_input_tokens == 200
    assert turn.usage.cache_creation_input_tokens == 100
    # contentは3行分(thinking + tool_use x2)が連結される
    assert turn.token_breakdown.thinking_block_count == 1
    assert len(turn.tool_use_calls) == 2
    assert {c.tool_name for c in turn.tool_use_calls} == {"Bash", "Read"}

    user_turns = [t for t in turns if t.role == "user"]
    assert len(user_turns) == 1
    assert user_turns[0].tool_results[0].tokens > 0
