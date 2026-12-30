"""台账合并去重（`scripts/ledger/` 部件，从 `sync_full_ledger.py` 纯计算段搬出）。

`build_lifecycle_ledger()` 里"聚合去重合并"那 19 行 —— 见函数 docstring。
**零注入面**：不读任何模块级名字（无 `patch.object` 接缝风险），
所有输入都是显式入参，是 `ledger/` 包约定里最干净的一类。
"""

from __future__ import annotations


def merge_lifecycle_trades(*,
        old_trades,
        trades_lifecycle):
    """把旧台账与本轮新成交**合并去重**（纯计算，无 IO）。

    合并顺序与原实现一致：旧台账 → （D8 迁移清理）→ 本轮生命周期，
    后来的同 id 覆盖先前的。

    ## D8 迁移去重（原注释照录）

    去重键由 `u_ts` 换为 `posId` 后首跑，同一笔持仓的新旧行 id 不同会并存双计。
    对 okx 历史行按 `(venue, inst, open_time, close_time)` 稳定签名撞键 ——
    旧键行让位于本轮再生成的新键行；**窗口外无法再生的旧行一律不动**（防迁移误删）。
    这条"不动"是安全边界，行为例专门钉它。

    段体 **AST 逐字**（对拍门 `tests/extraction/test_ledger_merge_extraction.py`）。
    """
    trades_map = {}
    for t in old_trades:
        if t.get("id"):
            trades_map[t["id"]] = t

    # 对 OKX 历史行按 (venue, inst, open_time, close_time) 签名去重：用新主键行覆盖旧主键行，保留窗口外历史记录
    def _sig(t):
        return (str(t.get("venue") or ""), str(t.get("inst") or ""),
                str(t.get("open_time") or ""), str(t.get("close_time") or ""))
    _new_sigs = {_sig(t) for t in trades_lifecycle}
    for _oid in [k for k, v in trades_map.items()
                 if str(k).startswith("pos_hist_") and isinstance(v, dict) and _sig(v) in _new_sigs]:
        trades_map.pop(_oid)

    # 开仓时间口径修复后（Gate 改用 first_open_time），同一笔平仓的新行 open_time 与旧行不同，
    # 上面的整键签名撞不上。再按「平仓时刻 + 标的 + 方向 + 平仓价」兜底认同一笔，
    # 让带真实持仓时长的新行覆盖旧的 0 分钟行，避免台账双计。
    def _close_sig(t):
        return (str(t.get("venue") or ""), str(t.get("inst") or ""),
                str(t.get("close_time") or ""), str(t.get("side") or ""),
                str(t.get("close_px") or ""))
    _new_close_sigs = {_close_sig(t) for t in trades_lifecycle}
    for _oid in [k for k, v in trades_map.items()
                 if str(k).startswith("pos_hist_") and isinstance(v, dict)
                 and _close_sig(v) in _new_close_sigs]:
        trades_map.pop(_oid)

    for t in trades_lifecycle:
        if t.get("id"):
            trades_map[t["id"]] = t

    # 子账户 copy_trader 生成的平仓行（holding_gate_* / copy_gate_* / copy_trade 标记）与交易所
    # 历史行指向同一笔时，让位给权威历史行，并把跟单标签（策略/离场原因）带到新行，避免双计。
    _new_hist = [t for t in trades_lifecycle
                 if isinstance(t, dict) and str(t.get("id") or "").startswith("pos_hist_")]
    if _new_hist:
        import datetime as _dt

        def _is_copy_row(row):
            tid = str(row.get("id") or "")
            if tid.startswith("pos_hist_"):
                return False
            return tid.startswith(("holding_gate_", "copy_gate_")) or bool(row.get("copy_trade"))

        def _close_epoch(row):
            try:
                return _dt.datetime.strptime(str(row.get("close_time") or ""), "%Y-%m-%d %H:%M:%S").timestamp()
            except Exception:
                return None

        _pairs = []
        for _oid, _old in list(trades_map.items()):
            if not isinstance(_old, dict) or _old.get("status") == "holding" or not _is_copy_row(_old):
                continue
            _ot = _close_epoch(_old)
            if _ot is None:
                continue
            for _new in _new_hist:
                if str(_new.get("venue") or "gate").lower() != str(_old.get("venue") or "gate").lower():
                    continue
                if str(_new.get("inst") or "").upper() != str(_old.get("inst") or "").upper():
                    continue
                if str(_new.get("side") or "") != str(_old.get("side") or ""):
                    continue
                _nt = _close_epoch(_new)
                if _nt is None:
                    continue
                _delta = abs(_ot - _nt)
                if _delta <= 120:
                    _pairs.append((_delta, _oid, _old, _new))
        _pairs.sort(key=lambda item: item[0])
        _dropped, _claimed = set(), set()
        for _delta, _oid, _old, _new in _pairs:
            if _oid in _dropped or id(_new) in _claimed:
                continue
            _dropped.add(_oid)
            _claimed.add(id(_new))
            trades_map.pop(_oid, None)
            if _new.get("strategy_tag_source") == "direction_default" and _old.get("strategy"):
                _new["strategy"] = _old["strategy"]
            if _old.get("exit_reason"):
                _new["exit_reason"] = _old["exit_reason"]
            _new["copy_trade"] = True
    return trades_map
