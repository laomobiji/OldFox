"""限价单成交后快速补建主账户持仓追踪器。

主账户每 15 分钟巡检才会为交易所新持仓建档；限价单成交到下一次巡检建档之间，
子账户跟单会因“主账户仓位缺少追踪器”跳过。本模块只处理同时满足以下条件的持仓：

- 主账户交易所有真实持仓，且 ``position_trackers.json`` 里没有对应键；
- ``open_order_intents.json`` 里有同标的、同方向、未过期的本地开仓意图；
- 标的在当前交易池内，且因子抓取成功（``market_data_valid``）。

命中后复用主账户 ``manage_position_tp_and_trailing`` 的首轮建档分支补写追踪器。
手动仓位（无本地开仓意图）不补建，保持“不纳入系统管理、子账户不跟”的既有行为。
"""
from __future__ import annotations

import time
from typing import Any, Callable, Iterable, Mapping, Sequence


def position_side(row: Mapping[str, Any]) -> str:
    """解析持仓方向：优先 posSide/side，缺失时按 pos 正负判断。"""
    raw = str(row.get("posSide") or row.get("side") or "").strip().lower()
    if raw in ("long", "short"):
        return raw
    try:
        return "long" if float(row.get("pos") or 0) >= 0 else "short"
    except (TypeError, ValueError):
        return "long"


def _intent_side_matches(intent: Mapping[str, Any], pos_side: str) -> bool:
    raw = str(intent.get("side") or "").strip().lower()
    if raw in ("long", "short"):
        return raw == pos_side
    if raw == "buy":
        return pos_side == "long"
    if raw == "sell":
        return pos_side == "short"
    return False


def has_matching_open_intent(
    intents: Iterable[Mapping[str, Any]],
    *,
    inst_id: str,
    pos_side: str,
    now_ms: int,
    ttl_ms: int,
) -> bool:
    """是否存在同标的、同方向且未过期的本地开仓意图。"""
    for intent in intents or ():
        if not isinstance(intent, Mapping):
            continue
        if str(intent.get("instId") or "") != inst_id:
            continue
        try:
            ts = int(intent.get("ts") or 0)
        except (TypeError, ValueError):
            continue
        if ts <= 0 or now_ms - ts > ttl_ms:
            continue
        if _intent_side_matches(intent, pos_side):
            return True
    return False


def adopt_filled_limit_trackers(
    *,
    positions: Sequence[Mapping[str, Any]],
    trackers: dict[str, Any],
    intents: Iterable[Mapping[str, Any]],
    target_instruments: Iterable[Mapping[str, Any]],
    usdt_available: float,
    timestamp_full: str,
    executed_actions: list[str],
    fetch_single_instrument_data: Callable[..., dict[str, Any]],
    manage_position_tp_and_trailing: Callable[..., Any],
    now_ms: int | None = None,
    intent_ttl_ms: int = 6 * 3600 * 1000,
) -> list[str]:
    """为“有开仓意图 + 交易所有持仓 + 尚无追踪器”的标的补建追踪器，返回补建成功的键。"""
    now = int(now_ms if now_ms is not None else time.time() * 1000)
    instruments = {
        str(item.get("instId") or ""): item
        for item in (target_instruments or ())
        if isinstance(item, Mapping) and item.get("instId")
    }
    adopted: list[str] = []
    for pos in positions or ():
        if not isinstance(pos, Mapping):
            continue
        try:
            if abs(float(pos.get("pos") or 0)) <= 1e-12:
                continue
        except (TypeError, ValueError):
            continue
        inst_id = str(pos.get("instId") or "")
        item = instruments.get(inst_id)
        if not item:
            continue
        side = position_side(pos)
        pos_key = f"{inst_id}_{side}"
        if pos_key in trackers:
            continue
        if not has_matching_open_intent(
            intents, inst_id=inst_id, pos_side=side, now_ms=now, ttl_ms=intent_ttl_ms
        ):
            continue
        try:
            f = fetch_single_instrument_data(item, list(positions), usdt_available)
        except Exception as exc:
            executed_actions.append(f"[快速建档] {inst_id} 因子抓取失败，跳过: {exc!r}")
            continue
        if not isinstance(f, dict) or not f.get("market_data_valid"):
            continue
        curr_pos = f.get("position") or dict(pos)
        try:
            manage_position_tp_and_trailing(f, curr_pos, trackers, timestamp_full, executed_actions)
        except Exception as exc:
            executed_actions.append(f"[快速建档] {inst_id} 建档异常，跳过: {exc!r}")
            continue
        if pos_key in trackers:
            adopted.append(pos_key)
    return adopted
