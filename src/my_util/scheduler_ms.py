# scheduler_ms.py
import time
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Iterable

try:
    from zoneinfo import ZoneInfo  # py>=3.9
except Exception:
    ZoneInfo = None


@dataclass(frozen=True)
class TimeSpec:
    s: str
    idx: int


def _parse_dt_ms(time_str: str) -> datetime:
    if "." in time_str:
        dt_part, ms_part = time_str.rsplit(".", 1)
        dt = datetime.strptime(dt_part, "%Y-%m-%d %H:%M:%S")
        micro = int(ms_part[:3].ljust(3, "0")) * 1000
        return dt.replace(microsecond=micro)
    return datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")


def _fmt_remain(seconds: float) -> str:
    if seconds < 0:
        return "已过期"
    s = int(seconds)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h}小时{m}分钟{s}秒"


def _get_local_offset_hours() -> int:
    now = datetime.now().astimezone()
    off = now.utcoffset() or timedelta(0)
    return int(off.total_seconds() // 3600)


def convert_utc8_str_to_local_dt(time_str_utc8: str) -> datetime:
    dt = _parse_dt_ms(time_str_utc8)
    local_offset = _get_local_offset_hours()
    return dt - timedelta(hours=(8 - local_offset))


def convert_str_tz_to_local_dt(time_str: str, input_tz: str) -> datetime:
    if ZoneInfo is None:
        raise RuntimeError("zoneinfo not available (requires Python 3.9+)")
    dt_naive = _parse_dt_ms(time_str)
    dt_input = dt_naive.replace(tzinfo=ZoneInfo(input_tz))
    dt_local = dt_input.astimezone().replace(tzinfo=None)
    return dt_local


def run_at(
    dt_local: datetime,
    fn: Callable[[int], None],
    idx: int,
    logger=None,
    coarse_guard: float = 0.2,
    fine_sleep: float = 0.001,
    overdue_run_immediately: bool = True,
):
    while True:
        remain = (dt_local - datetime.now()).total_seconds()

        if remain <= 0:
            if remain < 0 and (logger is not None):
                logger.warning(
                    f"[{idx}] 时间已过: {dt_local.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}，"
                    f"{'立即执行' if overdue_run_immediately else '跳过'}"
                )
            if overdue_run_immediately:
                fn(idx)
            return

        if remain > coarse_guard:
            time.sleep(min(remain - coarse_guard, 1.0))
        else:
            time.sleep(fine_sleep)


def schedule_times_utc8(
    times_utc8: Iterable[str],
    fn: Callable[[int], None],
    logger=None,
    daemon: bool = True,
    print_remain: bool = True,
):
    local_offset = _get_local_offset_hours()
    if logger is not None:
        logger.info(f"本机UTC偏移: UTC{local_offset:+d}")
        logger.info(f"计划执行时间数组(UTC+8): {list(times_utc8)}")

    now = datetime.now()
    threads = []

    for idx, t in enumerate(times_utc8):
        dt_local = convert_utc8_str_to_local_dt(t)
        remain = (dt_local - now).total_seconds()

        if logger is not None and print_remain:
            logger.info(
                f"[{idx}] 注册任务(本机时间): "
                f"{dt_local.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]} | "
                f"距离执行还有 {_fmt_remain(remain)}"
            )

        th = threading.Thread(
            target=run_at,
            args=(dt_local, fn, idx, logger),
            kwargs={},
            daemon=daemon,
        )
        th.start()
        threads.append(th)

    return threads
