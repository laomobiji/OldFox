"""降级守卫（local_guard）：主模型不可用时，用本机小模型只做一件事——「能不能开新仓」。

为什么存在：交易主脑单次 prompt 约 1.6 万 tokens，本机小模型（9B / 4K 上下文）
吃不下完整上下文；硬塞会把风控约束截掉，比不判断更危险。所以这里不复现主脑，
只喂一份**压到 1500 tokens 以内**的硬事实，要求它输出一个 JSON 裁决。

三条不可动摇的护栏：
1. 代码算硬规则，模型只做补充判断；硬规则命中直接 BLOCK，不给模型翻案机会。
2. 任何异常（模型不可用 / 输出不可解析 / 越界值）一律 BLOCK —— 降级路径必须 fail-safe。
3. 只允许 HOLD / REDUCE / BLOCK 三种动作，禁止输出价格、数量、杠杆。

用法：
    python -m astra_backend.local_guard --selftest
    python -m astra_backend.local_guard --selftest --risk-json data/risk_snapshot.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

DEFAULT_MODEL = "qwen3.5-9b-q4"
DEFAULT_BASE_URL = "http://127.0.0.1:11434"
ALLOWED_ACTIONS = ("HOLD", "REDUCE", "BLOCK")
_BJ = timezone(timedelta(hours=8))

# 保守占位值。上线前必须与 astra_backend.risk_config 的实际红线对齐。
DEFAULT_LIMITS: Dict[str, Any] = {
    "max_margin_usage_pct": 60.0,   # 保证金占用上限
    "max_positions": 6,             # 同时在管仓位数上限
    "min_avail_eq_usdt": 5.0,       # 可用保证金下限
    "max_daily_loss_usdt": 20.0,    # 当日净亏容忍上限
}

GUARD_SYSTEM_PROMPT = """你是交易风控的降级判官。只判断一件事：现在能不能按计划开新的仓位。
只能输出一个 JSON 对象，不要任何解释文字、不要 markdown：
{"action":"HOLD|REDUCE|BLOCK","confidence":0-100,"reason":"不超过40字"}
判定口径：
- HOLD：没有触碰红线，允许按原计划执行；
- REDUCE：触碰软性约束（占用偏高、连亏、持仓偏多），只允许减仓或降低仓位乘数，禁止加仓；
- BLOCK：触碰任何硬红线，或数据缺失、你无法确认，禁止开新仓。
铁律：任何数字异常或信息缺失，一律 BLOCK。禁止输出价格、数量、杠杆、方向建议。"""


def _read_json(path: Path) -> Optional[Any]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _num(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _fallback(reason: str, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """fail-safe：任何不确定都判 BLOCK。"""
    result = {
        "action": "BLOCK",
        "confidence": 0,
        "reason": reason[:60],
        "degraded": True,
        "hard_rule": None,
        "soft_rule": None,
        "model": None,
        "latency_s": 0.0,
        "raw": None,
    }
    if extra:
        result.update(extra)
    return result


def build_pack(dashboard: Dict[str, Any], limits: Optional[Dict[str, Any]] = None,
               recent: Optional[list] = None) -> Dict[str, Any]:
    """从 dashboard 快照抽硬事实（总量控制在 1500 tokens 内）。"""
    limits = {**DEFAULT_LIMITS, **(limits or {})}
    account = dashboard.get("account") or {}
    positions = [p for p in (dashboard.get("positions") or []) if isinstance(p, dict)]
    today_stats = dashboard.get("today_stats") or {}

    pos_rows = []
    for pos in positions[:6]:
        pos_rows.append({
            "inst": pos.get("name") or str(pos.get("instId") or "")[:8],
            "side": pos.get("posSide") or pos.get("side"),
            "upl": round(_num(pos.get("upl")), 2),
            "stop": pos.get("displayStop") or pos.get("exchangeSl") or "--",
            "protected": bool(pos.get("protectionStatus") == "fully_protected"),
        })

    return {
        "snapshot_at": str(dashboard.get("date") or dashboard.get("timestamp") or "-"),
        "env": account.get("environment") or dashboard.get("environment") or "-",
        "account": {
            "total_eq": round(_num(account.get("total_eq")), 2),
            "avail_eq": round(_num(account.get("avail_eq")), 2),
            "margin_usage_pct": round(_num(account.get("margin_usage_pct")), 1),
            "pos_upl_total": round(_num(account.get("pos_upl_total")), 2),
        },
        "today": {
            "net_pnl": round(_num(today_stats.get("net_pnl")), 2),
            "trades": int(_num(today_stats.get("trades") or today_stats.get("total_trades"), 0)),
        },
        "positions": pos_rows,
        "positions_count": len(positions),
        "unprotected_positions": [p["inst"] for p in pos_rows if not p["protected"]],
        "recent_results": recent or [],
        "limits": limits,
    }


def check_hard_rules(pack: Dict[str, Any]) -> Optional[str]:
    """代码级硬规则；命中即 BLOCK，模型无权推翻。返回 None 表示未触碰。"""
    limits = pack.get("limits") or {}
    account = pack.get("account") or {}
    if account.get("total_eq", 0.0) <= 0:
        return "账户净值为 0 或不可读"
    if account.get("margin_usage_pct", 0.0) > _num(limits.get("max_margin_usage_pct"), 60.0):
        return "保证金占用 {:.1f}% 超过上限 {:.0f}%".format(
            account.get("margin_usage_pct", 0.0), _num(limits.get("max_margin_usage_pct"), 60.0))
    if pack.get("positions_count", 0) >= int(_num(limits.get("max_positions"), 6)):
        return "在管仓位 {} 笔已达上限 {}".format(pack.get("positions_count", 0), int(_num(limits.get("max_positions"), 6)))
    if account.get("avail_eq", 0.0) < _num(limits.get("min_avail_eq_usdt"), 5.0):
        return "可用保证金 {:.2f}U 低于下限".format(account.get("avail_eq", 0.0))
    if pack.get("today", {}).get("net_pnl", 0.0) < -_num(limits.get("max_daily_loss_usdt"), 20.0):
        return "当日净亏 {:.2f}U 触发熔断".format(pack["today"]["net_pnl"])
    return None


def check_soft_rules(pack: Dict[str, Any]) -> Optional[str]:
    """软规则：不阻止判断，但把 HOLD 压成 REDUCE（只许减仓、不许加仓）。"""
    account = pack.get("account") or {}
    limits = pack.get("limits") or {}
    if pack.get("unprotected_positions"):
        return "仓位缺少交易所侧保护：{}".format(",".join(pack["unprotected_positions"][:3]))
    soft_cap = _num(limits.get("max_margin_usage_pct"), 60.0) * 0.7
    if account.get("margin_usage_pct", 0.0) > soft_cap:
        return "保证金占用 {:.1f}% 已超舒适区 {:.0f}%".format(account.get("margin_usage_pct", 0.0), soft_cap)
    if pack.get("today", {}).get("net_pnl", 0.0) < 0:
        return "当日净亏 {:.2f}U".format(pack["today"]["net_pnl"])
    return None


def pack_to_text(pack: Dict[str, Any]) -> str:
    account = pack["account"]
    lines = [
        "【账户】净值 {:.2f}U，可用 {:.2f}U，保证金占用 {:.1f}%，在管浮盈 {:+.2f}U，环境 {}".format(
            account["total_eq"], account["avail_eq"], account["margin_usage_pct"],
            account["pos_upl_total"], pack["env"]),
        "【今日】净盈亏 {:+.2f}U，平仓 {} 笔".format(pack["today"]["net_pnl"], pack["today"]["trades"]),
        "【持仓】{} 笔".format(pack["positions_count"]),
    ]
    for pos in pack["positions"]:
        lines.append("  - {} {} 浮盈{:+.2f} 止损{} 保护{}".format(
            pos["inst"], pos["side"], pos["upl"], pos["stop"], "完整" if pos["protected"] else "缺失"))
    if pack.get("recent_results"):
        lines.append("【最近结果】" + "；".join(str(r)[:30] for r in pack["recent_results"][:5]))
    limits = pack["limits"]
    lines.append("【红线】占用上限 {:.0f}%，在管上限 {} 笔，可用下限 {:.0f}U，当日亏损上限 {:.0f}U".format(
        _num(limits.get("max_margin_usage_pct")), int(_num(limits.get("max_positions"))),
        _num(limits.get("min_avail_eq_usdt")), _num(limits.get("max_daily_loss_usdt"))))
    return "\n".join(lines)


def is_available(base_url: str = DEFAULT_BASE_URL, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(base_url.rstrip("/") + "/api/tags", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _parse_verdict(text: str) -> Optional[Dict[str, Any]]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1] if "```" in raw[3:] else raw.strip("`")
        raw = raw.lstrip("json").strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(raw[start:end + 1])
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    action = str(data.get("action") or "").upper().strip()
    if action not in ALLOWED_ACTIONS:
        return None
    try:
        confidence = int(float(data.get("confidence", 0)))
    except (TypeError, ValueError):
        confidence = 0
    reason = str(data.get("reason") or "").strip()[:60]
    return {"action": action, "confidence": max(0, min(100, confidence)), "reason": reason}


def evaluate(pack: Dict[str, Any], model: str = DEFAULT_MODEL, base_url: str = DEFAULT_BASE_URL,
             timeout: float = 30.0, num_predict: int = 200) -> Dict[str, Any]:
    """返回裁决。任何异常路径都返回 BLOCK。"""
    hard = check_hard_rules(pack)
    if hard:
        return _fallback(hard, {"hard_rule": hard})

    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": GUARD_SYSTEM_PROMPT},
            {"role": "user", "content": pack_to_text(pack)},
        ],
        "stream": False,
        "think": False,
        "keep_alive": "20m",
        "options": {"num_ctx": 2048, "num_predict": num_predict, "temperature": 0.1, "top_p": 0.8},
    }, ensure_ascii=False).encode("utf-8")

    started = time.time()
    request = urllib.request.Request(
        base_url.rstrip("/") + "/api/chat", data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return _fallback("local_guard HTTP {}".format(exc.code), {"latency_s": round(time.time() - started, 1)})
    except Exception as exc:
        return _fallback("local_guard 调用失败 {}".format(type(exc).__name__),
                         {"latency_s": round(time.time() - started, 1)})

    text = str((data.get("message") or {}).get("content") or "")
    verdict = _parse_verdict(text)
    latency = round(time.time() - started, 1)
    if not verdict:
        return _fallback("local_guard 输出不可解析", {"latency_s": latency, "raw": text[:200]})

    soft = check_soft_rules(pack)
    if verdict["action"] == "HOLD":
        if soft:
            verdict["action"] = "REDUCE"
            verdict["reason"] = ("软约束：" + soft)[:60]
        elif verdict["confidence"] < 50:
            # 低置信度不放行：模型自己都不确定，就别开新仓。
            verdict["action"] = "REDUCE"
            verdict["reason"] = ("置信度不足：" + verdict["reason"])[:60]

    return {
        "action": verdict["action"],
        "confidence": verdict["confidence"],
        "reason": verdict["reason"],
        "degraded": True,
        "hard_rule": None,
        "soft_rule": soft,
        "model": data.get("model") or model,
        "latency_s": latency,
        "raw": None,
    }


def guard_from_dashboard(path: Optional[Path] = None, **kwargs) -> Dict[str, Any]:
    dashboard = _read_json(path or (DATA_DIR / "dashboard_last_good.json"))
    if not isinstance(dashboard, dict):
        return _fallback("dashboard 快照不可读")
    return evaluate(build_pack(dashboard), **kwargs)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="降级守卫自检")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--dashboard", default=str(DATA_DIR / "dashboard_last_good.json"))
    args = parser.parse_args(argv)

    dashboard = _read_json(Path(args.dashboard))
    if not isinstance(dashboard, dict):
        print("dashboard 快照不可读：" + args.dashboard)
        return 1

    pack = build_pack(dashboard)
    print("=== 事实包（{} 字符）===".format(len(pack_to_text(pack))))
    print(pack_to_text(pack))
    print("=== Ollama 可用：{} ===".format(is_available(args.base_url)))
    verdict = evaluate(pack, model=args.model, base_url=args.base_url)
    print("=== 裁决 ===")
    print(json.dumps(verdict, ensure_ascii=False, indent=2))
    print("生成于 " + datetime.now(_BJ).strftime("%Y-%m-%d %H:%M:%S"))
    return 0 if verdict["action"] in ALLOWED_ACTIONS else 1


if __name__ == "__main__":
    sys.exit(main())
