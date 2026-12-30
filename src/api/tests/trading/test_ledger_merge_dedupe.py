"""台账合并去重：开仓时间口径修复后的新旧行认同一笔，避免双计。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.ledger.merge import merge_lifecycle_trades  # noqa: E402


class MergeLifecycleTradesTest(unittest.TestCase):
    def test_new_row_with_real_open_time_replaces_legacy_zero_duration_row(self):
        old = [{
            "id": "pos_hist_ETH_USDT_1796641241000_ETH_1796641241",
            "venue": "gate", "inst": "ETH", "side": "多",
            "open_time": "2026-12-07 19:00:41", "close_time": "2026-12-07 19:00:41",
            "close_px": 1478.79,
        }]
        new = [{
            "id": "pos_hist_ETH_USDT_1796641241000_ETH_1796624180",
            "venue": "gate", "inst": "ETH", "side": "多",
            "open_time": "2026-12-07 14:16:20", "close_time": "2026-12-07 19:00:41",
            "close_px": 1478.79,
        }]
        merged = merge_lifecycle_trades(old_trades=old, trades_lifecycle=new)
        self.assertEqual(list(merged), [new[0]["id"]], "旧行必须被新行取代，不能并存双计")

    def test_unrelated_legacy_rows_are_kept(self):
        old = [{"id": "pos_hist_OLD", "venue": "gate", "inst": "BTC", "side": "多",
                "open_time": "2026-12-01 10:00:00", "close_time": "2026-12-01 11:00:00",
                "close_px": 90000.0}]
        new = [{"id": "pos_hist_NEW", "venue": "gate", "inst": "ETH", "side": "多",
                "open_time": "2026-12-07 14:16:20", "close_time": "2026-12-07 19:00:41",
                "close_px": 1478.79}]
        merged = merge_lifecycle_trades(old_trades=old, trades_lifecycle=new)
        self.assertEqual(set(merged), {"pos_hist_OLD", "pos_hist_NEW"})

    def test_local_rows_are_never_dropped_by_close_signature(self):
        old = [{"id": "local_1", "venue": "gate", "inst": "ETH", "side": "多",
                "open_time": "2026-12-07 19:00:41", "close_time": "2026-12-07 19:00:41",
                "close_px": 1478.79}]
        new = [{"id": "pos_hist_NEW", "venue": "gate", "inst": "ETH", "side": "多",
                "open_time": "2026-12-07 14:16:20", "close_time": "2026-12-07 19:00:41",
                "close_px": 1478.79}]
        merged = merge_lifecycle_trades(old_trades=old, trades_lifecycle=new)
        self.assertEqual(set(merged), {"local_1", "pos_hist_NEW"})

    def test_copy_trader_closed_row_yields_to_exchange_history_row(self):
        old = [{"id": "holding_gate_ZEC_多", "venue": "gate", "inst": "ZEC", "side": "多",
                "status": "closed", "copy_trade": True, "strategy": "跟单主账户",
                "exit_reason": "跟单平仓（主账户已无持仓）",
                "open_time": "2026-12-30 00:25:30", "close_time": "2026-12-30 02:17:33"}]
        new = [{"id": "pos_hist_ZEC_USDT_1_ZEC_0", "venue": "gate", "inst": "ZEC", "side": "多",
                "status": "closed", "strategy": "🌊 顺势做多", "strategy_tag_source": "direction_default",
                "exit_reason": "🎯 止盈推定（未匹配平仓单）",
                "open_time": "2026-12-30 00:25:30", "close_time": "2026-12-30 02:17:41"}]
        merged = merge_lifecycle_trades(old_trades=old, trades_lifecycle=new)
        self.assertEqual(list(merged), ["pos_hist_ZEC_USDT_1_ZEC_0"])
        row = merged["pos_hist_ZEC_USDT_1_ZEC_0"]
        self.assertTrue(row["copy_trade"])
        self.assertEqual(row["strategy"], "跟单主账户")
        self.assertEqual(row["exit_reason"], "跟单平仓（主账户已无持仓）")


if __name__ == "__main__":
    unittest.main()
