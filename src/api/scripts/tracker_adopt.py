"""限价单成交后快速补建主账户追踪器（调度器每 60 秒执行）。

主账户只在 15 分钟巡检时为交易所新持仓建档；限价单成交后到下一次巡检之间，
子账户跟单会因“主账户仓位缺少追踪器”跳过。本脚本复用主账户建档逻辑，
把成交→建档窗口从最长约 15 分钟缩短到约 1 分钟；手动仓位（无本地开仓意图）不建档。
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from astra_backend.file_locks import NonBlockingFileLock
from astra_backend.time_utils import BJ_TZ
import scripts.ai_factor_trader as aft
from scripts.trader.tracker_adopt import adopt_filled_limit_trackers

ADOPT_LOCK_FILE = os.path.join(aft.DATA_DIR, ".tracker_adopt.lock")


def _usdt_available() -> float:
    try:
        rows = aft.okx_rest.balances()
    except Exception:
        return 0.0
    if not isinstance(rows, list) or not rows:
        return 0.0
    for detail in rows[0].get("details") or []:
        if str(detail.get("ccy") or "").upper() == "USDT":
            try:
                return float(detail.get("availBal") or 0.0)
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def _append_main_log(timestamp_full: str, message: str) -> None:
    try:
        with open(aft.LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(f"[{timestamp_full}] {message}\n")
    except OSError:
        pass


def main() -> int:
    os.makedirs(aft.DATA_DIR, exist_ok=True)
    probe = NonBlockingFileLock(aft.TRADER_LOCK_FILE, mode=0o644)
    if not probe.try_acquire():
        print("[快速建档] 主巡检正在运行，本轮跳过")
        return 0
    probe.release()
    adopt_lock = NonBlockingFileLock(ADOPT_LOCK_FILE, mode=0o644)
    if not adopt_lock.try_acquire():
        print("[快速建档] 上一轮快速建档尚未结束，本轮跳过")
        return 0
    try:
        trackers = aft.load_trackers()
        if isinstance(trackers, aft.UnreadableTrackers):
            print("[快速建档] 持仓追踪文件不可读，拒绝覆盖")
            return 1
        aft.freeze_okx_environment()
        try:
            ok, positions, err = aft.query_positions()
            if not ok:
                print(f"[快速建档] 持仓查询失败: {err}")
                return 1
            try:
                intents = aft.load_open_intents()
            except aft.OpenIntentsUnreadable as exc:
                print(f"[快速建档] 开仓意图不可读: {exc}")
                return 1
            timestamp_full = datetime.now(BJ_TZ).strftime("%Y-%m-%d %H:%M:%S")
            executed_actions: list[str] = []
            adopted = adopt_filled_limit_trackers(
                positions=positions,
                trackers=trackers,
                intents=intents,
                target_instruments=aft.TARGET_INSTRUMENTS,
                usdt_available=_usdt_available(),
                timestamp_full=timestamp_full,
                executed_actions=executed_actions,
                fetch_single_instrument_data=aft.fetch_single_instrument_data,
                manage_position_tp_and_trailing=aft.manage_position_tp_and_trailing,
                intent_ttl_ms=aft.OPEN_INTENT_TTL_MS,
            )
        finally:
            aft.unfreeze_okx_environment()
        if adopted:
            aft.save_trackers(trackers)
            message = f"[快速建档] 限价单成交补建追踪器: {', '.join(adopted)}"
            _append_main_log(timestamp_full, message)
            print(message)
        if executed_actions:
            print("[快速建档] " + " | ".join(executed_actions))
        return 0
    finally:
        adopt_lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
