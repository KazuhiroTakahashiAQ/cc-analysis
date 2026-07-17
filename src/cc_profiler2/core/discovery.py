"""`~/.claude/projects/**/*.jsonl` の列挙。design.md 3.2/3.4:
`--project` 未指定時は全プロジェクト横断がデフォルト。指定時のみ
ディレクトリ名への部分一致でフィルタする。mtimeでは絞らない
(時間窓フィルタはLogicalTurnのtimestampで行う、pipeline.py側の責務)。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class DiscoveredSession:
    project: str
    session_file: Path


def discover_session_files(
    projects_root: Path, project_filters: list[str] | None = None
) -> list[DiscoveredSession]:
    if not projects_root.exists():
        return []

    discovered: list[DiscoveredSession] = []
    for project_dir in sorted(projects_root.iterdir()):
        if not project_dir.is_dir():
            continue
        if project_filters and not any(pf in project_dir.name for pf in project_filters):
            continue
        for session_file in sorted(project_dir.glob("*.jsonl")):
            discovered.append(DiscoveredSession(project=project_dir.name, session_file=session_file))
    return discovered
