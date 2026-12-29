"""回归测试：v9.3 风控加固（窄止损硬拦截、BTC/ETH 4H 大盘逆势联动、ATR 上下同源地板、宏观广度横幅）。"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import scripts.ai_brain_trader as abt
from scripts import okx_runtime, risk_constants as rc
from scripts.brain import packages as brain_packages
from scripts.trader import entry_execution


class EntryRiskControlsV93Tests(unittest.TestCase):
    def test_narrow_stop_loss_below_atr_floor_is_rejected(self):
        with patch.dict(os.environ, {"ASTRA_MIN_STOP_LOSS_ATR_MULT": "1.35"}, clear=False):
            # SOL tier_2_momentum floor=0.8% -> effective min SL = 1.35 * 0.8% = 1.08%; 0.90% SL must be blocked
            ok_narrow, _, _, reason = entry_execution._apply_phase2b_entry_risk_controls(
                is_long=True,
                f={"instId": "SOL-USDT-SWAP", "tier": "tier_2_momentum", "atr": 0.8, "trend_4h_bullish": True},
                ai_conf=82.0,
                limit_px=100.0,
                sl_px=99.10,
                actual_sz=10.0,
                ai_margin=500.0,
                ai_lever=3.0,
                ct_val=1.0,
                step_sz=0.1,
                min_sz=0.1,
                usdt_available=5000.0,
                asset_margin_cap=600.0,
                all_factors=[],
                trackers={},
            )
            self.assertFalse(ok_narrow)
            self.assertIn("止损过窄", reason)

            # 1.50% SL >= 1.08% passes
            ok_wide, _, _, _ = entry_execution._apply_phase2b_entry_risk_controls(
                is_long=True,
                f={"instId": "SOL-USDT-SWAP", "tier": "tier_2_momentum", "atr": 0.8, "trend_4h_bullish": True},
                ai_conf=82.0,
                limit_px=100.0,
                sl_px=98.50,
                actual_sz=10.0,
                ai_margin=500.0,
                ai_lever=3.0,
                ct_val=1.0,
                step_sz=0.1,
                min_sz=0.1,
                usdt_available=5000.0,
                asset_margin_cap=600.0,
                all_factors=[],
                trackers={},
            )
            self.assertTrue(ok_wide)

    def test_btc_eth_4h_bear_regime_blocks_alt_long_at_any_confidence(self):
        """只允许顺势：BTC/ETH 4H 空头时，山寨币多单一律拒绝（不再给高置信度放行）。"""
        universe = [
            {"instId": "BTC-USDT-SWAP", "trend_4h_bearish": True, "trend_4h_bullish": False},
            {"instId": "ETH-USDT-SWAP", "trend_4h_bearish": True, "trend_4h_bullish": False},
            {"instId": "SOL-USDT-SWAP", "tier": "tier_2_momentum", "atr": 0.8, "trend_4h_bullish": True, "trend_4h_bearish": False},
        ]
        live = okx_runtime.OKXEnvironment("live", "", "", "")
        with (
            patch.dict(os.environ, {"ASTRA_MACRO_COUNTER_FILTER": "1", "ASTRA_MIN_STOP_LOSS_ATR_MULT": "1.35"}),
            patch.object(okx_runtime, "_FROZEN_ENVIRONMENT", live),
        ):
            for conf in (71.9, 85.0, 99.0):
                with self.subTest(conf=conf):
                    ok_long, _, _, why = entry_execution._apply_phase2b_entry_risk_controls(
                        is_long=True,
                        f=universe[2],
                        ai_conf=conf,
                        limit_px=100.0,
                        sl_px=98.0,
                        actual_sz=50.0,
                        ai_margin=600.0,
                        ai_lever=5.0,
                        ct_val=1.0,
                        step_sz=0.1,
                        min_sz=0.1,
                        usdt_available=5000.0,
                        asset_margin_cap=1000.0,
                        all_factors=universe,
                        trackers={},
                    )
                    self.assertFalse(ok_long)
                    self.assertIn("逆大盘4H", why)

            # 顺大盘 4H 同样的空头方向：正常全额通过（不缩放）
            ok_short, full_sz, _, why_short = entry_execution._apply_phase2b_entry_risk_controls(
                is_long=False,
                f={"instId": "SOL-USDT-SWAP", "tier": "tier_2_momentum", "atr": 0.8, "trend_4h_bearish": True, "trend_4h_bullish": False},
                ai_conf=72.0,
                limit_px=100.0,
                sl_px=102.0,
                actual_sz=50.0,
                ai_margin=1000.0,
                ai_lever=5.0,
                ct_val=1.0,
                step_sz=0.1,
                min_sz=0.1,
                usdt_available=5000.0,
                asset_margin_cap=1000.0,
                all_factors=universe,
                trackers={},
            )
            self.assertTrue(ok_short, why_short)
            self.assertAlmostEqual(full_sz, 50.0, places=4)

    def test_trend_only_gate_applies_to_aligned_new_entries_in_both_directions(self):
        """顺 4H 且顺大盘的新开仓直接放行；逆 4H/逆大盘（含顺标的逆大盘）一律拒绝。"""
        demo = okx_runtime.OKXEnvironment("demo", "", "", "")
        settings = {
            "ASTRA_MACRO_COUNTER_FILTER": "1",
            "ASTRA_MACRO_COUNTER_MIN_CONFIDENCE": "",
            "ASTRA_MIN_STOP_LOSS_ATR_MULT": "1.35",
        }
        with patch.dict(os.environ, settings), patch.object(okx_runtime, "_FROZEN_ENVIRONMENT", demo):
            for is_long in (True, False):
                leader_bias = {"trend_4h_bullish": is_long, "trend_4h_bearish": not is_long}
                leaders = [
                    {"instId": inst_id, **leader_bias}
                    for inst_id in ("BTC-USDT-SWAP", "ETH-USDT-SWAP")
                ]
                alt = {"instId": "SOL-USDT-SWAP", "atr": 0.8}
                aligned = {**alt, "trend_4h_bullish": is_long, "trend_4h_bearish": not is_long}
                args = {
                    "is_long": is_long, "f": aligned, "ai_conf": 72.0, "limit_px": 100.0,
                    "sl_px": 98.0 if is_long else 102.0, "actual_sz": 50.0,
                    "ai_margin": 600.0, "ai_lever": 5.0, "ct_val": 1.0, "step_sz": 0.1,
                    "min_sz": 0.1, "usdt_available": 5000.0, "asset_margin_cap": 1000.0,
                    "all_factors": leaders, "trackers": {},
                }
                with self.subTest(is_long=is_long):
                    ok, size, _, why_ok = entry_execution._apply_phase2b_entry_risk_controls(**args)
                    self.assertTrue(ok, why_ok)
                    self.assertAlmostEqual(size, 50.0)
                    for change, reason in (
                        ({"f": {**alt, "trend_1h_bullish": not is_long, "trend_1h_bearish": is_long},
                          "all_factors": [{"instId": i} for i in ("BTC-USDT-SWAP", "ETH-USDT-SWAP")]}, "4H未同向确认"),
                        ({"f": {**alt, "trend_4h_bullish": not is_long, "trend_4h_bearish": is_long}}, "逆4H趋势"),
                        ({"all_factors": [{"instId": i, "trend_4h_bullish": not is_long, "trend_4h_bearish": is_long} for i in ("BTC-USDT-SWAP", "ETH-USDT-SWAP")]}, "逆大盘4H"),
                        ({"sl_px": 99.5 if is_long else 100.5}, "止损过窄"),
                    ):
                        with self.subTest(change=change):
                            allowed, _, _, why = entry_execution._apply_phase2b_entry_risk_controls(**(args | change))
                            self.assertFalse(allowed)
                            self.assertIn(reason, why)

            self.assertIn("顺势开仓硬闸", abt.build_risk_budget_text(5000.0))
            for value, effective in (("76", 76.0), ("100", 80.0), ("0", 65.0)):
                with self.subTest(value=value), patch.dict(
                    os.environ, {"ASTRA_MACRO_COUNTER_MIN_CONFIDENCE": value},
                ), patch.object(rc, "MIN_ENTRY_CONFIDENCE", 65.0), patch.object(rc, "COUNTER_4H_MIN_CONFIDENCE", 80.0):
                    self.assertEqual(rc.macro_counter_min_confidence(), effective)

    def test_atr_floor_unified_across_risk_constants_and_packages(self):
        self.assertAlmostEqual(rc.apply_atr_floor(2.0, 500.0, "tier_2_momentum"), 4.0, places=4)
        self.assertAlmostEqual(rc.apply_atr_floor(0.0, 500.0, "tier_2_momentum"), 0.0, places=4)

        pkg = {
            "instId": "BNB-USDT-SWAP",
            "tier": "tier_2_momentum",
            "price": 500.0,
            "atr_1h": 2.0,
            "atr": 2.0,
            "recent_1h": [],
            "recent_15m": [],
            "recent_4h": [],
        }
        brain_packages._enrich_pkg_structural_anchors(pkg)
        self.assertEqual(pkg["atr_1h_raw"], 2.0)
        self.assertEqual(pkg["atr_1h"], 4.0)
        self.assertEqual(pkg["atr"], 4.0)

    def test_prompt_renders_macro_leader_breadth_banner(self):
        pkgs = [
            {
                "instId": "BTC-USDT-SWAP",
                "name": "BTC",
                "data_quality": "valid",
                "price": 60000.0,
                "chg24h": -2.0,
                "bidPx": 59990.0,
                "askPx": 60010.0,
                "macro_4h": "4H_MACRO_BEAR (大级别空头承压)",
                "structure_1h": "1H_SWING_BEAR",
                "smart_money": {},
                "quant_factors": {"volume_profile": {"value_area_position": "BELOW_VWAP"}},
            },
            {
                "instId": "ETH-USDT-SWAP",
                "name": "ETH",
                "data_quality": "valid",
                "price": 1600.0,
                "chg24h": -2.5,
                "bidPx": 1599.0,
                "askPx": 1601.0,
                "macro_4h": "4H_MACRO_BEAR (大级别空头承压)",
                "structure_1h": "1H_SWING_BEAR",
                "smart_money": {},
                "quant_factors": {"volume_profile": {"value_area_position": "BELOW_VWAP"}},
            },
        ]
        missing = "/tmp/astra-nonexistent-macro-banner"
        with (
            patch.object(abt, "NEWS_SENTIMENT_FILE", missing),
            patch.object(abt, "AI_MEMORY_MD_FILE", missing),
            patch.object(abt, "AI_MEMORY_FILE", missing),
        ):
            out = abt.construct_full_market_prompt(pkgs, current_time_str="2026-11-29 12:00:00", usdt_available=4000.0)
        self.assertIn("【全市场大盘广度哨兵】BTC=4H_MACRO_BEAR/1H_SWING_BEAR | ETH=4H_MACRO_BEAR/1H_SWING_BEAR", out)
        self.assertIn("上方 0 币 / 下方 2 币", out)


if __name__ == "__main__":
    unittest.main()
