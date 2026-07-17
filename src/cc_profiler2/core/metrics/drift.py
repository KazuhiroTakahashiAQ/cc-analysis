"""environment_drift_log(決定6)。同一project内でセッションを時系列に並べ、
cc_version変化、model変化、structural_baselineの閾値超変化を検出する。
生値そのもの(model/structural_baseline/cc_version)は7.1(SessionProfile)に
そのまま列として残る。ここでは「変化点」のみを記録する。"""

from __future__ import annotations

from collections import defaultdict

from cc_profiler2.core.models import DriftEvent, SessionProfile


def detect_drift(
    profiles: list[SessionProfile], drift_threshold: float
) -> list[DriftEvent]:
    by_project: dict[str, list[SessionProfile]] = defaultdict(list)
    for profile in profiles:
        by_project[profile.project].append(profile)

    events: list[DriftEvent] = []
    for project, project_profiles in by_project.items():
        project_profiles.sort(key=lambda p: p.start_ts)
        prev: SessionProfile | None = None
        for profile in project_profiles:
            if prev is not None:
                events.extend(_compare(project, prev, profile, drift_threshold))
            prev = profile

    events.sort(key=lambda e: e.timestamp)
    return events


def _compare(
    project: str, prev: SessionProfile, current: SessionProfile, drift_threshold: float
) -> list[DriftEvent]:
    events: list[DriftEvent] = []

    if prev.cc_version and current.cc_version and prev.cc_version != current.cc_version:
        events.append(
            DriftEvent(
                project=project,
                session_id=current.session_id,
                timestamp=current.start_ts,
                field_name="cc_version",
                old_value=prev.cc_version,
                new_value=current.cc_version,
            )
        )

    if prev.models and current.models and prev.models != current.models:
        events.append(
            DriftEvent(
                project=project,
                session_id=current.session_id,
                timestamp=current.start_ts,
                field_name="model",
                old_value=prev.models,
                new_value=current.models,
            )
        )

    if prev.structural_baseline > 0:
        ratio = abs(current.structural_baseline - prev.structural_baseline) / prev.structural_baseline
        if ratio >= drift_threshold:
            events.append(
                DriftEvent(
                    project=project,
                    session_id=current.session_id,
                    timestamp=current.start_ts,
                    field_name="structural_baseline",
                    old_value=str(prev.structural_baseline),
                    new_value=str(current.structural_baseline),
                    ratio_change=ratio,
                )
            )

    return events
