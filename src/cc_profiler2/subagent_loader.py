"""サブエージェント読込のv2版。紐付け方式はv1と同じ
(toolUseResult.agentId → <session-dir>/subagents/agent-<id>.jsonl、ADR-0008/0009)。

v1との差分:
- 子ターンもTurnV2化(C5のRead file_path重複率計算に本文レベルの素データが必要)
- meta.jsonをagentTypeだけでなく全フィールド(description/toolUseId/spawnDepth)読む
- 親側toolUseResult行のtimestampをspawn_tsとして保持(overlap計算の基準時刻)
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.jsonl_reader import read_jsonl_records
from cc_profiler2.core.subagent_linker import find_agent_ids
from cc_profiler2.core.tokenizer import Tokenizer

from cc_profiler2.enrich import enrich_turns
from cc_profiler2.models import SubagentRecordV2


def _parse_ts(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _spawn_timestamps(raw_records: list[dict]) -> dict[str, datetime]:
    """agentId -> 親側でそのagentIdを返したtoolUseResult行のtimestamp。"""
    spawn: dict[str, datetime] = {}
    for record in raw_records:
        tur = record.get("toolUseResult")
        if not isinstance(tur, dict):
            continue
        agent_id = tur.get("agentId")
        if not agent_id or agent_id in spawn:
            continue
        ts = _parse_ts(record.get("timestamp"))
        if ts is not None:
            spawn[agent_id] = ts
    return spawn


def _read_meta(subagents_dir: Path, agent_id: str, issues: IssueCollector) -> dict:
    meta_path = subagents_dir / f"agent-{agent_id}.meta.json"
    if not meta_path.exists():
        issues.record(file=str(meta_path), kind="subagent_meta_missing")
        return {}
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        issues.record(file=str(meta_path), kind="subagent_meta_read_error")
        return {}
    return meta if isinstance(meta, dict) else {}


def load_subagents_v2(
    session_file: Path,
    raw_records: list[dict],
    tokenizer: Tokenizer,
    issues: IssueCollector,
) -> tuple[list[SubagentRecordV2], list[str]]:
    """戻り値: (SubagentRecordV2リスト, ファイル未発見agentIdリスト)。"""
    subagents_dir = session_file.parent / session_file.stem / "subagents"
    agent_ids = find_agent_ids(raw_records)
    spawn_ts_by_id = _spawn_timestamps(raw_records)

    records_out: list[SubagentRecordV2] = []
    unresolved: list[str] = []

    for agent_id in sorted(agent_ids):
        agent_file = subagents_dir / f"agent-{agent_id}.jsonl"
        if not agent_file.exists():
            unresolved.append(agent_id)
            continue
        agent_records = list(read_jsonl_records(agent_file, issues))
        turns = enrich_turns(agent_records, tokenizer)
        meta = _read_meta(subagents_dir, agent_id, issues)
        records_out.append(
            SubagentRecordV2(
                agent_id=agent_id,
                agent_type=meta.get("agentType"),
                description=meta.get("description"),
                tool_use_id=meta.get("toolUseId"),
                spawn_depth=meta.get("spawnDepth"),
                turns=turns,
                spawn_ts=spawn_ts_by_id.get(agent_id),
            )
        )

    return records_out, unresolved
