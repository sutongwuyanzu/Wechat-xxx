"""GroupBrief 的日期切片与确定性统计。"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from typing import Mapping, Sequence


SHANGHAI = timezone(timedelta(hours=8))
SYSTEM_MESSAGE = "系统消息"
STATS_VERSION = "daily-count-v2"


class DataValidationError(ValueError):
    """本地记录不足以生成可信排行榜。"""


def period_bounds(day: date) -> tuple[int, int]:
    start = datetime.combine(day, time.min, tzinfo=SHANGHAI)
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())


def build_stats(
    *,
    group_name: str,
    group_id: str,
    day: date,
    rows: Sequence[dict],
    member_names: Mapping[str, str],
) -> dict:
    start, end = period_bounds(day)
    seen: set[tuple[str, int]] = set()
    selected: list[dict] = []
    fingerprint_rows: list[tuple] = []

    for row in rows:
        shard = str(row.get("shard") or "")
        local_id = row.get("local_id")
        if not shard or local_id is None:
            raise DataValidationError("消息缺少分片或本地 ID，无法检查重复记录")
        key = (shard, int(local_id))
        if key in seen:
            raise DataValidationError("发现重复消息键，已停止生成，避免排行榜重复计数")
        seen.add(key)

        created = int(row["create_time"])
        if not start <= created < end:
            continue
        selected.append(row)
        fingerprint_rows.append(
            (
                shard,
                int(local_id),
                int(row["sort_seq"]),
                created,
                str(row.get("sender_username") or ""),
                str(row.get("type") or ""),
            )
        )

    counted = [row for row in selected if row.get("type") != SYSTEM_MESSAGE]
    unknown = sum(not row.get("sender_username") for row in counted)
    if unknown:
        raise DataValidationError(
            f"目标日期有 {unknown} 条非系统消息无法识别发送者，已停止生成排行榜"
        )

    counts = Counter(str(row["sender_username"]) for row in counted)
    raw_labels = {
        sender: str(member_names.get(sender) or "").strip()
        or f"成员 {hashlib.sha256(sender.encode()).hexdigest()[:6]}"
        for sender in counts
    }
    repeated_labels = Counter(raw_labels.values())
    ranking = []
    for sender, count in counts.items():
        label = raw_labels[sender]
        if repeated_labels[label] > 1:
            label = f"{label} · {hashlib.sha256(sender.encode()).hexdigest()[:4]}"
        ranking.append({"name": label, "count": count})
    ranking.sort(key=lambda item: (-item["count"], item["name"]))
    for position, item in enumerate(ranking, 1):
        item["rank"] = position

    hours = [0] * 24
    for row in counted:
        hour = datetime.fromtimestamp(int(row["create_time"]), SHANGHAI).hour
        hours[hour] += 1

    fingerprint_rows.sort()
    fingerprint_data = {
        "stats_version": STATS_VERSION,
        "group_id": group_id,
        "group_name": group_name,
        "day": day.isoformat(),
        "history_rows_scanned": len(rows),
        "rows": fingerprint_rows,
        "member_names": sorted(
            (sender, str(member_names.get(sender) or "").strip())
            for sender in counts
        ),
    }
    fingerprint = hashlib.sha256(
        json.dumps(fingerprint_data, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()

    return {
        "schema_version": 1,
        "stats_version": STATS_VERSION,
        "group_name": group_name,
        "date": day.isoformat(),
        "timezone": "Asia/Shanghai",
        "period_start": datetime.fromtimestamp(start, SHANGHAI).isoformat(),
        "period_end_exclusive": datetime.fromtimestamp(end, SHANGHAI).isoformat(),
        "history_rows_scanned": len(rows),
        "day_rows": len(selected),
        "system_messages_excluded": len(selected) - len(counted),
        "message_count": len(counted),
        "speaker_count": len(counts),
        "unknown_sender_count": 0,
        "ranking": ranking,
        "message_types": [
            {"type": kind, "count": count}
            for kind, count in Counter(str(row["type"]) for row in counted).most_common()
        ],
        "hourly_counts": hours,
        "fingerprint": fingerprint,
    }
