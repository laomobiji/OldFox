"""把历史平仓证据里的 `strategy_tag` 回填进 `position_lifecycle.entry_setup_type`。

背景（2026-12 排查）：`position_exit.py` 建仓时只取 `dual_engine_setup` 与命题卡
`setup_type` 写 `entry_setup_type`，而这两处实测全为空 ⇒ `position_lifecycle` 该列
100% 为 `NULL` ⇒ `astra_backend/agent/tools_trace.py` 的 `by_setup` 归因全部塌进
`legacy`，按 setup 分层统计形同不存在。

证据侧（`closed_trade_evidence.json`）一直带着真实 `strategy_tag`，且 51 行全部能按
`position_uid` 精确对上生命周期表，故可无损回填。本脚本只写 `entry_setup_type IS NULL`
的行：**绝不覆盖已存在的标签**（宁可留旧值，也不让回填改写事实），可重复执行。

用法：
    python -m scripts.ledger.backfill_setup_type --dry-run
    python -m scripts.ledger.backfill_setup_type
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

API_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = API_ROOT / "data" / "astra_trace.db"
DEFAULT_EVIDENCE = API_ROOT / "data" / "closed_trade_evidence.json"

#: 证据里标签为空时写入的占位（区分"有仓但没标签"与"历史无记录"）。
UNKNOWN_SETUP = "unknown"


def collect_labels(evidence_rows) -> Dict[str, str]:
    """从证据行里取 `position_uid -> setup 标签`（纯函数）。

    只认 `position_uid` 精确匹配；缺 uid 的行直接跳过 —— 拿 `inst + 时间容差`
    猜标签会把两笔相邻开仓的 setup 焊错，回填错误比留空更糟。
    """
    labels: Dict[str, str] = {}
    for row in evidence_rows or ():
        if not isinstance(row, dict):
            continue
        uid = str(row.get("position_uid") or "").strip()
        if not uid:
            continue
        tag = str(row.get("strategy_tag") or "").strip()
        labels[uid] = tag or UNKNOWN_SETUP
    return labels


def backfill(
    labels: Dict[str, str],
    *,
    db_path: Path = DEFAULT_DB,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """把标签写进生命周期表，返回统计（`dry_run` 只读不写）。"""
    if not Path(db_path).is_file():
        raise FileNotFoundError(f"trace 库不存在：{db_path}")
    mode = "ro" if dry_run else "rw"
    con = sqlite3.connect(f"file:{db_path}?mode={mode}", uri=True)
    stats = {"candidates": len(labels), "updated": 0, "skipped_existing": 0,
             "missing_uid": 0, "by_label": {}}
    try:
        for uid, label in sorted(labels.items()):
            row = con.execute(
                "SELECT entry_setup_type FROM position_lifecycle WHERE position_uid = ?", (uid,)
            ).fetchone()
            if row is None:
                stats["missing_uid"] += 1
                continue
            if row[0]:
                # 已有标签（含此前埋点修好后写入的）一律不动
                stats["skipped_existing"] += 1
                continue
            stats["updated"] += 1
            stats["by_label"][label] = stats["by_label"].get(label, 0) + 1
            if not dry_run:
                con.execute(
                    "UPDATE position_lifecycle SET entry_setup_type = ? "
                    "WHERE position_uid = ? AND (entry_setup_type IS NULL OR entry_setup_type = '')",
                    (label, uid),
                )
        if not dry_run:
            con.commit()
    finally:
        con.close()
    return stats


def _load_evidence(path: Path) -> List[Dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="回填 position_lifecycle.entry_setup_type")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--evidence", default=str(DEFAULT_EVIDENCE))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    labels = collect_labels(_load_evidence(Path(args.evidence)))
    stats = backfill(labels, db_path=Path(args.db), dry_run=args.dry_run)
    verb = "可回填" if args.dry_run else "已回填"
    print(f"证据标签 {stats['candidates']} 条：{verb} {stats['updated']} 行，"
          f"跳过已有标签 {stats['skipped_existing']} 行，库里无此仓 {stats['missing_uid']} 行")
    for label, n in sorted(stats["by_label"].items(), key=lambda kv: -kv[1]):
        print(f"  {label or '(空)'}: {n}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
