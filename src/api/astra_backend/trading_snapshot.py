"""交易账户只读快照（余额/持仓/挂单），用户端与管理端共用。

每次调用都现读账户注册表并构造独立执行环境，避免在线程里改全局交易身份。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from astra_backend.trading_accounts import runtime_overrides

NOT_READY_TEXT = "交易所私有接口未配置凭证"
_API_ROOT = Path(__file__).resolve().parents[1]


def _read_json_file(path: Path) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _account_local_context(account_id: str, positions: list[dict[str, Any]], fetched_at: str) -> dict[str, Any]:
    """读取该账户自己的 AI 裁决/因子/日志/提示词，避免子账户视图混入主账户数据。"""
    from astra_backend.dashboard_payload.factors_view import build_factors_list
    from astra_backend.dashboard_payload.health import build_ai_health
    from astra_backend.trading_accounts import account_data_dir
    from astra_backend.trading_settings import shared_data_dir
    from scripts.trader.entry_outcomes import with_entry_outcomes

    data_dir = account_data_dir(account_id)
    history: list[Any] = []
    raw_history = _read_json_file(data_dir / "ai_brain_history.json")
    if isinstance(raw_history, list):
        history = [dict(item) for item in raw_history[:25] if isinstance(item, dict)]
        try:
            history = with_entry_outcomes(history, data_dir)
        except Exception:
            pass
    timestamp_full = fetched_at or time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        factors = build_factors_list(
            str(data_dir / "ai_brain_decisions.json"),
            str(data_dir / "trading_state.json"),
            str(shared_data_dir() / "factor_library_snapshot.json"),
            positions,
            timestamp_full,
        )[0]
    except Exception:
        factors = []
    logs: list[str] = []
    log_candidates = [
        _API_ROOT / "logs" / f"copy_trader.{account_id}.log",
        _API_ROOT / "logs" / f"ai_factor_trader.{account_id}.log",
    ]
    existing_logs = [path for path in log_candidates if path.exists()]
    log_file = max(existing_logs, key=lambda path: path.stat().st_mtime) if existing_logs else None
    if log_file is not None:
        try:
            logs = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]
        except Exception:
            logs = []
    try:
        ai_health = build_ai_health(data_dir, history)
    except Exception:
        ai_health = {}
    ai_last_prompt = ""
    prompt_file = data_dir / "ai_brain_last_prompt.txt"
    if prompt_file.exists():
        try:
            ai_last_prompt = prompt_file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            ai_last_prompt = ""
    # 该账户自己的台账/复盘/心法：取数规则对齐主看板，但只用账户目录，绝不回退主账户数据
    trades: list[dict[str, Any]] = []
    trades_total = 0
    performance: dict[str, Any] = {}
    try:
        from astra_backend.dashboard_payload.ledger_view import load_ledger_lifecycle_trades
        from astra_backend.dashboard_payload.readers import read_json as _read_panel_json
        from astra_backend.dashboard_payload.reset_state import read_reset_initial_state

        reset_time = "1970-01-01 00:00:00"
        try:
            rt, _ = read_reset_initial_state(str(data_dir))
            if not rt or str(rt) <= "2026-01-01 00:00:00":
                acc_init = _read_panel_json(str(data_dir / "account_initial_state.json"), {})
                evo_fallback = str(acc_init.get("evolution_start_time") or "")
                if evo_fallback > "2026-01-01 00:00:00":
                    rt = evo_fallback
            reset_time = str(rt or reset_time)
        except Exception:
            reset_time = "1970-01-01 00:00:00"
        ledger_min_time = "2026-12-08 00:00:00"
        if reset_time < ledger_min_time:
            reset_time = ledger_min_time
        valid_trades, _ = load_ledger_lifecycle_trades(
            str(data_dir / "trading_ledger.json"), str(data_dir), False, reset_time,
        )
        valid_trades = [dict(item) for item in valid_trades if isinstance(item, dict)]
        trades = valid_trades[:60]
        # load_ledger_lifecycle_trades 内部已按 60 笔截断；总数与绩效用原始台账重新统计，
        # 否则子账户超过 60 笔时截断披露与盈亏比都会失真
        from astra_backend.time_utils import beijing_text as _bj_text
        raw_ledger = _read_json_file(data_dir / "trading_ledger.json")
        if isinstance(raw_ledger, list):
            reset_text = _bj_text(reset_time)
            lifecycle_rows = []
            for r in raw_ledger:
                if not isinstance(r, dict):
                    continue
                c_time = _bj_text(r.get("close_time"))
                o_time = _bj_text(r.get("open_time"))
                t_time = _bj_text(r.get("time"))
                if (
                    (c_time and c_time >= reset_text)
                    or (o_time and o_time >= reset_text)
                    or (t_time and t_time >= reset_text)
                    or r.get("status") == "holding"
                ):
                    lifecycle_rows.append(r)
        else:
            lifecycle_rows = valid_trades
        trades_total = len(lifecycle_rows)
        closed = [t for t in lifecycle_rows if str(t.get("status") or "").lower() == "closed"]
        if closed:
            gross_win = sum(max(0.0, float(t.get("net_pnl") or 0.0)) for t in closed)
            gross_loss = sum(abs(min(0.0, float(t.get("net_pnl") or 0.0))) for t in closed)
            if gross_loss > 0:
                profit_factor: float | None = round(gross_win / gross_loss, 2)
            elif gross_win > 0:
                profit_factor = 99.99
            else:
                profit_factor = None
            performance = {
                "profit_factor": profit_factor,
                "closed_trades": len(closed),
                "total_trades": trades_total,
            }
    except Exception:
        trades, trades_total, performance = [], 0, {}
    review: dict[str, Any] = {}
    raw_review = _read_json_file(data_dir / "self_improvement_report.json")
    if isinstance(raw_review, dict) and raw_review:
        review = dict(raw_review)
        review["ai_last_prompt"] = ai_last_prompt
    # 心法记忆只读该账户目录下的镜像文件：主端 load_trading_memory_md 会优先读全局
    # structured_trading_memory.json，直接复用会把主账户心法串到子账户视图
    ai_memory_md = ""
    memory_file = data_dir / "AI_TRADING_MEMORY.md"
    if memory_file.is_file():
        try:
            ai_memory_md = memory_file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            ai_memory_md = ""
    return {
        "ai_brain_history": history,
        "factors": factors,
        "logs": logs,
        "ai_health": ai_health,
        "ai_last_prompt": ai_last_prompt,
        "trades": trades,
        "trades_total": trades_total,
        "performance": performance,
        "review": review,
        "ai_trading_memory_md": ai_memory_md,
    }


def account_environment(account_id: str, owner: str | int | None = None) -> Any:
    """按账户凭证构造只读查询环境；无凭证或不属于 owner 时返回 None。"""
    from scripts.okx_runtime import OKXEnvironment, _resolve_venue_base_url

    over = runtime_overrides(account_id, owner=owner)
    if not over:
        return None
    base_url = _resolve_venue_base_url(over["venue"], over["mode"], os.environ)
    return OKXEnvironment(
        over["mode"], over["api_key"], over["secret_key"], over["passphrase"],
        base_url, "multi-account", venue=over["venue"], account_id=over["account_id"])


def fetch_section(fn, env: Any) -> tuple[Any, str]:
    """单段取数：失败只记错误，不伪造 0 值。"""
    try:
        return fn(env=env), ""
    except Exception as exc:  # 交易所/网络错误各段独立
        return None, str(exc) or exc.__class__.__name__


def account_snapshot(account: dict[str, Any], owner: str | int | None = None) -> dict[str, Any]:
    """读取账户余额、持仓与挂单；各段独立失败并回传错误。"""
    from scripts import okx_rest

    env = account_environment(str(account["id"]), owner)
    if env is None:
        return {
            "account": account, "ready": False, "error": NOT_READY_TEXT,
            "balances": None, "positions": None, "pending_orders": None,
            "errors": {}, "fetched_at": "",
        }
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_bal = pool.submit(fetch_section, okx_rest.balances, env)
        f_pos = pool.submit(fetch_section, okx_rest.positions, env)
        f_ord = pool.submit(fetch_section, okx_rest.pending_orders, env)
        balances, balance_error = f_bal.result()
        positions, positions_error = f_pos.result()
        pending_orders, orders_error = f_ord.result()
    errors = {key: msg for key, msg in (
        ("balances", balance_error), ("positions", positions_error), ("pending_orders", orders_error)) if msg}
    return {
        "account": account,
        "ready": True,
        "identity": env.identity,
        "balances": balances,
        "positions": positions,
        "pending_orders": pending_orders,
        "errors": errors,
        "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def _usdt_balance_summary(balances: Any) -> dict[str, float] | None:
    """从交易所 balances 取 USDT 资金摘要；读不到返回 None（不以 0 冒充未知）。"""
    rows = balances if isinstance(balances, list) else []
    details = rows[0].get("details") if rows and isinstance(rows[0], dict) else None
    for item in details or []:
        if not isinstance(item, dict) or str(item.get("ccy", "")).upper() != "USDT":
            continue

        def _num(key: str) -> float:
            try:
                return float(item.get(key) or 0.0)
            except (TypeError, ValueError):
                return 0.0

        return {
            "total_eq": _num("eq"),
            "avail_eq": _num("availBal") or _num("availEq"),
            "cash_bal": _num("cashBal"),
            "upl": _num("upl"),
        }
    return None


_BALANCE_SUMMARY_TTL_SECONDS = 15.0
_BALANCE_SUMMARY_CACHE: dict[str, tuple[float, dict[str, float] | None]] = {}


def account_balance_summary(account: dict[str, Any], owner: str | int | None = None) -> dict[str, float]:
    """轻量读取账户 USDT 余额摘要（仅 balances 一段），带短 TTL 缓存避免列表刷新频繁打交易所。

    失败或无凭证时返回空字典，由前端显示 ``--``，绝不以 0 冒充未知。
    """
    from scripts import okx_rest

    account_id = str(account.get("id") or "")
    now = time.time()
    cached = _BALANCE_SUMMARY_CACHE.get(account_id)
    if cached and (now - cached[0]) < _BALANCE_SUMMARY_TTL_SECONDS:
        return dict(cached[1]) if cached[1] else {}
    env = account_environment(account_id, owner)
    summary: dict[str, float] | None = None
    if env is not None:
        try:
            summary = _usdt_balance_summary(okx_rest.balances(env=env))
        except Exception:
            summary = None
    _BALANCE_SUMMARY_CACHE[account_id] = (now, summary)
    return dict(summary) if summary else {}


def _empty_dashboard() -> dict[str, Any]:
    return {
        "account": {},
        "positions": [],
        "positions_summary": {"total": 0, "long_count": 0, "short_count": 0, "total_upl": 0.0, "items": []},
        "pending_orders": [],
        "ai_brain_history": [],
        "factors": [],
        "logs": [],
        "ai_health": {},
        "ai_last_prompt": "",
        "trades": [],
        "trades_total": 0,
        "performance": {},
        "review": {},
        "ai_trading_memory_md": "",
        "ready": False,
        "identity": "",
        "error": "",
        "errors": {},
        "fetched_at": "",
    }


def account_dashboard(account: dict[str, Any], owner: str | int | None = None) -> dict[str, Any]:
    """按账户装配实盘看板片段：资金摘要 + 规范化持仓/挂单（只读，直连交易所）。

    持仓/挂单复用主看板的规范化与云端保护核验逻辑，前端可直接替换
    KpiRibbon / 持仓面板 / 挂单面板 / 图表叠加的数据源。
    """
    from astra_backend.dashboard_payload.algo_protection import collect_algo_protection
    from astra_backend.dashboard_payload.factors import (
        enrich_position_risk_fields,
        load_position_trackers,
    )
    from astra_backend.dashboard_payload.order_view import collect_pending_order_rows
    from astra_backend.dashboard_payload.position_view import collect_position_rows
    from astra_backend.trading_accounts import account_data_dir
    from scripts.instrument_pool import load_instruments

    account_id = str(account["id"])
    snap = account_snapshot(account, owner)
    if not snap.get("ready"):
        return {**_empty_dashboard(), "error": snap.get("error", NOT_READY_TEXT)}
    env = account_environment(account_id, owner)
    if env is None:
        return {**_empty_dashboard(), "error": NOT_READY_TEXT}

    mode = str(account.get("environment") or "demo").lower()
    account_mode = "DEMO" if mode == "demo" else "LIVE"
    tracker_file = account_data_dir(account_id) / "position_trackers.json"
    trackers = load_position_trackers(tracker_file)

    protection_errors: list[str] = []
    positions: list[dict[str, Any]] = []
    collect_position_rows(
        snap.get("positions") or [], positions, trackers, load_instruments=load_instruments,
    )

    def _fetch_json(fn, *args, **kwargs):
        try:
            return True, fn(*args, env=env, **kwargs), ""
        except Exception as exc:  # 单腿读失败只记账，不伪造保护结论
            return False, None, str(exc) or exc.__class__.__name__

    if positions:
        collect_algo_protection(
            positions, protection_errors, _fetch_json,
            lambda rows, trs: enrich_position_risk_fields(tracker_file, rows, trs), trackers,
        )
    # 规范化时读的是全局主账户环境，这里按所选账户覆盖（避免实盘/模拟标识串账）
    for row in positions:
        row["account_mode"] = account_mode
        row["environment"] = mode

    pending_orders: list[dict[str, Any]] = []
    collect_pending_order_rows(
        snap.get("pending_orders") or [], pending_orders,
        tz_beijing=dt.timezone(dt.timedelta(hours=8)), datetime=dt,
    )
    for row in pending_orders:
        row["account_mode"] = account_mode
        row["environment"] = mode

    errors = dict(snap.get("errors") or {})
    if protection_errors:
        errors["protection"] = "; ".join(protection_errors[:3])

    long_count = sum(1 for p in positions if p.get("side") == "long")
    short_count = sum(1 for p in positions if p.get("side") == "short")
    total_pos_upl = round(sum((float(p.get("upl") or 0.0) for p in positions), 0.0), 2)
    total_pos_margin = round(sum((float(p.get("margin_usdt") or 0.0) for p in positions), 0.0), 2)

    account_summary: dict[str, Any] = {}
    balance = _usdt_balance_summary(snap.get("balances"))
    if balance is not None:
        total_eq = round(balance["total_eq"], 2)
        account_summary = {
            "total_eq": total_eq,
            "avail_eq": round(balance["avail_eq"], 2),
            "cash_bal": round(balance["cash_bal"], 2),
            "upl": round(balance["upl"], 2),
            "pos_upl_total": total_pos_upl,
            "total_pos_margin": total_pos_margin,
            "margin_usage_pct": round(total_pos_margin / total_eq * 100, 1) if total_eq > 0 else 0.0,
            "environment": mode,
        }

    fetched_at = snap.get("fetched_at", "")
    local_context = _account_local_context(account_id, positions, fetched_at)
    return {
        **_empty_dashboard(),
        **local_context,
        "account": account_summary,
        "positions": positions,
        "positions_summary": {
            "total": len(positions),
            "long_count": long_count,
            "short_count": short_count,
            "total_upl": total_pos_upl,
            "items": positions,
        },
        "pending_orders": pending_orders,
        "ready": True,
        "identity": snap.get("identity", ""),
        "errors": errors,
        "fetched_at": fetched_at,
    }
