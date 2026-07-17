"""サブエージェント紐付け(ADR-0003/0008/0009)。系統2(別ファイル)のみサポート。
親の tool_result が持つ toolUseResult.agentId を鍵に
<session-dir>/subagents/agent-<agentId>.jsonl を読み、agent-<agentId>.meta.json
から agentType を取得する。"""

from __future__ import annotations

import json
from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.jsonl_reader import read_jsonl_records
from cc_profiler2.core.merge import fold_into_logical_turns
from cc_profiler2.core.models import SubagentRecord
from cc_profiler2.core.tokenizer import Tokenizer


def find_agent_ids(raw_records: list[dict]) -> set[str]:
    """親セッションの生レコード群からtoolUseResult.agentIdを収集する。"""
    agent_ids: set[str] = set()
    for record in raw_records:
        tool_use_result = record.get("toolUseResult")
        if isinstance(tool_use_result, dict) and tool_use_result.get("agentId"):
            agent_ids.add(tool_use_result["agentId"])
    return agent_ids


def _read_agent_type(subagents_dir: Path, agent_id: str, issues: IssueCollector) -> str | None:
    meta_path = subagents_dir / f"agent-{agent_id}.meta.json"
    if not meta_path.exists():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        issues.record(file=str(meta_path), kind="subagent_meta_read_error")
        return None
    return meta.get("agentType")


def load_subagents(
    session_file: Path,
    raw_records: list[dict],
    tokenizer: Tokenizer,
    issues: IssueCollector,
) -> tuple[list[SubagentRecord], list[str]]:
    """1セッションに紐づくサブエージェントを読み込む。
    戻り値: (SubagentRecordのリスト, ファイルが見つからなかったagentIdのリスト)。
    """
    subagents_dir = session_file.parent / session_file.stem / "subagents"
    agent_ids = find_agent_ids(raw_records)

    records_out: list[SubagentRecord] = []
    unresolved: list[str] = []

    for agent_id in sorted(agent_ids):
        agent_file = subagents_dir / f"agent-{agent_id}.jsonl"
        if not agent_file.exists():
            unresolved.append(agent_id)
            continue
        agent_records = list(read_jsonl_records(agent_file, issues))
        turns = fold_into_logical_turns(agent_records, tokenizer)
        agent_type = _read_agent_type(subagents_dir, agent_id, issues)
        records_out.append(
            SubagentRecord(agent_id=agent_id, agent_type=agent_type, turns=turns)
        )

    return records_out, unresolved
