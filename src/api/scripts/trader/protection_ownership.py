"""手动止盈止损单保护：识别用户手动挂的保护腿，自动化不得撤单、改价或续期。

归属判定（任一命中即视为本系统所有，可被自动化管理）：
1. 腿 id 在本系统登记表 ``data/protection_owned_legs.json`` 中；
2. 腿 id 在当前持仓追踪器 ``position_trackers.json`` 的 ``leg_algo_ids`` 中；
3. Gate 委托 ``text`` 带 ``t-astra(tp|sl)*`` / ``t-r20(tp|sl)*`` 标签。

其余带 ``app``（App 手动）或 ``api``（API/外部手动，Gate 价格委托回显恒为 api）
且无系统登记证据的保护腿，一律视为用户手动单：不撤、不改、不续期。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Iterable, Mapping

MANUAL_TEXT_TOKENS = frozenset({"app", "api"})
OWNED_TEXT_TOKENS = (
    "oldfoxsl", "oldfoxtp", "oldfoxclose", "oldfox",
    "astrasl", "astratp", "r20sl", "r20tp",
)
OWNED_REGISTRY_FILE = "protection_owned_legs.json"
OWNED_TTL_S = 30 * 24 * 3600
OWNED_MAX_ENTRIES = 3000

_CACHE: dict[str, Any] = {"ts": 0.0, "ids": set()}


def _data_dir() -> Path:
    return Path(os.environ.get("ASTRA_DATA_DIR") or (Path(__file__).resolve().parents[2] / "data"))


def _collect_tracker_ids(trackers: Any) -> set[str]:
    out: set[str] = set()
    if not isinstance(trackers, Mapping):
        return out
    for tracker in trackers.values():
        if not isinstance(tracker, Mapping):
            continue
        mapping = tracker.get("leg_algo_ids")
        values: list[Any] = []
        if isinstance(mapping, Mapping):
            values = list(mapping.values())
        elif isinstance(mapping, (list, tuple, set)):
            values = list(mapping)
        for value in values:
            for part in str(value or "").split("|"):
                pid = part.strip()
                if pid:
                    out.add(pid)
    return out


def load_owned_leg_ids(trackers: Any = None, *, use_cache: bool = True) -> set[str]:
    """本系统自有的保护腿 id 集合（登记表 + 追踪器 leg_algo_ids）。"""
    now = time.time()
    if trackers is None and use_cache and now - float(_CACHE.get("ts") or 0.0) < 5.0:
        return set(_CACHE.get("ids") or set())
    owned: set[str] = set()
    data_dir = _data_dir()
    try:
        raw = json.loads((data_dir / OWNED_REGISTRY_FILE).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            owned.update(str(k) for k in raw.keys() if str(k).strip())
        elif isinstance(raw, list):
            owned.update(str(x) for x in raw if str(x).strip())
    except Exception:
        pass
    if trackers is None:
        try:
            trackers = json.loads((data_dir / "position_trackers.json").read_text(encoding="utf-8"))
        except Exception:
            trackers = {}
    owned.update(_collect_tracker_ids(trackers))
    if trackers is not None and use_cache:
        _CACHE["ts"] = now
        _CACHE["ids"] = set(owned)
    return owned


def register_owned_leg_ids(ids: Iterable[Any]) -> None:
    """登记本系统刚挂出的保护腿 id（跨进程持久化，避免重启后失去归属）。"""
    clean = [str(x).strip() for x in (ids or []) if str(x or "").strip()]
    if not clean:
        return
    path = _data_dir() / OWNED_REGISTRY_FILE
    now = time.time()
    data: dict[str, float] = {}
    try:
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    try:
                        ts = float(v)
                    except (TypeError, ValueError):
                        ts = now
                    if now - ts <= OWNED_TTL_S:
                        data[str(k)] = ts
            elif isinstance(raw, list):
                for k in raw:
                    if str(k).strip():
                        data[str(k)] = now
        for pid in clean:
            data[pid] = now
        if len(data) > OWNED_MAX_ENTRIES:
            keep = sorted(data.items(), key=lambda kv: kv[1])[-OWNED_MAX_ENTRIES:]
            data = dict(keep)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass
    _CACHE["ts"] = 0.0


def _entry_order_ids(inst_id: str, pos_side: str | None = None, entry_plan: Mapping[str, Any] | None = None) -> set[str]:
    """系统入场单 id 集合（开仓意图 + 当前入场计划），用于识别入场附带保护腿。"""
    keys: set[str] = set()
    if isinstance(entry_plan, Mapping):
        for field in ("order_id", "ordId", "client_order_id", "clOrdId"):
            value = str(entry_plan.get(field) or "").strip()
            if value:
                keys.add(value)
    want_side = "buy" if str(pos_side or "").lower() == "long" else ("sell" if pos_side else "")
    try:
        intents = json.loads((_data_dir() / "open_order_intents.json").read_text(encoding="utf-8"))
    except Exception:
        intents = []
    if isinstance(intents, list):
        for intent in intents:
            if not isinstance(intent, Mapping):
                continue
            if inst_id and str(intent.get("instId") or "") != inst_id:
                continue
            if want_side and str(intent.get("side") or "").lower() != want_side:
                continue
            plan = intent.get("entry_plan") if isinstance(intent.get("entry_plan"), Mapping) else {}
            for field in ("order_id", "client_order_id"):
                value = str(plan.get(field) or intent.get(field) or "").strip()
                if value:
                    keys.add(value)
    return keys


def adopt_existing_protection_legs(inst_id: str, pos_side: str | None = None,
                                   entry_plan: Mapping[str, Any] | None = None) -> int:
    """新建追踪器时登记「系统自己的」在挂保护腿（入场附带的保护单）。

    只登记有系统证据的腿：系统标签（t-*）、登记表/追踪器已有 id、或父单是系统入场单；
    用户手动挂的单（app/api 且无系统父单证据）绝不被登记，避免后续被自动化撤改。
    """
    try:
        from scripts import okx_rest
        rows = okx_rest.pending_algo_orders(inst_id) or []
    except Exception:
        return 0
    entry_ids = _entry_order_ids(inst_id, pos_side, entry_plan)
    ids: list[str] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        row_side = str(row.get("posSide") or "").strip().lower()
        if pos_side and row_side not in (str(pos_side).lower(), "net", ""):
            continue
        if not (row.get("slTriggerPx") or row.get("tpTriggerPx")):
            continue
        text = row_text(row)
        parent = str(row.get("parentOrderId") or "").strip()
        if parent and parent in entry_ids:
            pass  # 父单是系统入场单：入场附带保护腿
        elif text in MANUAL_TEXT_TOKENS:
            continue
        elif not (is_owned_leg(row) or text.startswith("t-")):
            continue
        ids.extend(leg_ids(row))
    unique = sorted(set(ids))
    register_owned_leg_ids(unique)
    return len(unique)


def row_text(row: Any) -> str:
    if not isinstance(row, Mapping):
        return ""
    parts = []
    for key in ("text", "clOrdId", "clientOrderId", "tag", "algoTag"):
        value = row.get(key)
        if value is not None:
            parts.append(str(value))
    return " ".join(parts).strip().lower()


def leg_ids(row: Any) -> list[str]:
    if not isinstance(row, Mapping):
        return []
    out: list[str] = []
    for key in ("algoId", "slAlgoId", "tpAlgoId", "id", "algo_id", "order_id"):
        value = row.get(key)
        if value:
            for part in str(value).split("|"):
                pid = part.strip()
                if pid and pid not in out:
                    out.append(pid)
    return out


def is_manual_leg(row: Any, *, role: str | None = None, owned_ids: Iterable[str] | None = None) -> bool:
    """True = 用户手动挂的止盈/止损腿，自动化不得触碰。"""
    if not isinstance(row, Mapping):
        return False
    text = row_text(row)
    # Gate 的 app 文本只可能是 App 手动单，优先级高于登记表
    if "app" in text.split():
        return True
    owned = load_owned_leg_ids() if owned_ids is None else set(owned_ids)
    if any(pid in owned for pid in leg_ids(row)):
        return False
    if any(tok in text for tok in OWNED_TEXT_TOKENS):
        return False
    r = str(role or "").lower()
    if r in ("sl", "tp"):
        flag = row.get(f"{r}Owned")
        if flag is not None:
            return not bool(flag)
    if any(tok.strip() in MANUAL_TEXT_TOKENS for tok in text.split()):
        return True
    # 组合 OCO 行：任一腿显式标为手动就不再整行动
    if row.get("slOwned") is False or row.get("tpOwned") is False:
        return True
    return False


def is_owned_leg(row: Any, *, role: str | None = None, owned_ids: Iterable[str] | None = None) -> bool:
    """True = 有明确证据是本系统挂出的保护腿（登记表/追踪器/标签/交易所回显 owned）。"""
    if not isinstance(row, Mapping):
        return False
    owned = load_owned_leg_ids() if owned_ids is None else set(owned_ids)
    if any(pid in owned for pid in leg_ids(row)):
        return True
    if any(tok in row_text(row) for tok in OWNED_TEXT_TOKENS):
        return True
    r = str(role or "").lower()
    if r in ("sl", "tp") and row.get(f"{r}Owned") is True:
        return True
    if row.get("slOwned") is True or row.get("tpOwned") is True:
        return True
    return False


SYSTEM_ORDER_PREFIXES = ("t-aq", "t-oldfox", "t-astra", "t-r20")


def _system_order_keys() -> set[str]:
    """本地开仓意图登记的 ordId / clOrdId（系统历史挂单归属，兼容旧 api 回显）。"""
    keys: set[str] = set()
    try:
        intents = json.loads((_data_dir() / "open_order_intents.json").read_text(encoding="utf-8"))
    except Exception:
        return keys
    if not isinstance(intents, list):
        return keys
    for intent in intents:
        if not isinstance(intent, Mapping):
            continue
        plan = intent.get("entry_plan") if isinstance(intent.get("entry_plan"), Mapping) else {}
        for field in ("order_id", "client_order_id"):
            value = str(plan.get(field) or intent.get(field) or "").strip()
            if value:
                keys.add(value)
    return keys


def is_manual_pending_order(row: Any, *, system_keys: Iterable[str] | None = None) -> bool:
    """普通委托层面的手动单保护：自动化不得撤销。

    判定为手动（True）：
    - 只减仓/平仓类委托（reduceOnly / close）；
    - 或带 ``app`` 文本的委托；
    - 或文本/客户单号不是系统前缀（``t-aq``/``t-oldfox``/``t-astra``/``t-r20``）且
      不在本地开仓意图登记表中的委托（用户通过 Gate 网页/API 手动挂的单回显为 api）。
    """
    if not isinstance(row, Mapping):
        return False
    for key in ("reduceOnly", "reduce_only", "is_reduce_only", "is_close", "close"):
        value = row.get(key)
        if isinstance(value, bool):
            if value:
                return True
        elif str(value).strip().lower() in {"true", "1", "yes"}:
            return True
    text = str(row.get("clOrdId") or row.get("clientOrderId") or row.get("text") or "").strip().lower()
    if text == "app":
        return True
    if text.startswith(SYSTEM_ORDER_PREFIXES):
        return False
    ord_id = str(row.get("ordId") or row.get("orderId") or "").strip()
    if text:
        keys = _system_order_keys() if system_keys is None else set(system_keys)
        if ord_id and ord_id in keys:
            return False
        if text in keys:
            return False
        # 非空且不是系统前缀：用户手动挂单
        return True
    return False


def manual_leg_ids(rows: Iterable[Any], *, owned_ids: Iterable[str] | None = None) -> set[str]:
    owned = load_owned_leg_ids() if owned_ids is None else set(owned_ids)
    out: set[str] = set()
    for row in rows or []:
        if is_manual_leg(row, owned_ids=owned):
            out.update(leg_ids(row))
    return out


def filter_manual_ids(ids: Iterable[Any], rows: Iterable[Any],
                      *, owned_ids: Iterable[str] | None = None) -> tuple[list[str], list[str]]:
    """把待撤/待改 id 拆成 (自动化可操作, 手动单跳过)。"""
    blocked = manual_leg_ids(rows, owned_ids=owned_ids)
    allowed: list[str] = []
    skipped: list[str] = []
    for raw in ids or []:
        for pid in (p.strip() for p in str(raw or "").split("|") if p.strip()):
            (skipped if pid in blocked else allowed).append(pid)
    return allowed, skipped
