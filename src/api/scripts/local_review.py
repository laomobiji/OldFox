#!/usr/bin/env python3
"""盘后复盘生成器（本机小模型版）。

用本机 Ollama 上的小模型（默认 qwen3.5-9b-q4，约 46 tok/s）把当日交易数据写成
中文复盘，产出一份 Markdown 报告和一份「记忆草稿」（人工复核后才可并入
data/structured_trading_memory.json，脚本绝不自动写入记忆库）。

设计约束（务必保持）：
* 只读 data/ 与 logs/，不修改任何交易状态；
* 事实包先由代码算好，模型只负责叙述，不允许它自己算数；
* 本机模型不可用时降级为「只出事实包」，绝不编造结论；
* 不输出行情预测与具体价位建议（模型侧提示词已约束）。

用法：
    python scripts/local_review.py                # 复盘今天（北京时间）
    python scripts/local_review.py --day 2026-12-26
    python scripts/local_review.py --dry          # 只打印事实包，不调模型
    python scripts/local_review.py --model qwen3.5-9b-q4 --base-url http://127.0.0.1:11434
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
LOGS_DIR = ROOT / "logs"
REPORTS_DIR = ROOT / "reports"

DEFAULT_MODEL = "qwen3.5-9b-q4"
DEFAULT_BASE_URL = "http://127.0.0.1:11434"
FACT_PACK_LIMIT = 5000  # 字符，约 2200 tokens，留在 4096 上下文内
MIN_DRAFT_SAMPLE = 5    # 少于 5 笔平仓不产出教训草稿：单笔样本学不出规律，只会写成同义反复
_BJ = timezone(timedelta(hours=8))

SYSTEM_PROMPT = """你是量化交易团队的复盘写作助手。规则：
1. 只能用输入里给出的数字和事实，禁止编造、禁止四舍五入估算新数字。
2. 禁止预测行情、禁止给出具体价位或下单建议。
3. 中文，结论先行，不写客套话。
输出严格的 Markdown，按以下四节，每节不超过 5 条：
## 一、当日战绩
## 二、赢在哪、亏在哪（引用出场原因与标的）
## 三、系统与流程问题
## 四、明日执行纪律（只写可执行约束，不写预测）
最后追加一节：
## 五、可复用教训草稿
用 ```json 代码块输出 3 条教训，每条格式：
{"category":"TACTICAL","rule_type":"risk|timing","rule_text":"【情境：…】＋【量化逻辑：…】→【操作边界：…】","sample_size":样本笔数}
样本笔数必须来自输入。数据不足就只输出 1~2 条，宁可少写。"""


def _read_json(path: Path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _as_float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _bj_day_of(text) -> str:
    """把 'YYYY-MM-DD HH:MM:SS' 归一为北京日期字符串；无法解析返回空串。"""
    raw = str(text or "").strip()
    if not raw:
        return ""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw[: len(fmt) + 2] if fmt != "%Y-%m-%d" else raw[:10], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return raw[:10]


def collect_facts(day: str) -> dict:
    """把当日原始数据压缩成结构化事实（全部由代码算，不经模型）。"""
    ledger = _read_json(DATA_DIR / "trading_ledger.json") or []
    if not isinstance(ledger, list):
        ledger = []
    closed = [
        t for t in ledger
        if isinstance(t, dict) and t.get("status") == "closed" and _bj_day_of(t.get("close_time")) == day
    ]

    pnls = [_as_float(t.get("pnl")) for t in closed]
    wins = [t for t in closed if _as_float(t.get("pnl")) > 0]
    losses = [t for t in closed if _as_float(t.get("pnl")) < 0]
    fees = sum(_as_float(t.get("fee")) for t in closed)

    by_exit: Counter = Counter()
    for t in closed:
        by_exit[str(t.get("exit_reason") or "未标注")] += 1

    by_inst: dict[str, dict] = defaultdict(lambda: {"n": 0, "w": 0, "pnl": 0.0})
    by_strategy: dict[str, dict] = defaultdict(lambda: {"n": 0, "w": 0, "pnl": 0.0})
    for t in closed:
        inst = str(t.get("inst") or t.get("name") or "OTHER")
        strategy = str(t.get("strategy") or "未标注")
        pnl = _as_float(t.get("pnl"))
        for bucket, key in ((by_inst, inst), (by_strategy, strategy)):
            bucket[key]["n"] += 1
            bucket[key]["pnl"] += pnl
            if pnl > 0:
                bucket[key]["w"] += 1

    def _top_rows(bucket: dict[str, dict], limit: int = 5) -> list[dict]:
        rows = [{"name": k, **v} for k, v in bucket.items()]
        rows.sort(key=lambda r: abs(r["pnl"]), reverse=True)
        return rows[:limit]

    decisions_raw = _read_json(DATA_DIR / "ai_brain_decisions.json") or {}
    actions: Counter = Counter()
    blocked = 0
    confidences: list[float] = []
    decisions_today: list[dict] = []
    if isinstance(decisions_raw, dict):
        for symbol, rec in decisions_raw.items():
            if not isinstance(rec, dict):
                continue
            if _bj_day_of(rec.get("time_str")) != day:
                continue
            decision = rec.get("decision") or {}
            action = str(decision.get("action") or "UNKNOWN")
            actions[action] += 1
            if decision.get("gate_blocked"):
                blocked += 1
            conf = decision.get("calibrated_confidence")
            if conf is not None:
                confidences.append(_as_float(conf))
            decisions_today.append({
                "symbol": symbol,
                "action": action,
                "confidence": conf,
                "reason": str(decision.get("summary_reason") or "")[:40],
                "council": str((rec.get("council") or {}).get("adopted_role") or ""),
            })

    dashboard = _read_json(DATA_DIR / "dashboard_last_good.json") or {}
    account = dashboard.get("account") or {}
    positions = dashboard.get("positions") or []
    pos_rows = []
    for p in positions[:6]:
        if not isinstance(p, dict):
            continue
        pos_rows.append({
            "inst": p.get("name") or str(p.get("instId") or "")[:8],
            "side": p.get("posSide") or p.get("side"),
            "upl": _as_float(p.get("upl")),
            "stop": p.get("displayStop") or p.get("exchangeSl"),
        })

    memory = _read_json(DATA_DIR / "structured_trading_memory.json") or {}
    lessons = [item for item in (memory.get("lessons") or []) if isinstance(item, dict) and item.get("enabled")]
    active_lessons = [_action_boundary(item.get("rule_text")) for item in lessons[:2]]
    active_lessons = [item for item in active_lessons if item]

    issue_log = LOGS_DIR / f"daily_system_issues_{day}.log"
    issue_head = ""
    if issue_log.is_file():
        try:
            text = issue_log.read_text(encoding="utf-8", errors="replace")
            issue_head = " | ".join(line.strip() for line in text.splitlines()[2:6] if line.strip())[:300]
        except OSError:
            issue_head = ""

    return {
        "day": day,
        "trades_total": len(closed),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(closed) * 100, 1) if closed else 0.0,
        "net_pnl": round(sum(pnls), 2),
        "fee": round(fees, 2),
        "by_exit": dict(by_exit.most_common(8)),
        "by_inst": _top_rows(by_inst),
        "by_strategy": _top_rows(by_strategy),
        "best": max(closed, key=lambda t: _as_float(t.get("pnl")), default=None),
        "worst": min(closed, key=lambda t: _as_float(t.get("pnl")), default=None),
        "actions": dict(actions),
        "gate_blocked": blocked,
        "avg_confidence": round(sum(confidences) / len(confidences), 1) if confidences else None,
        "decisions": decisions_today[:20],
        "account": {
            "total_eq": _as_float(account.get("total_eq")),
            "avail_eq": _as_float(account.get("avail_eq")),
            "margin_usage_pct": _as_float(account.get("margin_usage_pct")),
            "pos_upl_total": _as_float(account.get("pos_upl_total")),
            "env": account.get("environment"),
        },
        "positions": pos_rows,
        "active_lessons": active_lessons,
        "issue_head": issue_head,
    }


def _trade_line(trade, tag: str) -> str:
    if not isinstance(trade, dict):
        return ""
    return "{}{} {} 保证金 {:.2f}U 盈亏 {:+.2f}U ROI {:+.2f}% 出场：{} 持仓 {}".format(
        tag,
        trade.get("inst") or trade.get("name") or "?",
        trade.get("side") or "?",
        _as_float(trade.get("margin")),
        _as_float(trade.get("pnl")),
        _as_float(trade.get("roi_pct")),
        str(trade.get("exit_reason") or "未标注")[:16],
        trade.get("duration") or "-",
    )


def _action_boundary(rule_text: str, limit: int = 90) -> str:
    """从记忆规则里抽出【操作边界：…】这一段——复盘真正需要的可执行部分。"""
    text = str(rule_text or "")
    marker = "【操作边界："
    if marker in text:
        tail = text.split(marker, 1)[1]
        return tail.split("】", 1)[0].strip()[:limit]
    return text.strip()[:limit]


def build_fact_pack(facts: dict) -> str:
    """把事实压成喂给模型的紧凑中文文本（字符上限 FACT_PACK_LIMIT）。"""
    account = facts["account"]
    lines = [
        "【日期】{}（北京时间）".format(facts["day"]),
        "【账户】总净值 {:.2f}U，可用 {:.2f}U，保证金占用 {:.1f}%，在管浮盈 {:+.2f}U，环境 {}".format(
            account["total_eq"], account["avail_eq"], account["margin_usage_pct"],
            account["pos_upl_total"], account["env"] or "-"),
        "【当日平仓】{} 笔：{} 胜 {} 负，胜率 {:.1f}%，净盈亏 {:+.2f}U，手续费 {:.2f}U".format(
            facts["trades_total"], facts["wins"], facts["losses"],
            facts["win_rate"], facts["net_pnl"], facts["fee"]),
    ]
    if facts["by_exit"]:
        lines.append("【出场原因】" + "；".join("{} {} 笔".format(k, v) for k, v in facts["by_exit"].items()))
    if facts["by_inst"]:
        lines.append("【分标的】" + "；".join(
            "{} {:+.2f}U({}笔/{}胜)".format(r["name"], r["pnl"], r["n"], r["w"]) for r in facts["by_inst"]))
    if facts["by_strategy"]:
        lines.append("【分策略】" + "；".join(
            "{} {:+.2f}U({}笔/{}胜)".format(r["name"][:16], r["pnl"], r["n"], r["w"]) for r in facts["by_strategy"]))
    best, worst = facts.get("best"), facts.get("worst")
    if best is worst or (isinstance(best, dict) and isinstance(worst, dict) and best.get("id") == worst.get("id")):
        line = _trade_line(best, "【当日唯一平仓】")
        if line:
            lines.append(line)
    else:
        for tag, key in (("【最赚一笔】", "best"), ("【最亏一笔】", "worst")):
            line = _trade_line(facts.get(key), tag)
            if line:
                lines.append(line)
    if facts["actions"]:
        lines.append("【本轮决策】{}；风控拦截 {} 次；平均校准置信度 {}".format(
            "、".join("{} {}".format(k, v) for k, v in facts["actions"].items()),
            facts["gate_blocked"],
            facts["avg_confidence"] if facts["avg_confidence"] is not None else "-"))
    if facts["positions"]:
        lines.append("【当前持仓】" + "；".join(
            "{} {} 浮盈{:+.2f} 止损{}".format(p["inst"], p["side"], p["upl"], p["stop"] or "--") for p in facts["positions"]))
    if facts["active_lessons"]:
        lines.append("【生效中的纪律】" + "；".join(facts["active_lessons"]))
    if facts["issue_head"]:
        lines.append("【系统问题摘要】" + facts["issue_head"])
    pack = "\n".join(lines)
    if len(pack) > FACT_PACK_LIMIT:
        pack = pack[:FACT_PACK_LIMIT] + "\n（事实包已截断）"
    return pack


def call_local_llm(pack: str, model: str, base_url: str, timeout: float, num_predict: int) -> dict:
    """调用本机 Ollama 原生 /api/chat；think 关闭以避免思维链吃掉输出预算。"""
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": pack}],
        "stream": False,
        "think": False,
        "keep_alive": "20m",
        "options": {"num_ctx": 4096, "num_predict": num_predict, "temperature": 0.4, "top_p": 0.9},
    }
    url = base_url.rstrip("/") + "/api/chat"
    started = time.time()
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    for attempt in range(2):
        request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            message = data.get("message") or {}
            text = str(message.get("content") or "").strip()
            eval_count = int(data.get("eval_count") or 0)
            eval_ns = float(data.get("eval_duration") or 0) or 1.0
            return {
                "ok": bool(text),
                "text": text,
                "model": data.get("model") or model,
                "latency_s": round(time.time() - started, 1),
                "tokens": eval_count,
                "tok_per_s": round(eval_count / (eval_ns / 1e9), 1) if eval_count else 0.0,
            }
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            if attempt == 0 and "think" in detail:
                payload.pop("think", None)
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                continue
            return {"ok": False, "error": "HTTP {}: {}".format(exc.code, detail)}
        except Exception as exc:  # 网络/超时/解析失败都降级
            return {"ok": False, "error": "{}: {}".format(type(exc).__name__, exc)}
    return {"ok": False, "error": "unknown"}


def extract_lesson_drafts(text: str, sample_size: int) -> list[dict]:
    """从模型输出里抠出 ```json 代码块，解析成记忆草稿（失败返回空列表）。"""
    marker = "```json"
    if marker not in text:
        return []
    block = text.split(marker, 1)[1].split("```", 1)[0]
    try:
        parsed = json.loads(block)
    except Exception:
        return []
    items = parsed if isinstance(parsed, list) else [parsed]
    drafts = []
    for item in items:
        if not isinstance(item, dict):
            continue
        rule_text = str(item.get("rule_text") or "").strip()
        if len(rule_text) < 20:
            continue
        drafts.append({
            "category": str(item.get("category") or "TACTICAL"),
            "rule_type": str(item.get("rule_type") or "risk"),
            "rule_text": rule_text[:400],
            "sample_size": int(item.get("sample_size") or sample_size or 0),
            "source": "local_review",
            "status": "draft",
        })
    return drafts[:3]


def render_report(facts: dict, pack: str, llm: dict, drafts: list[dict]) -> str:
    head = [
        "# 盘后复盘 {}".format(facts["day"]),
        "",
        "- 生成时间：{}（北京时间）".format(datetime.now(_BJ).strftime("%Y-%m-%d %H:%M:%S")),
        "- 数据源：trading_ledger.json / ai_brain_decisions.json / dashboard_last_good.json / structured_trading_memory.json",
    ]
    if llm.get("ok"):
        head.append("- 生成模型：{}（本机 Ollama，{} tok，{} tok/s，耗时 {}s）".format(
            llm.get("model"), llm.get("tokens"), llm.get("tok_per_s"), llm.get("latency_s")))
    else:
        head.append("- 生成模型：本机模型不可用（{}），本报告仅含代码统计部分".format(llm.get("error", "unknown")))
    parts = ["\n".join(head), ""]

    if llm.get("ok"):
        body = llm["text"]
        if "```json" in body:
            body = body.split("```json", 1)[0].rstrip()
            # 模型自己写了个空的「教训草稿」标题，草稿正文由代码另起一节，这里去掉空壳。
            tail = body.splitlines()[-1] if body.splitlines() else ""
            if tail.startswith("##") and "教训" in tail:
                body = "\n".join(body.splitlines()[:-1]).rstrip()
        parts.append(body)
    else:
        parts.append("\n".join([
            "## 一、当日战绩",
            "- {} 笔平仓：{} 胜 {} 负，胜率 {:.1f}%，净盈亏 {:+.2f}U（手续费 {:.2f}U）".format(
                facts["trades_total"], facts["wins"], facts["losses"],
                facts["win_rate"], facts["net_pnl"], facts["fee"]),
        ]))

    parts.append("\n<details><summary>原始事实包（代码统计，未经模型加工）</summary>\n\n```\n{}\n```\n</details>".format(pack))

    if facts["trades_total"] < MIN_DRAFT_SAMPLE:
        parts.append("\n> 当日平仓 {} 笔（< {} 笔），按项目纪律不产出教训草稿——单笔样本只会写成同义反复。".format(
            facts["trades_total"], MIN_DRAFT_SAMPLE))
    elif drafts:
        parts.append("\n## 附：记忆草稿（需人工复核后才可并入记忆库）\n")
        for idx, draft in enumerate(drafts, 1):
            parts.append("{}. [{} / {}] {}".format(idx, draft["category"], draft["rule_type"], draft["rule_text"]))
    return "\n".join(parts) + "\n"


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="盘后复盘（本机小模型）")
    parser.add_argument("--day", default=datetime.now(_BJ).strftime("%Y-%m-%d"), help="复盘日期，默认今天（北京时间）")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--num-predict", type=int, default=1200)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--dry", action="store_true", help="只打印事实包，不调用模型")
    parser.add_argument("--no-write", action="store_true", help="只打印，不落盘")
    args = parser.parse_args(argv)

    facts = collect_facts(args.day)
    pack = build_fact_pack(facts)
    print("事实包 {} 字符，约 {} tokens".format(len(pack), len(pack) // 2.2))
    if args.dry:
        print("-" * 60)
        print(pack)
        return 0

    llm = call_local_llm(pack, args.model, args.base_url, args.timeout, args.num_predict)
    drafts: list[dict] = []
    if llm.get("ok"):
        if facts["trades_total"] >= MIN_DRAFT_SAMPLE:
            drafts = extract_lesson_drafts(llm["text"], facts["trades_total"])
        else:
            print("当日平仓 {} 笔 < {}，跳过教训草稿".format(facts["trades_total"], MIN_DRAFT_SAMPLE))
        print("模型输出完成：{} tok @ {} tok/s（{}s）".format(llm["tokens"], llm["tok_per_s"], llm["latency_s"]))
    else:
        print("⚠️ 本机模型不可用：{}（已降级为纯统计报告）".format(llm.get("error")))

    report = render_report(facts, pack, llm, drafts)
    if args.no_write:
        print(report)
        return 0

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / "daily_review_{}.md".format(args.day)
    report_path.write_text(report, encoding="utf-8")
    print("报告已写入：{}".format(report_path))

    if drafts:
        draft_path = DATA_DIR / "local_review_memory_draft.json"
        payload = {
            "day": args.day,
            "generated_at": datetime.now(_BJ).strftime("%Y-%m-%d %H:%M:%S"),
            "model": llm.get("model"),
            "note": "本机小模型生成的记忆草稿，必须人工复核后才能并入 structured_trading_memory.json",
            "drafts": drafts,
        }
        draft_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print("记忆草稿已写入：{}（{} 条）".format(draft_path, len(drafts)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
