import shutil
from datetime import datetime, timezone
from pathlib import Path

from cc_profiler2.config import RunConfigV2
from cc_profiler2.pipeline import run

FIXTURES_V2 = Path(__file__).parent / "fixtures_v2"

_EXPECTED_FILES = [
    "sessions.csv",
    "repeated_commands.csv",
    "subagents.csv",
    "redundant_reads.csv",
    "errors.csv",
    "cross_summary.csv",
    "trends.csv",
    "coverage.csv",
    "concentration.csv",
    "rate_timeline.csv",
    "time_clusters.csv",
    "drift_log.csv",
    "findings.md",
    "schema.json",
    "run_meta.json",
]


def test_pipeline_runs_end_to_end_and_produces_all_outputs(tmp_path):
    projects_root = tmp_path / "projects"
    project_dir = projects_root / "testproject"
    project_dir.mkdir(parents=True)
    shutil.copy(FIXTURES_V2 / "redundant_read.jsonl", project_dir / "sess-redundant.jsonl")
    shutil.copy(FIXTURES_V2 / "error_retry.jsonl", project_dir / "sess-error.jsonl")

    out_dir = tmp_path / "out"
    config = RunConfigV2(
        days=30,
        out_dir=out_dir,
        projects_root=projects_root,
        include_subagents=True,
    )

    run_meta = run(config, now=datetime(2026, 7, 2, tzinfo=timezone.utc))

    assert run_meta.sessions_emitted == 2
    for filename in _EXPECTED_FILES:
        assert (out_dir / filename).exists(), f"{filename} が生成されていない"

    findings_text = (out_dir / "findings.md").read_text(encoding="utf-8")
    assert "session sess-redundant" in findings_text or "session sess-error" in findings_text
    for forbidden in ["原因は", "犯人は", "主犯は"]:
        assert forbidden not in findings_text

    schema_text = (out_dir / "schema.json").read_text(encoding="utf-8")
    assert '"reliability_legend"' in schema_text
