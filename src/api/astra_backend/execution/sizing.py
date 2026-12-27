"""Position sizing, risk budgeting, and margin constraints."""
from __future__ import annotations
import math
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from scripts import risk_constants as rc
from scripts.risk_constants import (
    # 这两条 min 口径曾在本文件与 ai_factor_trader 各存一份拷贝，
    # 而提示词构建器根本没做 min()（模型看到 1496.82U/日亏 −249.47U，引擎实际 600U/−150U）。
    # 现统一从 risk_constants 复用同一函数对象，任何改动全链路同步。
    effective_daily_loss_limit,
    effective_single_asset_margin,
)


def format_decimal_plain(value: Any, *, places: Optional[int] = None) -> str:
    """把价格/张数/触发价格式化成**纯十进制**字符串，永不输出科学计数法。

    交易所只认 `0.0000123`，而 Python 的 `str(1.23e-05)` 给出 `'1.23e-05'`，
    `str(Decimal('1.23E-5'))` 同样带 E——小币种（PEPE/SHIB 这类）下单会直接
    被 Gate/OKX 判参数非法。所有对外价格字段必须走这里。
    """
    if value is None:
        raise ValueError("format_decimal_plain: value is None")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise ValueError("format_decimal_plain: empty string")
        try:
            dec = Decimal(raw)
        except InvalidOperation as exc:
            raise ValueError(f"format_decimal_plain: not a number: {value!r}") from exc
    else:
        num = float(value)
        if not math.isfinite(num):
            raise ValueError(f"format_decimal_plain: non-finite: {value!r}")
        # repr 是最短往返表示，避免 0.1 被展开成 0.1000000000000000055
        dec = Decimal(repr(num))
    if not dec.is_finite():
        raise ValueError(f"format_decimal_plain: non-finite: {value!r}")
    if places is not None:
        dec = dec.quantize(Decimal(1).scaleb(-int(places)))
    text = format(dec, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("", "-", "-0", "0E-0"):
        text = "0"
    return text


def effective_risk_per_trade(pool_risk_usd: float = 0.0, usdt_available: Optional[float] = None) -> float:
    """单笔基准风险额 = min(绝对封顶, 可用余额 × 比例)；0=不设绝对硬顶，纯按比例。"""
    ratio_cap = max(round(float(usdt_available or 0.0) * rc.RISK_PER_TRADE_EQUITY_RATIO, 4), 0.05) if (usdt_available and usdt_available > 0) else 0.0
    caps = [c for c in (float(pool_risk_usd or 0.0), float(getattr(rc, "MAX_RISK_PER_TRADE_USDT", 0.0) or 0.0)) if c > 0]
    if ratio_cap > 0:
        return round(min(min(caps), ratio_cap), 4) if caps else ratio_cap
    return min(caps) if caps else 0.0


def quantize_size(raw_sz: float, min_sz: float) -> float:
    """按交易所最小下单步长(minSz)向下量化张数。低于最小步长返回 0.0。"""
    step = float(min_sz or 0) or 1.0
    try:
        raw = float(raw_sz or 0.0)
    except (TypeError, ValueError):
        return 0.0
    if raw <= 0:
        return 0.0
    return round(math.floor(raw / step + 1e-9) * step, 10)


def max_size_within_margin(usdt_available: float, leverage: float, price: float, ct_val: float, min_sz: float) -> float:
    """可用余额硬顶：单笔保证金不得超过可用余额的 MAX_MARGIN_EQUITY_RATIO，超出部分直接砍掉。"""
    if not usdt_available or usdt_available <= 0 or price <= 0 or ct_val <= 0:
        return float("inf")
    max_margin = float(usdt_available) * rc.MAX_MARGIN_EQUITY_RATIO
    raw = (max_margin * max(1.0, float(leverage or 1.0))) / (float(price) * float(ct_val))
    return quantize_size(raw, min_sz)
