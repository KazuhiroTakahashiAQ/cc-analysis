"""レート制限の力学(spec2 §10): 消費プロキシのローリング和タイムラインと
時間帯/曜日クラスタ。

上限消化率(%)は非目標(APIヘッダ必須)のため、相対ピーク(期間内最大値比)のみ。
バケットは1時間、ローリング窓は既定5時間(rate limitの5時間窓に対応)。
時間帯/曜日はローカル時刻で集計する。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from cc_profiler2.models import RateTimelineRow, TimeClusterRow, TurnV2

_WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class ConsumptionEvents:
    """全セッション横断の(timestamp, throughput_delta, newgen_delta)イベント蓄積。"""

    def __init__(self) -> None:
        self.events: list[tuple[datetime, int, int]] = []

    def add_turns(self, turns: list[TurnV2]) -> None:
        for t in turns:
            if t.role == "assistant":
                cr = t.usage.cache_read_input_tokens
                cc = t.usage.cache_creation_input_tokens
                self.events.append((t.timestamp, cr + cc, cc))
            elif t.role == "user":
                newgen = t.base.token_breakdown.total  # uncached_est成分
                if newgen:
                    self.events.append((t.timestamp, 0, newgen))


def build_rate_timeline(
    events: ConsumptionEvents, rolling_hours: float
) -> list[RateTimelineRow]:
    if not events.events:
        return []
    evs = sorted(events.events, key=lambda e: e[0])

    def bucket_end(ts: datetime) -> datetime:
        return ts.astimezone(timezone.utc).replace(
            minute=0, second=0, microsecond=0
        ) + timedelta(hours=1)

    first_end = bucket_end(evs[0][0])
    last_end = bucket_end(evs[-1][0])

    window = timedelta(hours=rolling_hours)
    rows_raw: list[tuple[datetime, int, int]] = []
    left = 0
    idx = 0
    tp_sum = 0
    ng_sum = 0
    current = first_end
    while current <= last_end:
        while idx < len(evs) and evs[idx][0] <= current:
            tp_sum += evs[idx][1]
            ng_sum += evs[idx][2]
            idx += 1
        while left < idx and evs[left][0] <= current - window:
            tp_sum -= evs[left][1]
            ng_sum -= evs[left][2]
            left += 1
        rows_raw.append((current, tp_sum, ng_sum))
        current += timedelta(hours=1)

    tp_max = max((r[1] for r in rows_raw), default=0)
    ng_max = max((r[2] for r in rows_raw), default=0)
    return [
        RateTimelineRow(
            bucket_ts=ts.isoformat(),
            throughput_rolling=tp,
            newgen_rolling=ng,
            throughput_peak_ratio=(tp / tp_max) if tp_max else 0.0,
            newgen_peak_ratio=(ng / ng_max) if ng_max else 0.0,
        )
        for ts, tp, ng in rows_raw
    ]


def build_time_clusters(events: ConsumptionEvents) -> list[TimeClusterRow]:
    by_hour: dict[str, list[int]] = {}
    by_weekday: dict[str, list[int]] = {}

    for ts, tp, ng in events.events:
        local = ts.astimezone()  # ローカル時刻(spec2 §10の時間帯/曜日クラスタ)
        hour_key = f"{local.hour:02d}"
        weekday_key = _WEEKDAYS[local.weekday()]
        for store, key in ((by_hour, hour_key), (by_weekday, weekday_key)):
            acc = store.setdefault(key, [0, 0, 0])
            acc[0] += tp
            acc[1] += ng
            acc[2] += 1

    rows: list[TimeClusterRow] = []
    for key in sorted(by_hour):
        tp, ng, count = by_hour[key]
        rows.append(
            TimeClusterRow(
                cluster_type="hour_of_day",
                key=key,
                throughput_tokens=tp,
                newgen_tokens=ng,
                turn_count=count,
            )
        )
    for key in _WEEKDAYS:
        if key not in by_weekday:
            continue
        tp, ng, count = by_weekday[key]
        rows.append(
            TimeClusterRow(
                cluster_type="weekday",
                key=key,
                throughput_tokens=tp,
                newgen_tokens=ng,
                turn_count=count,
            )
        )
    return rows
