"""輕量排程器：讓 `patentsearch watch` 依設定定期執行檢索。

支援的 schedule.every 寫法：
    daily     每天（搭配 at: "HH:MM"）
    weekly    每週（搭配 weekday: mon..sun 與 at）
    hourly    每小時
    "30m" / "6h"  每 N 分鐘 / 每 N 小時

若偏好系統排程，也可以不用 watch，直接用 crontab 定期呼叫
`patentsearch run`（README 有範例）。
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta
from typing import Callable

_WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3,
             "fri": 4, "sat": 5, "sun": 6}


class ScheduleError(Exception):
    pass


def next_run_time(schedule_cfg: dict, now: datetime) -> datetime:
    """依設定計算下一次執行時間。"""
    every = str(schedule_cfg.get("every", "daily")).strip().lower()
    at = str(schedule_cfg.get("at", "07:30"))
    m = re.match(r"^(\d{1,2}):(\d{2})$", at.strip())
    if not m:
        raise ScheduleError(f"schedule.at 格式錯誤：{at!r}（應為 HH:MM）")
    hh, mm = int(m.group(1)), int(m.group(2))

    if every == "daily":
        candidate = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate

    if every == "weekly":
        wd = _WEEKDAYS.get(str(schedule_cfg.get("weekday", "mon")).lower())
        if wd is None:
            raise ScheduleError(
                f"schedule.weekday 應為 {'/'.join(_WEEKDAYS)}，"
                f"目前是 {schedule_cfg.get('weekday')!r}")
        candidate = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        days_ahead = (wd - candidate.weekday()) % 7
        candidate += timedelta(days=days_ahead)
        if candidate <= now:
            candidate += timedelta(days=7)
        return candidate

    if every == "hourly":
        return (now + timedelta(hours=1)).replace(second=0, microsecond=0)

    m = re.match(r"^(\d+)\s*([mh])$", every)
    if m:
        qty, unit = int(m.group(1)), m.group(2)
        delta = timedelta(minutes=qty) if unit == "m" else timedelta(hours=qty)
        if delta < timedelta(minutes=5):
            delta = timedelta(minutes=5)  # 保護外部 API，最短 5 分鐘
        return now + delta

    raise ScheduleError(
        f"無法解析 schedule.every：{every!r}"
        "（支援 daily / weekly / hourly / 30m / 6h）")


def run_forever(schedule_cfg: dict, job: Callable[[], None],
                log: Callable[[str], None] = print) -> None:
    """主迴圈：算出下一次執行時間 → 睡到該時刻 → 執行 → 重複。

    job 內的例外會被攔截記錄，不會讓 watch 整個掛掉。
    """
    log("排程器啟動（Ctrl+C 結束）。")
    while True:
        nxt = next_run_time(schedule_cfg, datetime.now())
        log(f"下一次檢索時間：{nxt:%Y-%m-%d %H:%M}")
        while True:
            remaining = (nxt - datetime.now()).total_seconds()
            if remaining <= 0:
                break
            time.sleep(min(remaining, 60))
        started = datetime.now()
        log(f"[{started:%Y-%m-%d %H:%M:%S}] 開始執行定期檢索…")
        try:
            job()
        except Exception as e:  # noqa: BLE001 —— 排程不可因單次失敗而中止
            log(f"本次執行失敗：{e}")
        log(f"執行完畢，用時 {(datetime.now() - started).seconds} 秒。")
