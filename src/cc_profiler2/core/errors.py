"""fail-soft方針(design.md 3.7)のための障害収集。個別行/ファイルの異常で
全体を止めず、run_meta.jsonに残すためのIssueを溜め込む。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Issue:
    file: str
    kind: str
    line: int | None = None
    detail: str = ""


@dataclass
class IssueCollector:
    """内容(生データ)は残さず、ファイル名・行番号・種別のみ記録する。"""

    issues: list[Issue] = field(default_factory=list)

    def record(self, file: str, kind: str, line: int | None = None, detail: str = "") -> None:
        self.issues.append(Issue(file=file, kind=kind, line=line, detail=detail))

    def count(self, kind: str) -> int:
        return sum(1 for i in self.issues if i.kind == kind)

    def as_dicts(self) -> list[dict]:
        return [
            {"file": i.file, "line": i.line, "kind": i.kind, "detail": i.detail}
            for i in self.issues
        ]
