"""手动止盈止损单保护：识别用户手动挂的保护腿，自动化不得撤单、改价或续期。

Gate 价格委托的 ``initial.text`` 里，``t-astra(tp|sl)*`` / ``t-r20(tp|sl)*`` 是本系统
标签；``app``（App 手动挂单）与 ``api``（API/外部手动挂单）视为用户手动单。
``pending_algo_orders`` 已把该判定写入 ``slOwned`` / ``tpOwned``。
无显式手动证据的历史/测试行保持兼容，不额外限制。
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

MANUAL_TEXT_TOKENS = frozenset({"app", "api"})
OWNED_TEXT_TOKENS = ("astrasl", "astratp", "r20sl", "r20tp")


def row_text(row: Any) -> str:
    if not isinstance(row, Mapping):
        return ""
    parts = []
    for key in ("text", "clOrdId", "clientOrderId", "tag", "algoTag"):
        value = row.get(key)
        if value is not None:
            parts.append(str(value))
    return " ".join(parts).strip().lower()


def is_manual_leg(row: Any, *, role: str | None = None) -> bool:
    """True = 明确是用户手动挂的止盈/止损腿，自动化不得触碰。"""
    if not isinstance(row, Mapping):
        return False
    r = str(role or "").lower()
    if r in ("sl", "tp"):
        flag = row.get(f"{r}Owned")
        if flag is not None:
            return not bool(flag)
    text = row_text(row)
    if any(tok in text for tok in OWNED_TEXT_TOKENS):
        return False
    if any(tok.strip() in MANUAL_TEXT_TOKENS for tok in text.split()):
        return True
    # 组合 OCO 行：任一腿显式标为手动就不再整行动
    if row.get("slOwned") is False or row.get("tpOwned") is False:
        return True
    return False


def is_manual_pending_order(row: Any) -> bool:
    """普通委托层面的手动保护单：止盈/止损/平仓类（reduceOnly）或 App 手动单，自动化不得撤。

    只减仓的普通限价单在本系统里只可能是用户手动挂的止盈/止损（系统自己的止盈止损
    走价格委托/保护腿，平仓走 IOC），因此一律不进入自动撤单清单。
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
    return False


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


def manual_leg_ids(rows: Iterable[Any]) -> set[str]:
    out: set[str] = set()
    for row in rows or []:
        if is_manual_leg(row):
            out.update(leg_ids(row))
    return out


def filter_manual_ids(ids: Iterable[Any], rows: Iterable[Any]) -> tuple[list[str], list[str]]:
    """把待撤/待改 id 拆成 (自动化可操作, 手动单跳过)。"""
    blocked = manual_leg_ids(rows)
    allowed: list[str] = []
    skipped: list[str] = []
    for raw in ids or []:
        for pid in (p.strip() for p in str(raw or "").split("|") if p.strip()):
            (skipped if pid in blocked else allowed).append(pid)
    return allowed, skipped
