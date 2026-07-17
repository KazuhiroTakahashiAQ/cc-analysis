"""1セッション分のenrich済みターン+サブエージェントを組み立てる。"""

from __future__ import annotations

from pathlib import Path

from cc_profiler2.core.errors import IssueCollector
from cc_profiler2.core.tokenizer import Tokenizer

from cc_profiler2.config import RunConfigV2
from cc_profiler2.enrich import enrich_turns
from cc_profiler2.models import SessionDataV2
from cc_profiler2.subagent_loader import load_subagents_v2


def assemble_session(
    session_id: str,
    project: str,
    session_file: Path,
    raw_records: list[dict],
    tokenizer: Tokenizer,
    issues: IssueCollector,
    config: RunConfigV2,
) -> tuple[SessionDataV2, list[str]]:
    turns = enrich_turns(raw_records, tokenizer)

    subagents = []
    unresolved: list[str] = []
    if config.include_subagents:
        subagents, unresolved = load_subagents_v2(session_file, raw_records, tokenizer, issues)

    return (
        SessionDataV2(
            session_id=session_id,
            project=project,
            file_path=str(session_file),
            turns=turns,
            subagents=subagents,
        ),
        unresolved,
    )
