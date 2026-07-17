from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.jsonl_reader import read_jsonl_records
from cc_profiler2.core.subagent_linker import load_subagents
from cc_profiler2.core.tokenizer import Tokenizer

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_subagents_resolves_agent_type_from_meta_json():
    session_file = FIXTURES / "subagent_session" / "session-with-subagent.jsonl"
    issues = IssueCollector()
    tokenizer = Tokenizer()
    raw_records = list(read_jsonl_records(session_file, issues))

    subagents, unresolved = load_subagents(session_file, raw_records, tokenizer, issues)

    assert unresolved == []
    assert len(subagents) == 1
    subagent = subagents[0]
    assert subagent.agent_id == "agentabc123"
    assert subagent.agent_type == "statusline-setup"
    assert len(subagent.turns) == 2


def test_load_subagents_reports_unresolved_agent_id(tmp_path):
    session_file = tmp_path / "orphan.jsonl"
    session_file.write_text(
        '{"type": "user", "message": {"role": "user", "content": []}, "uuid": "u1", '
        '"timestamp": "2026-07-03T05:10:46.000Z", "toolUseResult": {"agentId": "missing123"}}\n'
    )
    issues = IssueCollector()
    tokenizer = Tokenizer()
    raw_records = list(read_jsonl_records(session_file, issues))

    subagents, unresolved = load_subagents(session_file, raw_records, tokenizer, issues)

    assert subagents == []
    assert unresolved == ["missing123"]
