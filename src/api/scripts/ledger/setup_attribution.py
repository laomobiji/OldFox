"""按 setup（`strategy_tag`）× 市场体制核算真实战绩——分层归因的最低可用层。

为什么单独一个模块，而不是直接读 `position_lifecycle`：
`astra_trace` 的 `entry_setup_type` 长期为空（2026-12 之前建仓一律不写），且
`net_pnl` / `open_fee` 在该表实测只有 5/51 行有值，按它算胜率等于把"没记录"
当成"亏了"。真正同时具备 `strategy_tag + net_pnl + mfe_r/mae_r` 的数据在
`trading_ledger.json` 经 `scripts/ledger/evidence_join.py` 关联证据之后。

本模块只做纯计算（零 I/O），入参就是已关联好的平仓行，便于测试与复用。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

__all__ = [
    "MIN_SAMPLE",
    "UNTAGGED",
    "classify_trade",
    "analyze_setup_performance",
    "render_setup_brief",
]

#: 单个 setup 可下结论的最低平仓样本量。分层后单格样本极薄，低于此值只报数不判断。
MIN_SAMPLE = 20

#: 无 setup 标签的历史行归入此桶（而不是丢掉：丢掉会让"覆盖率"看起来比实际高）。
UNTAGGED = "untagged"

#: setup → 中文名（报告与提示词共用一份，避免措辞漂移）。
SETUP_LABELS = {
    "🌊 顺势回踩": "顺势回踩",
    "⚡ 阻力抛压": "阻力抛压",
    "🚀 动量突破": "动量突破",
    "🌪️ 破位追空": "破位追空",
    "💎 极值回归": "极值回归",
    "🛡️ 冲高反转": "冲高反转",
    "ai_discretionary": "AI 自主决策",
    UNTAGGED: "无标签",
}


def _num(value) -> Optional[float]:
    """数值化；bool / 字符串 / 非有限值一律 None（`float(True)==1.0` 会伪装成盈亏）。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def _avg(values) -> Optional[float]:
    clean = [v for v in values if v is not None]
    return round(sum(clean) / len(clean), 4) if clean else None


def classify_trade(row) -> Optional[Dict[str, Any]]:
    """把一条平仓行折成 setup 归因样本；没有 `net_pnl` 的行返回 `None`。

    `net_pnl` 是硬门槛：没有它就只能谈过程（MFE/MAE），谈不了赚钱与否，
    混进来会把分母撑大、胜率稀释。
    """
    if not isinstance(row, dict):
        return None
    if str(row.get("status") or "closed").strip().lower() not in ("closed", ""):
        return None
    pnl = _num(row.get("net_pnl"))
    if pnl is None:
        return None
    tag = str(row.get("strategy_tag") or "").strip() or UNTAGGED
    return {
        "setup": tag,
        "setup_label": SETUP_LABELS.get(tag, tag),
        "regime": str(row.get("market_regime") or "").strip().upper() or "UNKNOWN",
        "inst": str(row.get("inst") or ""),
        "side": str(row.get("side") or ""),
        "net_pnl": pnl,
        "fee": _num(row.get("fee")),
        "funding_fee": _num(row.get("funding_fee")),
        "mfe_r": _num(row.get("mfe_r")),
        "mae_r": _num(row.get("mae_r")),
        "exit_cause": str(row.get("exit_cause") or row.get("exit_reason") or "").strip(),
        "duration": str(row.get("duration") or ""),
    }


def _stats(samples: List[Dict[str, Any]], min_sample: int) -> Dict[str, Any]:
    pnls = [s["net_pnl"] for s in samples]
    wins = sum(1 for p in pnls if p > 0)
    gp = sum(p for p in pnls if p > 0)
    gl = sum(-p for p in pnls if p <= 0)
    return {
        "n": len(samples),
        "wins": wins,
        "win_rate_pct": round(wins / len(pnls) * 100.0, 1) if pnls else None,
        "net_pnl": round(sum(pnls), 2),
        "gross_profit": round(gp, 2),
        "gross_loss": round(gl, 2),
        "profit_factor": round(gp / gl, 2) if gl > 0 else None,
        "avg_pnl": round(sum(pnls) / len(pnls), 2) if pnls else None,
        "avg_win": round(gp / wins, 2) if wins else None,
        "avg_loss": round(-gl / (len(pnls) - wins), 2) if len(pnls) > wins else None,
        "avg_mfe_r": _avg([s["mfe_r"] for s in samples]),
        "avg_mae_r": _avg([s["mae_r"] for s in samples]),
        "r_sample": sum(1 for s in samples if s["mfe_r"] is not None),
        "conclusive": len(pnls) >= min_sample,
    }


def analyze_setup_performance(*, trades, min_sample: int = MIN_SAMPLE) -> Dict[str, Any]:
    """按 setup 与 setup×体制 两个维度核算战绩（纯函数）。

    返回里的 `insufficient` 是**诚实披露清单**：哪些格子样本不够、覆盖率多低，
    都写进去 —— 分层统计最容易犯的错是拿 2 笔样本的胜率去改实盘开关。
    """
    rows = [t for t in trades or () if isinstance(t, dict)] if isinstance(trades, (list, tuple)) else []
    samples = [s for s in (classify_trade(r) for r in rows) if s]
    insufficient: List[str] = []
    result: Dict[str, Any] = {
        "closed_rows": len(rows),
        "samples": len(samples),
        "tagged": sum(1 for s in samples if s["setup"] != UNTAGGED),
        "min_sample": min_sample,
        "overall": _stats(samples, min_sample) if samples else None,
        "by_setup": [],
        "by_setup_regime": [],
        "insufficient": insufficient,
    }
    if not samples:
        insufficient.append("没有任何带 net_pnl 的平仓行：setup 归因不可评估")
        return result

    untagged = sum(1 for s in samples if s["setup"] == UNTAGGED)
    if untagged:
        share = untagged / len(samples) * 100.0
        insufficient.append(
            f"{untagged} 行（{share:.0f}%）没有 setup 标签：这些是埋点修复前的历史单，"
            "其战绩只能进「无标签」桶，不能算到任何 setup 头上")

    groups: Dict[str, List[Dict[str, Any]]] = {}
    for s in samples:
        groups.setdefault(s["setup"], []).append(s)
    by_setup = []
    for tag, group in groups.items():
        stats = _stats(group, min_sample)
        stats["setup"] = tag
        stats["setup_label"] = SETUP_LABELS.get(tag, tag)
        by_setup.append(stats)
    by_setup.sort(key=lambda x: x["net_pnl"])
    result["by_setup"] = by_setup

    thin = [b["setup_label"] for b in by_setup
            if not b["conclusive"] and b["setup"] != UNTAGGED]
    if thin:
        insufficient.append(
            f"以下 setup 样本 < {min_sample}，胜率/盈亏因子不可据以断言：{'、'.join(thin)}")

    # setup × 体制：回答"某个 setup 是不是只在特定体制里才成立"
    cross: Dict[tuple, List[Dict[str, Any]]] = {}
    for s in samples:
        if s["setup"] == UNTAGGED:
            continue
        cross.setdefault((s["setup"], s["regime"]), []).append(s)
    grid = []
    for (tag, regime), group in cross.items():
        stats = _stats(group, min_sample)
        stats["setup"], stats["setup_label"], stats["regime"] = tag, SETUP_LABELS.get(tag, tag), regime
        grid.append(stats)
    grid.sort(key=lambda x: (x["setup_label"], -x["n"]))
    result["by_setup_regime"] = grid
    sparse = [f"{g['setup_label']}@{g['regime']}" for g in grid if not g["conclusive"]]
    if sparse:
        insufficient.append(
            f"setup×体制 交叉格子样本 < {min_sample}（{len(sparse)} 格）：只能看方向，不能据此定闸门")
    return result


def render_setup_brief(analysis) -> str:
    """折成给模型看的短文本；样本不足时明说不足，不写"表现良好"。"""
    data = analysis if isinstance(analysis, dict) else {}
    if not data.get("samples"):
        return "【Setup 归因】暂不可评估：没有带净盈亏的平仓样本。"
    lines = [f"【Setup 归因】{data['samples']} 笔平仓（带标签 {data.get('tagged', 0)} 笔）"]
    for b in data.get("by_setup") or []:
        flag = "" if b["conclusive"] else f"（样本<{data['min_sample']}，仅报数）"
        pf = "--" if b["profit_factor"] is None else f"{b['profit_factor']:.2f}"
        lines.append(
            f"- {b['setup_label']}: {b['n']}笔 胜率{b['win_rate_pct']}% PF{pf} "
            f"净{b['net_pnl']:+.2f}U 平均MFE {b['avg_mfe_r']}R / MAE {b['avg_mae_r']}R{flag}")
    if data.get("insufficient"):
        lines.append("- ⚠️ 不可据以断言：" + "；".join(data["insufficient"]))
    return "\n".join(lines)
