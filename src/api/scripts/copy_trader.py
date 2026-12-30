"""子账户跟单执行器：镜像主账户开平仓，并按子账户风控策略计算开仓金额。

主账户仍由 AI 投委会决策；注册子账户不再独立调用 AI，而是由本脚本按主账户
实际持仓同步开仓/平仓。开仓手数使用 ``size_for_stop_risk`` 依据子账户权益、
止损距离、杠杆、保证金占比上限与组合风险预算计算。
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import scripts.okx_rest as okx_rest
from astra_backend.time_utils import BJ_TZ
from astra_backend.trading_settings import shared_data_dir
from scripts import risk_constants as rc
from scripts.instrument_pool import is_pool_tail_inst, pool_tail_risk_scale
from scripts.trader.sizing import size_for_stop_risk

LOGGER = logging.getLogger("copy_trader")
_INJECTED_ENV_KEYS = ("ASTRA_ACCOUNT_ID", "ASTRA_DATA_DIR", "ASTRA_EDITION")
_STATE_FILE = "copy_trader_state.json"


# ---------------------------------------------------------------------------
# 通用小工具
# ---------------------------------------------------------------------------

def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _norm_inst(value: Any) -> str:
    text = str(value or "").strip().upper().replace("-", "_")
    if not text:
        return ""
    if not text.endswith("_USDT"):
        text = f"{text}_USDT"
    return text


def _base_symbol(inst: str, tracker: dict[str, Any] | None = None) -> str:
    if tracker:
        name = str(tracker.get("name") or "").strip()
        if name:
            return name
    return inst.split("_")[0] if inst else ""


def _side_cn(side: str) -> str:
    return "多" if side == "long" else "空"


_SIDE_ALIASES = {"多": "long", "做多": "long", "空": "short", "做空": "short"}


def _side_key(side: Any) -> str:
    return _SIDE_ALIASES.get(str(side or ""), "")


def _now_bj(now: datetime | None = None) -> datetime:
    value = now or datetime.now(BJ_TZ)
    if value.tzinfo is None:
        return value.replace(tzinfo=BJ_TZ)
    return value.astimezone(BJ_TZ)


def _bj_text(value: datetime) -> str:
    return _now_bj(value).strftime("%Y-%m-%d %H:%M:%S")


def _ms_to_bj(value: Any) -> str:
    ms = _safe_float(value)
    if ms <= 0:
        return ""
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).astimezone(BJ_TZ).strftime("%Y-%m-%d %H:%M:%S")


def _duration_text(open_time: str, close_time: str) -> str:
    try:
        start = datetime.strptime(open_time, "%Y-%m-%d %H:%M:%S")
        end = datetime.strptime(close_time, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return ""
    minutes = max(0, int((end - start).total_seconds() // 60))
    hours, mins = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    if days:
        return f"{days}天{hours}时"
    if hours:
        return f"{hours}时{mins}分"
    return f"{mins}分"


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("读取 %s 失败: %s", path, exc)
        return default


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    fd, temp_path = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def _account_dir() -> Path:
    override = os.environ.get("ASTRA_DATA_DIR", "").strip()
    return Path(override).expanduser().resolve() if override else shared_data_dir()


def _main_dir() -> Path:
    return shared_data_dir()


def _main_environment():
    """解析主账户交易环境（忽略当前子进程注入的子账户身份）。"""
    from scripts.okx_runtime import selected_environment

    saved = dict(os.environ)
    for key in _INJECTED_ENV_KEYS:
        os.environ.pop(key, None)
    try:
        return selected_environment()
    finally:
        os.environ.clear()
        os.environ.update(saved)


def _tracker_key(inst: str, side: str) -> str:
    return f"{inst}_{side}"


def _find_tracker(trackers: dict[str, Any], inst: str, side: str) -> dict[str, Any] | None:
    if not isinstance(trackers, dict):
        return None
    key = _tracker_key(inst, side)
    item = trackers.get(key)
    if isinstance(item, dict):
        return item
    for value in trackers.values():
        if not isinstance(value, dict):
            continue
        if _norm_inst(value.get("instId")) == inst and str(value.get("posSide") or value.get("side") or "").lower() == side:
            return value
    return None


def _remove_tracker(trackers: dict[str, Any], inst: str, side: str) -> None:
    if not isinstance(trackers, dict):
        return
    for key in list(trackers.keys()):
        value = trackers.get(key)
        if key == _tracker_key(inst, side):
            trackers.pop(key, None)
            continue
        if isinstance(value, dict) and _norm_inst(value.get("instId")) == inst and str(value.get("posSide") or value.get("side") or "").lower() == side:
            trackers.pop(key, None)


def _position_map(rows: Any) -> dict[tuple[str, str], dict[str, Any]]:
    result: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        inst = _norm_inst(row.get("instId") or row.get("inst_id") or row.get("symbol"))
        side = str(row.get("posSide") or row.get("pos_side") or "").strip().lower()
        size = abs(_safe_float(row.get("pos") or row.get("size") or row.get("contracts")))
        if not inst or side not in ("long", "short") or size <= 0:
            continue
        item = dict(row)
        item.update({"instId": inst, "posSide": side, "size": size})
        result[(inst, side)] = item
    return result


def _balances() -> tuple[float, float]:
    rows = okx_rest.balances()
    if not rows:
        return 0.0, 0.0
    first = rows[0] if isinstance(rows[0], dict) else {}
    equity = _safe_float(first.get("totalEq") or first.get("total_eq"))
    available = 0.0
    details = first.get("details") or first.get("assets") or []
    for detail in details if isinstance(details, list) else []:
        if not isinstance(detail, dict):
            continue
        if str(detail.get("ccy") or detail.get("currency") or "").upper() == "USDT":
            available = _safe_float(detail.get("availEq") or detail.get("availBal") or detail.get("available"))
            if equity <= 0:
                equity = _safe_float(detail.get("eq") or detail.get("equity"))
            break
    if available <= 0:
        available = _safe_float(first.get("availEq") or first.get("available"))
    return max(0.0, equity), max(0.0, available)


def _instrument_spec(inst: str, env: Any):
    try:
        from astra_backend.exchanges.gate import GateAdapter

        adapter = GateAdapter(environment=getattr(env, "mode", None) or "live")
        spec = adapter.fetch_instrument_spec(inst)
        if spec and spec.ct_val > 0:
            return spec
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("获取 %s 合约规格失败: %s", inst, exc)
    return None


def _main_uid(inst: str, side: str, tracker: dict[str, Any] | None, main_pos: dict[str, Any]) -> str:
    if tracker:
        uid = str(tracker.get("position_uid") or "").strip()
        if uid:
            return uid
        entry_ts = tracker.get("entryTs") or tracker.get("entryTime")
        if entry_ts:
            return f"{inst}:{side}:{entry_ts}"
    return f"{inst}:{side}:{main_pos.get('avgPx') or main_pos.get('openTime') or ''}"


def _leverage_for(main_pos: dict[str, Any], spec: Any) -> int:
    raw = _safe_float(main_pos.get("lever") or main_pos.get("leverage"))
    if raw <= 0:
        raw = rc.MAX_LEVERAGE
    lo = max(1, int(math.ceil(_safe_float(rc.MIN_LEVERAGE, 1.0))))
    hi = max(lo, int(math.floor(_safe_float(rc.MAX_LEVERAGE, raw))))
    spec_max = int(math.floor(_safe_float(getattr(spec, "max_leverage", 0.0), 0.0)))
    if spec_max > 0:
        hi = max(1, min(hi, spec_max))
        lo = min(lo, hi)
    return max(1, min(hi, max(lo, int(math.floor(raw)))))


def _valid_stops(side: str, entry: float, stop: float, take_profit: float) -> bool:
    if entry <= 0 or stop <= 0:
        return False
    if side == "long":
        if stop >= entry:
            return False
        if take_profit > 0 and take_profit <= entry:
            return False
    else:
        if stop <= entry:
            return False
        if take_profit > 0 and take_profit >= entry:
            return False
    return True


def _ledger_path(account_dir: Path) -> Path:
    return account_dir / "trading_ledger.json"


def _load_ledger(account_dir: Path) -> list[dict[str, Any]]:
    payload = _read_json(_ledger_path(account_dir), [])
    if isinstance(payload, dict):
        payload = payload.get("trades") or []
    return [item for item in payload if isinstance(item, dict)] if isinstance(payload, list) else []


def _find_holding_record(ledger: list[dict[str, Any]], base: str, side_cn: str) -> dict[str, Any] | None:
    for item in ledger:
        if item.get("status") == "closed":
            continue
        if str(item.get("inst") or "").upper() == base.upper() and _side_key(item.get("side")) == _side_key(side_cn):
            return item
    return None


def _upsert_holding_record(ledger: list[dict[str, Any]], record: dict[str, Any]) -> None:
    base = str(record.get("inst") or "").upper()
    side_cn = str(record.get("side") or "")
    ledger[:] = [
        item for item in ledger
        if not (item.get("status") != "closed"
                and str(item.get("inst") or "").upper() == base
                and _side_key(item.get("side")) == _side_key(side_cn))
    ]
    ledger.append(record)


def _history_row_for_close(inst: str, side: str, tracker: dict[str, Any] | None, since_ms: int, now_ms: int) -> dict[str, Any] | None:
    try:
        rows = okx_rest.positions_history(inst_id=inst, limit=20)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("查询 %s 平仓历史失败: %s", inst, exc)
        return None
    candidates: list[dict[str, Any]] = []
    entry_ms = int(_safe_float((tracker or {}).get("entryTs")) * 1000)
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if _norm_inst(row.get("instId") or row.get("symbol")) != inst:
            continue
        direction = str(row.get("direction") or row.get("posSide") or "").lower()
        if direction and direction != side:
            continue
        u_time = _safe_float(row.get("uTime") or row.get("closeTime"))
        c_time = _safe_float(row.get("cTime") or row.get("openTime"))
        if u_time >= since_ms and u_time <= now_ms + 120000:
            candidates.append(row)
        elif entry_ms > 0 and c_time > 0 and abs(c_time - entry_ms) <= 15 * 60 * 1000 and u_time >= entry_ms:
            candidates.append(row)
    if not candidates:
        return None
    return max(candidates, key=lambda item: _safe_float(item.get("uTime") or item.get("closeTime")))


def _close_info_from_row(row: dict[str, Any] | None, pre_pos: dict[str, Any], fallback_close_time: str) -> dict[str, Any]:
    mark_px = _safe_float(pre_pos.get("markPx") or pre_pos.get("mark_price") or pre_pos.get("avgPx"))
    if row:
        raw = row.get("_raw") if isinstance(row.get("_raw"), dict) else {}
        close_px = _safe_float(row.get("closeAvgPx") or row.get("avgClosePx") or row.get("closePx")) or mark_px
        open_px = _safe_float(row.get("openAvgPx") or row.get("avgOpenPx"))
        net_pnl = _safe_float(row.get("realizedPnl") if row.get("realizedPnl") is not None else row.get("pnl"))
        # Gate position_close：pnl = pnl_pnl + pnl_fee + pnl_fund，手续费/资金费分别在 pnl_fee / pnl_fund
        raw_fee = raw.get("pnl_fee") if raw.get("pnl_fee") is not None else raw.get("fee")
        fee = _safe_float(raw_fee if raw_fee is not None else row.get("fee"))
        raw_fund = raw.get("pnl_fund") if raw.get("pnl_fund") is not None else raw.get("fundingFee")
        funding_fee = _safe_float(raw_fund if raw_fund is not None else row.get("fundingFee"))
        raw_gross = raw.get("pnl_pnl")
        gross = _safe_float(raw_gross) if raw_gross is not None else (net_pnl - fee - funding_fee)
        lever = _safe_float(raw.get("leverage") or raw.get("lever"))
        close_time = _ms_to_bj(row.get("uTime") or row.get("closeTime")) or fallback_close_time
        return {
            "close_px": close_px,
            "open_px": open_px,
            "net_pnl": net_pnl,
            "gross_pnl": gross,
            "fee": fee,
            "funding_fee": funding_fee,
            "lever": lever,
            "close_time": close_time,
            "from_history": True,
        }
    return {
        "close_px": mark_px,
        "open_px": 0.0,
        "net_pnl": _safe_float(pre_pos.get("upl") or pre_pos.get("unrealizedPnl")),
        "gross_pnl": _safe_float(pre_pos.get("upl") or pre_pos.get("unrealizedPnl")),
        "fee": 0.0,
        "funding_fee": 0.0,
        "lever": 0.0,
        "close_time": fallback_close_time,
        "from_history": False,
    }


def _record_closed_trade(
    ledger: list[dict[str, Any]],
    *,
    inst: str,
    side: str,
    tracker: dict[str, Any] | None,
    pre_pos: dict[str, Any],
    close_info: dict[str, Any],
    now: datetime,
    env: Any,
    exit_reason: str,
    default_entry_px: float = 0.0,
    default_size: float = 0.0,
    default_lever: int = 0,
) -> dict[str, Any]:
    base = _base_symbol(inst, tracker)
    side_cn = _side_cn(side)
    existing = _find_holding_record(ledger, base, side_cn)
    open_time = str((tracker or {}).get("entryTime") or (existing or {}).get("open_time") or "")
    if not open_time:
        open_time = _ms_to_bj((pre_pos or {}).get("openTime")) or _bj_text(now)
    # 交易所平仓历史里的开仓均价最权威；其次追踪器/持仓行/平仓前快照
    open_px = (
        _safe_float(close_info.get("open_px"))
        or _safe_float((tracker or {}).get("entryPx"))
        or _safe_float((existing or {}).get("open_px"))
        or _safe_float(pre_pos.get("avgPx"))
        or default_entry_px
    )
    size = _safe_float(pre_pos.get("size")) or _safe_float((tracker or {}).get("currentSz")) or _safe_float((existing or {}).get("sz")) or default_size
    existing_lever = _safe_float(str((existing or {}).get("lever") or "").rstrip("xX"))
    lever = (
        _safe_float(pre_pos.get("lever") or pre_pos.get("leverage"))
        or _safe_float((tracker or {}).get("lever"))
        or _safe_float(close_info.get("lever"))
        or existing_lever
        or default_lever
        or 0.0
    )
    margin = _safe_float(pre_pos.get("margin")) or _safe_float((existing or {}).get("margin"))
    ct_val = _safe_float((tracker or {}).get("ct_val"))
    if margin <= 0 and size > 0 and open_px > 0 and lever > 0:
        margin = (size * open_px * (ct_val if ct_val > 0 else 1.0)) / lever
    net_pnl = _safe_float(close_info.get("net_pnl"))
    fee = _safe_float(close_info.get("fee"))
    funding_fee = _safe_float(close_info.get("funding_fee"))
    # 平仓行必须唯一 id：旧实现沿用 holding_gate_* 持仓行 id，反复开平同一标的后
    # 多笔已平仓行撞键（前端列表 key 冲突、合并去重误判）
    close_ts = int(now.timestamp())
    row_id = f"copy_gate_{base}_{side_cn}_{close_ts}"
    used_ids = {str(item.get("id")) for item in ledger if isinstance(item, dict)}
    suffix = 1
    while row_id in used_ids:
        suffix += 1
        row_id = f"copy_gate_{base}_{side_cn}_{close_ts}_{suffix}"
    record = {
        "id": row_id,
        "inst": base,
        "side": side_cn,
        "venue": getattr(env, "venue", None) or "gate",
        "account_mode": "DEMO" if getattr(env, "simulated", False) else str(getattr(env, "mode", None) or "live").upper(),
        "environment": getattr(env, "mode", None) or "live",
        "margin": round(margin, 4),
        "sz": size,
        "lever": f"{lever:g}x" if lever > 0 else "",
        "open_time": open_time,
        "open_px": open_px,
        "close_time": close_info.get("close_time") or _bj_text(now),
        "close_px": _safe_float(close_info.get("close_px")),
        "pnl": round(net_pnl, 4),
        "net_pnl": round(net_pnl, 4),
        "gross_pnl": round(_safe_float(close_info.get("gross_pnl")), 4),
        "fee": round(fee, 4),
        "open_fee": round(fee / 2.0, 4) if fee else 0.0,
        "close_fee": round(fee / 2.0, 4) if fee else 0.0,
        "funding_fee": round(funding_fee, 4),
        "roi_pct": round(net_pnl / margin * 100.0, 2) if margin > 0 else 0.0,
        "status": "closed",
        "strategy": str((tracker or {}).get("strategy_tag") or (existing or {}).get("strategy") or "跟单主账户"),
        "exit_reason": exit_reason,
        "duration": _duration_text(open_time, close_info.get("close_time") or _bj_text(now)),
        "copy_trade": True,
    }
    if existing is not None:
        existing.clear()
        existing.update(record)
    else:
        ledger.append(record)
    return record


def _build_holding_record(
    *,
    inst: str,
    side: str,
    size: float,
    open_px: float,
    margin: float,
    leverage: int,
    tracker: dict[str, Any] | None,
    now: datetime,
    env: Any,
) -> dict[str, Any]:
    base = _base_symbol(inst, tracker)
    side_cn = _side_cn(side)
    return {
        "id": f"holding_gate_{base}_{side_cn}",
        "inst": base,
        "side": side_cn,
        "venue": getattr(env, "venue", None) or "gate",
        "environment": getattr(env, "mode", None) or "live",
        "margin": round(margin, 4),
        "sz": size,
        "lever": f"{leverage:g}x",
        "open_time": _bj_text(now),
        "open_px": open_px,
        "close_time": "",
        "close_px": 0.0,
        "pnl": 0.0,
        "net_pnl": 0.0,
        "gross_pnl": 0.0,
        "fee": 0.0,
        "roi_pct": 0.0,
        "status": "holding",
        "strategy": str((tracker or {}).get("strategy_tag") or "跟单主账户"),
        "exit_reason": "",
        "duration": "",
        "copy_trade": True,
    }


def _build_tracker_from_main(
    main_tracker: dict[str, Any],
    sub_pos: dict[str, Any] | None,
    inst: str,
    side: str,
    uid: str,
    account_id: str,
    *,
    now: datetime,
    entry_px: float | None = None,
    size: float | None = None,
    ct_val: float | None = None,
    leverage: int | None = None,
) -> dict[str, Any]:
    tracker = dict(main_tracker or {})
    sub = sub_pos or {}
    entry = _safe_float(entry_px) or _safe_float(sub.get("avgPx")) or _safe_float(main_tracker.get("entryPx"))
    sz = _safe_float(size) or _safe_float(sub.get("size")) or _safe_float(main_tracker.get("currentSz"))
    ts = int(now.timestamp())
    tracker.update({
        "instId": inst,
        "name": main_tracker.get("name") or inst.split("_")[0],
        "side": side,
        "entryPx": entry,
        "entryTs": ts,
        "entryTime": _bj_text(now),
        "initialSz": sz,
        "currentSz": sz,
        "entry_sz": sz,
        "highWaterMark": entry,
        "lowWaterMark": entry,
        "waterMarkSource": "mark",
        "position_uid": uid,
        "copy_source": "main",
        "copy_main_uid": uid,
        "copy_account_id": account_id,
        "adopted_role": "copy_trader",
        "decision_source": "copy_main",
        "ct_val": _safe_float(ct_val) or _safe_float(main_tracker.get("ct_val")),
    })
    if leverage:
        tracker["lever"] = leverage
    return tracker


def _sync_tracker_from_main(local: dict[str, Any], main_tracker: dict[str, Any], sub_pos: dict[str, Any]) -> bool:
    changed = False
    for key in ("initialStopPx", "trailingStopPx", "takeProfitPx", "scale_out_tp", "stage_desc", "strategy_tag"):
        if key in main_tracker and local.get(key) != main_tracker.get(key):
            local[key] = main_tracker.get(key)
            changed = True
    size = _safe_float(sub_pos.get("size"))
    if size > 0 and _safe_float(local.get("currentSz")) != size:
        local["currentSz"] = size
        changed = True
    if local.get("copy_source") != "main":
        local["copy_source"] = "main"
        changed = True
    return changed


def _open_risk_r(positions: dict[tuple[str, str], dict[str, Any]], trackers: dict[str, Any], equity: float) -> float:
    if equity <= 0:
        return 0.0
    one_r = min(equity * _safe_float(rc.RISK_PER_TRADE_EQUITY_RATIO), _safe_float(rc.MAX_RISK_PER_TRADE_USDT)) if _safe_float(rc.MAX_RISK_PER_TRADE_USDT) > 0 else equity * _safe_float(rc.RISK_PER_TRADE_EQUITY_RATIO)
    if one_r <= 0:
        return 0.0
    total = 0.0
    for (inst, side), pos in positions.items():
        tracker = _find_tracker(trackers, inst, side)
        if not tracker:
            continue
        entry = _safe_float(tracker.get("entryPx"))
        stop = _safe_float(tracker.get("trailingStopPx") or tracker.get("initialStopPx"))
        ct_val = _safe_float(tracker.get("ct_val"))
        size = _safe_float(tracker.get("currentSz")) or _safe_float(pos.get("size"))
        if entry <= 0 or stop <= 0 or ct_val <= 0 or size <= 0:
            continue
        if side == "long":
            risk_px = max(0.0, entry - stop)
        else:
            risk_px = max(0.0, stop - entry)
        total += size * risk_px * ct_val / one_r
    return total


def _daily_realized_pnl(ledger: list[dict[str, Any]], now: datetime) -> float:
    today = _bj_text(now)[:10]
    total = 0.0
    for item in ledger:
        if item.get("status") != "closed":
            continue
        if str(item.get("close_time") or "")[:10] != today:
            continue
        total += _safe_float(item.get("net_pnl") if item.get("net_pnl") is not None else item.get("pnl"))
    return total


def _max_margin_for(
    *,
    available: float,
    equity: float,
    inst: str,
    sub_positions: dict[tuple[str, str], dict[str, Any]],
    leverage: int,
    side_notional_used: float,
) -> float:
    if available <= 0 or leverage <= 0:
        return 0.0
    ratio_cap = available * _safe_float(rc.MAX_MARGIN_EQUITY_RATIO, 0.0)
    single_ratio_cap = max(0.0, _safe_float(rc.SINGLE_ASSET_EQUITY_RATIO, 0.0)) * available
    single_abs_cap = _safe_float(rc.MAX_SINGLE_ASSET_MARGIN, 0.0)
    if single_abs_cap > 0:
        single_ratio_cap = min(single_ratio_cap, single_abs_cap) if single_ratio_cap > 0 else single_abs_cap
    used_inst_margin = sum(
        _safe_float(pos.get("margin")) or (_safe_float(pos.get("size")) * _safe_float(pos.get("avgPx")) / max(1.0, _safe_float(pos.get("lever"), 1.0)))
        for (p_inst, _), pos in sub_positions.items()
        if p_inst == inst
    )
    if single_ratio_cap > 0:
        single_ratio_cap = max(0.0, single_ratio_cap - used_inst_margin)
    cap = ratio_cap
    if single_ratio_cap > 0:
        cap = min(cap, single_ratio_cap) if cap > 0 else single_ratio_cap
    total_exposure_cap = _safe_float(rc.MAX_TOTAL_EXPOSURE_USDT, 0.0)
    if total_exposure_cap > 0:
        remaining_notional = max(0.0, total_exposure_cap - side_notional_used)
        cap = min(cap, remaining_notional / leverage) if cap > 0 else remaining_notional / leverage
    return max(0.0, min(cap, available * 0.95)) if cap > 0 else available * 0.95


def _mirror_size(
    *,
    equity: float,
    available: float,
    entry_px: float,
    stop_px: float,
    ct_val: float,
    leverage: int,
    min_size: float,
    risk_scale: float,
    max_margin_usdt: float,
) -> tuple[float, float, float]:
    return size_for_stop_risk(
        equity_usdt=equity,
        entry_px=entry_px,
        stop_px=stop_px,
        ct_val=ct_val,
        leverage=float(leverage),
        step_sz=1.0,
        min_sz=max(1.0, float(min_size or 1.0)),
        max_margin_usdt=max_margin_usdt,
        risk_per_trade_ratio=_safe_float(rc.RISK_PER_TRADE_EQUITY_RATIO),
        max_risk_per_trade_usdt=_safe_float(rc.MAX_RISK_PER_TRADE_USDT),
        risk_scale=risk_scale,
    )


def _order_filled_size(result: Any) -> float:
    rows = result if isinstance(result, list) else [result]
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key in ("filledSize", "accFillSz", "filled"):
            if key in row:
                filled = _safe_float(row.get(key))
                if filled > 0:
                    return filled
                break
        else:
            filled = _safe_float(row.get("size"))
            if filled > 0:
                return filled
    return 0.0


def _place_mirror_order(
    *,
    inst: str,
    side: str,
    size: float,
    leverage: int,
    stop_px: float,
    take_profit_px: float,
) -> Any:
    okx_rest.set_leverage(inst, leverage, mgn_mode="cross")
    return okx_rest.place_order(
        inst,
        "buy" if side == "long" else "sell",
        size,
        ord_type="market",
        pos_side=side,
        td_mode="cross",
        attach_tp=take_profit_px if take_profit_px > 0 else None,
        attach_sl=stop_px,
    )


def _close_position(inst: str, side: str) -> bool:
    result = okx_rest.close_position(inst, side, td_mode="cross")
    rows = result if isinstance(result, list) else [result]
    for row in rows:
        if isinstance(row, dict) and row.get("error"):
            LOGGER.error("平仓 %s %s 失败: %s", inst, side, row.get("error"))
            return False
    return True


def _write_sync_status(account_dir: Path, env: Any) -> None:
    now = datetime.now(BJ_TZ)
    payload = {
        "generated_at": now.isoformat(),
        "environment": getattr(env, "mode", None) or "live",
        "venues": {
            str(getattr(env, "venue", None) or "gate"): {
                "status": "ok",
                "generated_at": now.isoformat(),
            }
        },
    }
    _write_json(account_dir / "ledger_sync_status.json", payload)


def _write_ledger_diff(ledger_file: Path, account_dir: Path, before: list[dict[str, Any]], after: list[dict[str, Any]]) -> None:
    """锁内读盘合并：只把本轮相对快照的新增/修改/删除叠加到最新台账，避免多进程互相覆盖。"""
    fresh = _load_ledger(account_dir)
    fresh_by_id: dict[str, dict[str, Any]] = {
        str(row.get("id")): row for row in fresh if isinstance(row, dict) and row.get("id")
    }
    before_by_id = {str(row.get("id")): row for row in before if isinstance(row, dict) and row.get("id")}
    after_by_id = {str(row.get("id")): row for row in after if isinstance(row, dict) and row.get("id")}
    for rid in set(before_by_id) - set(after_by_id):
        fresh_by_id.pop(rid, None)
    for rid, row in after_by_id.items():
        if before_by_id.get(rid) != row:
            fresh_by_id[rid] = row
    _write_json(ledger_file, list(fresh_by_id.values()))


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def run_cycle(*, dry_run: bool = False, now: datetime | None = None) -> dict[str, Any]:
    account_id = os.environ.get("ASTRA_ACCOUNT_ID", "").strip()
    if not account_id:
        return {"skipped": "not_subaccount", "actions": []}

    from scripts.okx_runtime import current_environment

    now_dt = _now_bj(now)
    account_dir = _account_dir()
    main_dir = _main_dir()
    env = current_environment()
    main_env = _main_environment()

    try:
        main_positions = _position_map(okx_rest.positions(env=main_env))
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("读取主账户持仓失败，跳过本轮跟单: %s", exc)
        return {"account_id": account_id, "error": f"main_positions: {exc}", "actions": []}
    try:
        sub_positions = _position_map(okx_rest.positions())
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("读取子账户持仓失败，跳过本轮跟单: %s", exc)
        return {"account_id": account_id, "error": f"sub_positions: {exc}", "actions": []}

    main_trackers = _read_json(main_dir / "position_trackers.json", {}) or {}
    trackers_path = account_dir / "position_trackers.json"
    trackers = _read_json(trackers_path, {}) or {}
    if not isinstance(trackers, dict):
        trackers = {}
    state_path = account_dir / _STATE_FILE
    state = _read_json(state_path, {"positions": {}}) or {"positions": {}}
    if not isinstance(state, dict):
        state = {"positions": {}}
    if not isinstance(state.get("positions"), dict):
        state["positions"] = {}
    ledger = _load_ledger(account_dir)
    ledger_before = [dict(item) for item in ledger if isinstance(item, dict)]
    equity, available = _balances()

    actions: list[dict[str, Any]] = []
    trackers_changed = False
    state_changed = False
    ledger_changed = False
    # 本轮已平仓但交易所平仓历史尚未落库（Gate position_close 有数秒延迟）的仓位：
    # 留待后续周期对账补齐，禁止用浮盈/0 费用凑一条假平仓行
    deferred_stale: set[tuple[str, str]] = set()

    def mark_state(uid: str, **payload: Any) -> None:
        nonlocal state_changed
        state["positions"][uid] = payload
        state_changed = True

    # 1) 平掉主账户没有的子账户仓位（切换跟单后的旧仓位、或主账户已平仓）
    for (inst, side), pos in list(sub_positions.items()):
        if (inst, side) in main_positions:
            continue
        tracker = _find_tracker(trackers, inst, side)
        if dry_run:
            actions.append({
                "action": "close", "inst": inst, "side": side, "size": pos.get("size"),
                "reason": "主账户当前无此仓位",
            })
            continue
        if not _close_position(inst, side):
            actions.append({"action": "close_failed", "inst": inst, "side": side})
            continue
        close_now = _now_bj(now)
        row = _history_row_for_close(
            inst, side, tracker,
            int((close_now - timedelta(minutes=3)).timestamp() * 1000),
            int(close_now.timestamp() * 1000),
        )
        close_info = _close_info_from_row(row, pos, _bj_text(close_now))
        if close_info.get("from_history"):
            _record_closed_trade(
                ledger,
                inst=inst,
                side=side,
                tracker=tracker,
                pre_pos=pos,
                close_info=close_info,
                now=close_now,
                env=env,
                exit_reason="跟单平仓（主账户已无持仓）",
            )
            ledger_changed = True
            actions.append({
                "action": "closed", "inst": inst, "side": side, "size": pos.get("size"),
                "close_px": close_info.get("close_px"), "net_pnl": close_info.get("net_pnl"),
            })
        else:
            deferred_stale.add((_norm_inst(inst), side))
            actions.append({
                "action": "closed_pending_reconcile", "inst": inst, "side": side, "size": pos.get("size"),
                "reason": "平仓历史尚未落库，下轮对账补齐",
            })
        _remove_tracker(trackers, inst, side)
        trackers_changed = True
        copy_uid = str((tracker or {}).get("copy_main_uid") or "").strip()
        if copy_uid:
            mark_state(copy_uid, status="closed", inst=inst, side=side, closed_at=_bj_text(close_now), reason="main_closed")

    # 2) 主/子都有仓位：同步追踪器（镜像主账户止损/止盈变化），并标记状态
    for (inst, side), pos in list(sub_positions.items()):
        if (inst, side) not in main_positions:
            continue
        main_tracker = _find_tracker(main_trackers, inst, side)
        uid = _main_uid(inst, side, main_tracker, main_positions[(inst, side)])
        local_key = _tracker_key(inst, side)
        local = trackers.get(local_key)
        if not isinstance(local, dict):
            if main_tracker:
                trackers[local_key] = _build_tracker_from_main(
                    main_tracker, pos, inst, side, uid, account_id, now=_now_bj(now),
                )
                trackers_changed = True
        elif main_tracker and _sync_tracker_from_main(local, main_tracker, pos):
            trackers_changed = True
        entry = state["positions"].get(uid)
        if not entry or entry.get("status") != "open":
            mark_state(uid, status="open", inst=inst, side=side, opened_at=_bj_text(_now_bj(now)), size=pos.get("size"))

    # 3) 已跟单但子账户仓位消失（止损/手动平仓）：标记关闭，避免下轮重复开仓
    for (inst, side), main_pos in list(main_positions.items()):
        if (inst, side) in sub_positions:
            continue
        main_tracker = _find_tracker(main_trackers, inst, side)
        uid = _main_uid(inst, side, main_tracker, main_pos)
        entry = state["positions"].get(uid)
        if not entry or entry.get("status") != "open":
            continue
        actions.append({
            "action": "skip_open", "inst": inst, "side": side,
            "reason": "已跟单仓位已离场（止损或手动平仓），不重复开仓",
        })
        if dry_run:
            continue
        local_tracker = _find_tracker(trackers, inst, side)
        row = _history_row_for_close(
            inst, side, local_tracker,
            int((_now_bj(now) - timedelta(hours=24)).timestamp() * 1000),
            int(_now_bj(now).timestamp() * 1000),
        )
        if row is not None:
            close_info = _close_info_from_row(row, {}, _bj_text(_now_bj(now)))
            _record_closed_trade(
                ledger,
                inst=inst,
                side=side,
                tracker=local_tracker,
                pre_pos={},
                close_info=close_info,
                now=_now_bj(now),
                env=env,
                exit_reason="跟单仓位已离场",
            )
            ledger_changed = True
        else:
            deferred_stale.add((_norm_inst(inst), side))
        _remove_tracker(trackers, inst, side)
        trackers_changed = True
        mark_state(uid, status="closed", inst=inst, side=side, closed_at=_bj_text(_now_bj(now)), reason="sub_position_gone")

    # 4) 开立主账户有、子账户没有的跟单仓位
    daily_pnl = _daily_realized_pnl(ledger, _now_bj(now))
    daily_limit = rc.effective_daily_loss_limit(available) if hasattr(rc, "effective_daily_loss_limit") else 0.0
    daily_loss_blocked = daily_limit > 0 and daily_pnl <= -daily_limit

    for (inst, side), main_pos in list(main_positions.items()):
        if (inst, side) in sub_positions:
            continue
        main_tracker = _find_tracker(main_trackers, inst, side)
        if not main_tracker:
            actions.append({
                "action": "skip_open", "inst": inst, "side": side,
                "reason": "主账户仓位缺少追踪器（无法确定止损与风控定仓）",
            })
            continue
        uid = _main_uid(inst, side, main_tracker, main_pos)
        state_entry = state["positions"].get(uid)
        if state_entry and state_entry.get("status") == "closed":
            actions.append({"action": "skip_open", "inst": inst, "side": side, "reason": "该主账户仓位已跟单结束，不重复开仓"})
            continue
        if state_entry and state_entry.get("status") == "open":
            actions.append({"action": "skip_open", "inst": inst, "side": side, "reason": "状态显示已开仓但交易所无持仓，等待下一轮核对"})
            continue
        if daily_loss_blocked:
            actions.append({"action": "skip_open", "inst": inst, "side": side, "reason": f"触发日内亏损上限（今日已实现 {daily_pnl:.2f} U）"})
            continue

        max_concurrent = int(_safe_float(getattr(rc, "MAX_CONCURRENT_POSITIONS_CAP", 0), 0.0))
        if max_concurrent > 0 and len(sub_positions) >= max_concurrent:
            actions.append({"action": "skip_open", "inst": inst, "side": side, "reason": f"达到最大同时持仓数 {max_concurrent}"})
            continue
        max_same_direction = int(_safe_float(rc.MAX_SAME_DIRECTION_POSITIONS, 0.0))
        same_side_count = sum(1 for (_, p_side) in sub_positions if p_side == side)
        if max_same_direction > 0 and same_side_count >= max_same_direction:
            actions.append({"action": "skip_open", "inst": inst, "side": side, "reason": f"达到同方向最大持仓数 {max_same_direction}"})
            continue

        try:
            ticker = okx_rest.ticker(inst)
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("获取 %s 行情失败: %s", inst, exc)
            ticker = {}
        entry_px = _safe_float(
            (ticker or {}).get("last") or (ticker or {}).get("markPx") or (ticker or {}).get("close")
        ) or _safe_float(main_pos.get("avgPx"))
        stop_px = _safe_float(main_tracker.get("trailingStopPx") or main_tracker.get("initialStopPx"))
        take_profit_px = _safe_float(main_tracker.get("takeProfitPx") or main_tracker.get("scale_out_tp"))
        if not _valid_stops(side, entry_px, stop_px, take_profit_px):
            actions.append({
                "action": "skip_open", "inst": inst, "side": side,
                "reason": f"止损/止盈价格无效（现价 {entry_px}，止损 {stop_px}，止盈 {take_profit_px}）",
            })
            continue

        spec = _instrument_spec(inst, env)
        if spec is None or _safe_float(getattr(spec, "ct_val", 0.0)) <= 0:
            actions.append({"action": "skip_open", "inst": inst, "side": side, "reason": "无法获取合约规格"})
            continue

        leverage = _leverage_for(main_pos, spec)
        portfolio_cap_r = _safe_float(getattr(rc, "MAX_PORTFOLIO_OPEN_RISK_R", 0.0), 0.0)
        risk_scale = 1.0
        if portfolio_cap_r > 0:
            open_r = _open_risk_r(sub_positions, trackers, equity)
            remaining_r = max(0.0, portfolio_cap_r - open_r)
            if remaining_r <= 0.05:
                actions.append({
                    "action": "skip_open", "inst": inst, "side": side,
                    "reason": f"组合在途风险预算已满（{open_r:.2f}R / {portfolio_cap_r:g}R）",
                })
                continue
            risk_scale = min(1.0, remaining_r)
        # 交易池末尾轮动位（每日涨幅榜替换的最后 5 个）跟单同样只用小仓位
        if is_pool_tail_inst(inst):
            risk_scale *= pool_tail_risk_scale()

        side_notional_used = sum(
            _safe_float(pos.get("margin")) * max(1.0, _safe_float(pos.get("lever"), 1.0))
            for (_, p_side), pos in sub_positions.items()
            if p_side == side
        )
        max_margin = _max_margin_for(
            available=available,
            equity=equity,
            inst=inst,
            sub_positions=sub_positions,
            leverage=leverage,
            side_notional_used=side_notional_used,
        )
        if max_margin <= 0:
            actions.append({"action": "skip_open", "inst": inst, "side": side, "reason": "可用保证金不足或达到敞口上限"})
            continue

        final_sz, risk_usdt, margin_usdt = _mirror_size(
            equity=equity,
            available=available,
            entry_px=entry_px,
            stop_px=stop_px,
            ct_val=_safe_float(spec.ct_val),
            leverage=leverage,
            min_size=_safe_float(getattr(spec, "min_size", 1.0), 1.0),
            risk_scale=risk_scale,
            max_margin_usdt=max_margin,
        )
        final_sz = float(int(math.floor(final_sz + 1e-9)))
        min_size_fallback = False
        if final_sz <= 0:
            # 最小 1 张兜底：风控定仓不足最小张数时，若最小张数所需保证金在额度内则按最小张数跟入
            floor_sz = max(1.0, _safe_float(getattr(spec, "min_size", 1.0), 1.0))
            one_notional = floor_sz * max(0.0, _safe_float(spec.ct_val)) * max(0.0, entry_px)
            one_margin = one_notional / max(1.0, float(leverage))
            one_risk = abs(entry_px - stop_px) * max(0.0, _safe_float(spec.ct_val)) * floor_sz
            if one_notional > 0 and one_margin > 0 and one_margin <= max_margin and one_margin <= available:
                final_sz = floor_sz
                risk_usdt = one_risk
                margin_usdt = one_margin
                min_size_fallback = True
                LOGGER.info(
                    "最小%.0f张兜底跟单 %s %s：风控定仓不足，按 %.0f 张开仓（保证金≈%.2fU，风险≈%.2fU）",
                    floor_sz, inst, side, final_sz, margin_usdt, risk_usdt,
                )
            else:
                actions.append({
                    "action": "skip_open", "inst": inst, "side": side,
                    "reason": f"按风控定仓后不足最小 1 张且 1 张保证金超限（权益 {equity:.2f} U，1R≈{equity * _safe_float(rc.RISK_PER_TRADE_EQUITY_RATIO):.2f} U，止损距离 {abs(entry_px - stop_px):g}）",
                })
                continue

        if dry_run:
            open_action = {
                "action": "open", "inst": inst, "side": side, "size": final_sz,
                "leverage": leverage, "entry_px": entry_px, "stop_px": stop_px,
                "take_profit_px": take_profit_px, "risk_usdt": round(risk_usdt, 4),
                "margin_usdt": round(margin_usdt, 4), "risk_scale": round(risk_scale, 3),
                "reason": "镜像主账户持仓",
            }
            if min_size_fallback:
                open_action["min_size_fallback"] = True
            actions.append(open_action)
            sub_positions[(inst, side)] = {"instId": inst, "posSide": side, "size": final_sz, "avgPx": entry_px, "margin": margin_usdt, "lever": leverage}
            available = max(0.0, available - margin_usdt)
            continue

        try:
            order_result = _place_mirror_order(
                inst=inst,
                side=side,
                size=final_sz,
                leverage=leverage,
                stop_px=stop_px,
                take_profit_px=take_profit_px,
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("开仓 %s %s %.0f 张失败: %s", inst, side, final_sz, exc)
            actions.append({"action": "open_failed", "inst": inst, "side": side, "size": final_sz, "error": str(exc)})
            continue
        filled = _order_filled_size(order_result)
        if filled <= 0:
            LOGGER.error("开仓 %s %s 返回未成交: %s", inst, side, order_result)
            actions.append({"action": "open_failed", "inst": inst, "side": side, "size": final_sz, "error": "order not filled"})
            continue

        fresh_positions = _position_map(okx_rest.positions())
        actual = fresh_positions.get((inst, side))
        actual_size = _safe_float((actual or {}).get("size")) or filled
        actual_entry = _safe_float((actual or {}).get("avgPx")) or entry_px
        actual_margin = _safe_float((actual or {}).get("margin")) or margin_usdt
        open_now = _now_bj(now)
        local_tracker = _build_tracker_from_main(
            main_tracker,
            actual,
            inst,
            side,
            uid,
            account_id,
            now=open_now,
            entry_px=actual_entry,
            size=actual_size,
            ct_val=_safe_float(spec.ct_val),
            leverage=leverage,
        )
        local_tracker["lever"] = leverage
        trackers[_tracker_key(inst, side)] = local_tracker
        trackers_changed = True
        holding = _build_holding_record(
            inst=inst,
            side=side,
            size=actual_size,
            open_px=actual_entry,
            margin=actual_margin,
            leverage=leverage,
            tracker=local_tracker,
            now=open_now,
            env=env,
        )
        _upsert_holding_record(ledger, holding)
        ledger_changed = True
        mark_state(
            uid,
            status="open",
            inst=inst,
            side=side,
            opened_at=_bj_text(open_now),
            entry_ts=int(open_now.timestamp()),
            size=actual_size,
            ledger_id=holding["id"],
        )
        sub_positions[(inst, side)] = actual or {
            "instId": inst, "posSide": side, "size": actual_size,
            "avgPx": actual_entry, "margin": actual_margin, "lever": leverage,
        }
        available = max(0.0, available - actual_margin)
        opened_action = {
            "action": "opened", "inst": inst, "side": side, "size": actual_size,
            "leverage": leverage, "entry_px": actual_entry, "stop_px": stop_px,
            "take_profit_px": take_profit_px, "risk_usdt": round(risk_usdt, 4),
            "margin_usdt": round(actual_margin, 4), "risk_scale": round(risk_scale, 3),
        }
        if min_size_fallback:
            opened_action["min_size_fallback"] = True
        actions.append(opened_action)
        LOGGER.info(
            "跟单开仓 %s %s %.0f 张 @%.6g 杠杆%dx 止损%.6g 止盈%.6g 风险%.2fU 保证金%.2fU",
            inst, side, actual_size, actual_entry, leverage, stop_px, take_profit_px, risk_usdt, actual_margin,
        )

    # 5) 对账清理：交易所已无持仓时，把台账/追踪器/状态中的残留持仓收敛为 closed，消除假持仓
    live_keys = {(str(_base_symbol(inst)).upper(), _side_cn(side)) for (inst, side) in sub_positions}
    stale_rows: list[tuple[dict[str, Any], str]] = []
    for row in ledger:
        if row.get("status") == "closed":
            continue
        side = _side_key(row.get("side"))
        if not side:
            continue
        base = str(row.get("inst") or "").upper()
        if (base, _side_cn(side)) not in live_keys:
            stale_rows.append((row, side))
    for row, side in stale_rows:
        base = str(row.get("inst") or "").upper()
        inst = f"{base}_USDT"
        if (_norm_inst(inst), side) in deferred_stale:
            # 本轮刚平仓且平仓历史尚未落库：下轮再对账，避免写入假盈亏
            actions.append({"action": "reconcile_deferred", "inst": base, "side": side})
            continue
        if dry_run:
            actions.append({"action": "reconcile_stale", "inst": base, "side": side})
            continue
        close_now = _now_bj(now)
        tracker = _find_tracker(trackers, inst, side)
        hist = _history_row_for_close(
            inst, side, tracker,
            int((close_now - timedelta(hours=24)).timestamp() * 1000),
            int(close_now.timestamp() * 1000),
        )
        close_info = _close_info_from_row(hist, {}, _bj_text(close_now))
        _record_closed_trade(
            ledger,
            inst=inst,
            side=side,
            tracker=tracker,
            pre_pos={},
            close_info=close_info,
            now=close_now,
            env=env,
            exit_reason="对账清理（交易所已无持仓）",
        )
        ledger_changed = True
        actions.append({"action": "reconciled_stale", "inst": base, "side": side})

    for key, value in list(trackers.items()):
        if not isinstance(value, dict):
            continue
        inst = _norm_inst(value.get("instId") or key.split("_")[0])
        side = str(value.get("posSide") or value.get("side") or "").lower()
        if (inst, side) in sub_positions:
            continue
        if not dry_run:
            _remove_tracker(trackers, inst, side)
            trackers_changed = True

    for uid, entry in list(state["positions"].items()):
        if not isinstance(entry, dict) or entry.get("status") != "open":
            continue
        inst = _norm_inst(entry.get("inst"))
        side = str(entry.get("side") or "").lower()
        if (inst, side) in sub_positions:
            continue
        if not dry_run:
            mark_state(
                uid, status="closed", inst=inst, side=side,
                closed_at=_bj_text(_now_bj(now)), reason="reconciled_no_exchange_position",
            )

    if not dry_run:
        if trackers_changed:
            _write_json(trackers_path, trackers)
        if state_changed:
            _write_json(state_path, state)
        if ledger_changed:
            # 台账写入前在锁内重新读盘并只叠加本轮差异：避免覆盖 ledger_sync 等其他进程刚写入的对账结果
            ledger_file = _ledger_path(account_dir)
            try:
                from astra_backend.file_locks import file_lock
            except Exception:  # noqa: BLE001
                file_lock = None
            if file_lock is not None:
                with file_lock(ledger_file):
                    _write_ledger_diff(ledger_file, account_dir, ledger_before, ledger)
            else:
                _write_ledger_diff(ledger_file, account_dir, ledger_before, ledger)
        _write_sync_status(account_dir, env)

    summary = {
        "account_id": account_id,
        "dry_run": dry_run,
        "equity": round(equity, 4),
        "available": round(available, 4),
        "main_positions": sorted(f"{inst}:{side}" for inst, side in main_positions),
        "sub_positions": sorted(f"{inst}:{side}" for inst, side in sub_positions),
        "actions": actions,
    }
    LOGGER.info("跟单周期完成: %s", json.dumps(summary, ensure_ascii=False))
    return summary


def _configure_logging() -> None:
    account_id = os.environ.get("ASTRA_ACCOUNT_ID", "main").strip() or "main"
    log_dir = ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("[%(asctime)s] %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(formatter)
    root.addHandler(stream)
    file_handler = logging.FileHandler(log_dir / f"copy_trader.{account_id}.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="子账户跟单执行器")
    parser.add_argument("--dry-run", action="store_true", help="只输出计划，不下单不写文件")
    args = parser.parse_args(argv)
    _configure_logging()
    if not os.environ.get("ASTRA_ACCOUNT_ID", "").strip():
        LOGGER.info("未设置 ASTRA_ACCOUNT_ID，跳过跟单")
        return 0
    try:
        summary = run_cycle(dry_run=args.dry_run)
    except Exception as exc:  # noqa: BLE001
        LOGGER.exception("跟单周期异常: %s", exc)
        return 1
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
