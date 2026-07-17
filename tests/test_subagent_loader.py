from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.jsonl_reader import read_jsonl_records
from cc_profiler2.core.tokenizer import Tokenizer

from cc_profiler2.subagent_loader import load_subagents_v2

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_subagents_v2_reads_full_meta_and_spawn_ts():
    session_file = FIXTURES / "subagent_session" / "session-with-subagent.jsonl"
    issues = IssueCollector()
    tokenizer = Tokenizer()
    raw_records = list(read_jsonl_records(session_file, issues))

    subagents, unresolved = load_subagents_v2(session_file, raw_records, tokenizer, issues)

    assert unresolved == []
    assert len(subagents) == 1
    sa = subagents[0]
    assert sa.agent_id == "agentabc123"
    assert sa.agent_type == "statusline-setup"
    assert sa.description == "test"
    assert sa.tool_use_id == "toolu_agent_1"
    assert sa.spawn_depth == 1
    assert len(sa.turns) == 2
    assert sa.spawn_ts is not None
