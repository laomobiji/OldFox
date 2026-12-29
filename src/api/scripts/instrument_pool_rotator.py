#!/usr/bin/env python3
"""每日交易池轮动：把标的池末尾 N 个（默认 5 个）位置替换为 24H 涨幅最高的 N 个标的。

规则：
- 池中前 len(pool)-N 个标的固定保留（BTC 等核心标的始终在前部）；
- 末尾 N 个位置里，BTC 与有持仓 / 持仓追踪器 / 挂单意图的标的受保护，不会被移除；
- 其余空位从全市场 USDT 永续合约中按 24H 涨幅从高到低补齐；
- 已存在于固定部分的标的不重复入选；
- 24H 成交额低于 ASTRA_POOL_ROTATION_MIN_VOL_USD（默认 1,000,000 USDT）的合约不入选；
- 标的池文件不可信、行情拉取失败或持仓文件不可读时本次不轮动（fail-closed）。
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Iterable

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from astra_backend.editions import get_edition
from astra_backend.exchanges.base import canonical_base
from astra_backend.exchanges.registry import get_adapter
from scripts import instrument_pool
from scripts.instrument_pool import (
    from_exchange_spec,
    from_gate_contract,
    load_instruments,
    mutate_instruments,
)
from scripts.market_data_service import fetch_tickers_bulk

ROTATE_SLOTS = 5
DEFAULT_MIN_QUOTE_VOL_USD = 1_000_000.0
#: 与 ai_factor_trader.OPEN_INTENT_TTL_MS 对齐：过期意图不再保护槽位
OPEN_INTENT_TTL_MS = 6 * 3600 * 1000


class RotationBlocked(RuntimeError):
    """前置条件不满足，本轮拒绝轮动（fail-closed）。"""


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def change_pct_24h(ticker: dict[str, Any]) -> float | None:
    """从归一化 ticker 提取 24H 涨跌幅（百分比）；无法判断时返回 None。"""
    for key in ("chg24h", "change_percentage", "chg"):
        if ticker.get(key) is not None:
            try:
                return float(ticker[key])
            except (TypeError, ValueError):
                pass
    last = _safe_float(ticker.get("last"))
    open24h = _safe_float(ticker.get("open24h"))
    if last > 0 and open24h > 0:
        return (last - open24h) / open24h * 100.0
    return None


def quote_volume_24h(ticker: dict[str, Any]) -> float:
    """24H 计价币成交额（USDT）。"""
    for key in ("volCcy24h", "quoteVolume", "volume_24h_quote"):
        if ticker.get(key) not in (None, ""):
            return _safe_float(ticker.get(key))
    return 0.0


def rank_top_gainers(
    tickers: dict[str, dict[str, Any]],
    *,
    valid_symbol,
    min_quote_vol: float,
    exclude_ids: Iterable[str] = (),
) -> list[tuple[str, float]]:
    """按 24H 涨幅降序返回 (instId, chg%)，过滤非本版合约 / 低流动性 / 排除项。"""
    excluded = {str(item).strip().upper() for item in exclude_ids if item}
    ranked: list[tuple[str, float]] = []
    for inst_id, ticker in (tickers or {}).items():
        iid = str(inst_id or "").strip().upper()
        if not iid or iid in excluded or not isinstance(ticker, dict):
            continue
        if not valid_symbol(iid):
            continue
        chg = change_pct_24h(ticker)
        if chg is None:
            continue
        if quote_volume_24h(ticker) < min_quote_vol:
            continue
        ranked.append((iid, chg))
    ranked.sort(key=lambda row: (-row[1], row[0]))
    return ranked


def _read_optional_json(path: Path, expected_type: type):
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RotationBlocked(f"{path.name} 不可读：{exc}") from exc
    if not isinstance(data, expected_type):
        raise RotationBlocked(f"{path.name} 结构异常（期望 {expected_type.__name__}）")
    return data


def protected_bases(data_dir: Path) -> set[str]:
    """当前有持仓 / 追踪器 / 挂单意图的币种 base 集合；文件损坏时抛 RotationBlocked。"""
    bases: set[str] = set()
    trackers = _read_optional_json(data_dir / "position_trackers.json", dict)
    if isinstance(trackers, dict):
        for key, value in trackers.items():
            bases.add(canonical_base(key))
            if isinstance(value, dict) and value.get("instId"):
                bases.add(canonical_base(value["instId"]))
    state = _read_optional_json(data_dir / "trading_state.json", dict)
    if isinstance(state, dict):
        for item in state.get("instruments") or []:
            if isinstance(item, dict) and item.get("position"):
                bases.add(canonical_base(item.get("instId") or item.get("name") or ""))
    intents = _read_optional_json(data_dir / "open_order_intents.json", list)
    if isinstance(intents, list):
        now_ms = time.time() * 1000
        for item in intents:
            if not isinstance(item, dict) or not item.get("instId"):
                continue
            ts = _safe_float(item.get("ts"))
            if ts > 0 and now_ms - ts > OPEN_INTENT_TTL_MS:
                continue
            bases.add(canonical_base(item["instId"]))
    bases.discard("")
    return bases


def _entry_id(item: dict[str, Any]) -> str:
    return str(item.get("instId") or "").strip().upper()


def _is_protected(item: dict[str, Any], protected: set[str], btc_symbol: str) -> bool:
    iid = _entry_id(item)
    return iid == str(btc_symbol or "").strip().upper() or canonical_base(iid) in protected


def split_pool(pool: list[dict[str, Any]], protected: set[str], btc_symbol: str, slots: int = ROTATE_SLOTS):
    """拆分为 (固定前缀, 末尾槽位, 受保护槽位索引集合)。"""
    if not pool:
        return [], [], set()
    fixed_count = max(len(pool) - slots, 1)
    fixed = [dict(item) for item in pool[:fixed_count]]
    tail = [dict(item) for item in pool[fixed_count:]]
    protected_slots = {idx for idx, item in enumerate(tail) if _is_protected(item, protected, btc_symbol)}
    return fixed, tail, protected_slots


def rotate_pool(
    pool: list[dict[str, Any]],
    replacement_entries: list[dict[str, Any]],
    protected: set[str],
    btc_symbol: str,
    slots: int = ROTATE_SLOTS,
) -> list[dict[str, Any]]:
    """用涨幅榜候选替换末尾非受保护槽位；候选不足时保留原标的。"""
    fixed, tail, protected_slots = split_pool(pool, protected, btc_symbol, slots)
    if not tail:
        return [dict(item) for item in pool]
    reserved = {_entry_id(item) for item in fixed}
    reserved |= {_entry_id(tail[idx]) for idx in protected_slots}
    queue = [dict(entry) for entry in replacement_entries if _entry_id(entry) and _entry_id(entry) not in reserved]
    new_tail: list[dict[str, Any]] = []
    for idx, item in enumerate(tail):
        if idx in protected_slots:
            new_tail.append(item)
        elif queue:
            new_tail.append(queue.pop(0))
        else:
            new_tail.append(item)
    return fixed + new_tail


def _fetch_replacement_entries(
    venue: str,
    ranked: list[tuple[str, float]],
    reserved_ids: set[str],
    need: int,
) -> list[dict[str, Any]]:
    adapter = get_adapter(venue)
    entries: list[dict[str, Any]] = []
    for inst_id, chg in ranked:
        if len(entries) >= need:
            break
        if inst_id in reserved_ids:
            continue
        try:
            if venue == "gate":
                raw = adapter.fetch_contract(inst_id)
                if not raw or raw.get("in_delisting") is True:
                    continue
                if str(raw.get("status") or "trading").lower() != "trading":
                    continue
                entry = from_gate_contract(raw)
            else:
                spec = adapter.fetch_instrument_spec(inst_id, refresh=True)
                if spec is None or str(getattr(spec, "status", "")).lower() != "trading":
                    continue
                entry = from_exchange_spec(spec)
        except Exception as exc:
            print(f"[pool_rotation] warn 合约规格拉取失败 {inst_id}: {exc}", file=sys.stderr)
            continue
        if not _entry_id(entry) or not entry.get("name"):
            continue
        entries.append(entry)
        print(f"[pool_rotation] 入选 {inst_id} 24H涨幅={chg:+.2f}%")
    return entries


def run(dry_run: bool = False) -> int:
    edition = get_edition()
    pool = load_instruments()
    if not instrument_pool.pool_is_trustworthy():
        raise RotationBlocked(f"标的池状态不可信（{instrument_pool.pool_state().get('status')}），跳过轮动")
    try:
        protected = protected_bases(instrument_pool.DATA_DIR)
    except RotationBlocked:
        raise
    except Exception as exc:
        raise RotationBlocked(f"持仓信息读取失败：{exc}") from exc

    fixed, tail, protected_slots = split_pool(pool, protected, edition.btc_symbol)
    need = len(tail) - len(protected_slots)
    if need <= 0:
        print("[pool_rotation] 末尾槽位全部受保护（持仓/追踪器/BTC），本轮不替换")
        return 0

    tickers = fetch_tickers_bulk()
    if not tickers:
        raise RotationBlocked("行情拉取失败（空响应），本轮不轮动")

    reserved_ids = {_entry_id(item) for item in fixed}
    reserved_ids |= {_entry_id(tail[idx]) for idx in protected_slots}
    min_vol = _safe_float(os.getenv("ASTRA_POOL_ROTATION_MIN_VOL_USD"), DEFAULT_MIN_QUOTE_VOL_USD)
    ranked = rank_top_gainers(
        tickers,
        valid_symbol=edition.is_valid_symbol,
        min_quote_vol=min_vol,
        exclude_ids=reserved_ids,
    )
    entries = _fetch_replacement_entries(edition.venue, ranked, reserved_ids, need)
    if not entries:
        raise RotationBlocked("没有符合条件的涨幅候选，本轮不轮动")

    updated = rotate_pool(pool, entries, protected, edition.btc_symbol)
    old_ids = [_entry_id(item) for item in pool]
    new_ids = [_entry_id(item) for item in updated]
    if old_ids == new_ids:
        print("[pool_rotation] 末尾槽位已是当前涨幅榜前列，无需变更")
        return 0

    removed = [iid for iid in old_ids if iid not in new_ids]
    added = [iid for iid in new_ids if iid not in old_ids]
    summary = (
        f"固定保留 {len(fixed)} 个，末尾 {len(tail)} 位更新："
        f"移除 {', '.join(removed) or '无'} → 新增 {', '.join(added) or '无'}"
    )
    if dry_run:
        print(f"[pool_rotation] dry-run {summary}")
        return 0

    def _mutator(current: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        next_pool = rotate_pool(current, entries, protected, edition.btc_symbol)
        if [_entry_id(item) for item in current] == [_entry_id(item) for item in next_pool]:
            return None
        return next_pool

    mutate_instruments(_mutator)
    print(f"[pool_rotation] 完成：{summary}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        return run(dry_run="--dry-run" in args)
    except RotationBlocked as exc:
        print(f"[pool_rotation] 跳过：{exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"[pool_rotation] 失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
