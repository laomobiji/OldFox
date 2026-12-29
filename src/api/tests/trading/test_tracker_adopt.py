"""限价单成交后快速补建主账户追踪器（tracker_adopt）的单元测试。

覆盖：有开仓意图的成交持仓会被补建；手动仓（无意图）、过期意图、方向不符、
池外标的、已有追踪器、行情无效均不补建；因子抓取异常留痕并继续；调度器已注册该作业。
"""
from __future__ import annotations

import unittest

from scripts.trader.tracker_adopt import adopt_filled_limit_trackers, has_matching_open_intent

NOW_MS = 1_800_000_000_000
TTL_MS = 6 * 3600 * 1000
INSTRUMENTS = [{"instId": "ZEC_USDT", "name": "ZEC", "type": "crypto"}]


class TrackerAdoptTest(unittest.TestCase):
    def _run(self, *, positions, intents, trackers=None, instruments=None,
             fetch=None, manage=None, now_ms=NOW_MS, ttl_ms=TTL_MS):
        trackers = {} if trackers is None else trackers
        actions: list[str] = []
        fetch_calls: list[tuple] = []
        manage_calls: list[tuple] = []

        def default_fetch(item, all_positions, usdt_available):
            fetch_calls.append((item, list(all_positions), usdt_available))
            return {
                "instId": item["instId"],
                "name": item["name"],
                "market_data_valid": True,
                "position": dict(positions[0]),
            }

        def default_manage(f, curr_pos, trk, timestamp_full, executed):
            manage_calls.append((f, curr_pos, timestamp_full))
            side = curr_pos.get("side") or curr_pos.get("posSide")
            trk[f"{f['instId']}_{side}"] = {"instId": f["instId"], "side": side}

        adopted = adopt_filled_limit_trackers(
            positions=positions,
            trackers=trackers,
            intents=intents,
            target_instruments=INSTRUMENTS if instruments is None else instruments,
            usdt_available=100.0,
            timestamp_full="2026-12-30 00:30:00",
            executed_actions=actions,
            fetch_single_instrument_data=fetch or default_fetch,
            manage_position_tp_and_trailing=manage or default_manage,
            now_ms=now_ms,
            intent_ttl_ms=ttl_ms,
        )
        return adopted, trackers, actions, fetch_calls, manage_calls

    def test_adopts_untracked_position_with_matching_intent(self):
        pos = {"instId": "ZEC_USDT", "posSide": "long", "pos": "10", "avgPx": "100"}
        intents = [{"instId": "ZEC_USDT", "side": "buy", "ts": NOW_MS - 60_000}]
        adopted, trackers, actions, fetch_calls, manage_calls = self._run(
            positions=[pos], intents=intents
        )
        self.assertEqual(adopted, ["ZEC_USDT_long"])
        self.assertIn("ZEC_USDT_long", trackers)
        self.assertEqual(len(fetch_calls), 1)
        self.assertEqual(len(manage_calls), 1)
        self.assertEqual(actions, [])

    def test_manual_position_without_intent_is_not_adopted(self):
        pos = {"instId": "ZEC_USDT", "posSide": "short", "pos": "10"}
        adopted, trackers, actions, fetch_calls, manage_calls = self._run(
            positions=[pos], intents=[]
        )
        self.assertEqual(adopted, [])
        self.assertEqual(trackers, {})
        self.assertEqual(fetch_calls, [])
        self.assertEqual(manage_calls, [])

    def test_expired_intent_is_not_adopted(self):
        pos = {"instId": "ZEC_USDT", "posSide": "long", "pos": "10"}
        intents = [{"instId": "ZEC_USDT", "side": "buy", "ts": NOW_MS - TTL_MS - 1}]
        adopted, trackers, *_ = self._run(positions=[pos], intents=intents)
        self.assertEqual(adopted, [])
        self.assertEqual(trackers, {})

    def test_existing_tracker_is_skipped(self):
        pos = {"instId": "ZEC_USDT", "posSide": "long", "pos": "10"}
        intents = [{"instId": "ZEC_USDT", "side": "buy", "ts": NOW_MS - 1}]
        adopted, trackers, actions, fetch_calls, manage_calls = self._run(
            positions=[pos], intents=intents, trackers={"ZEC_USDT_long": {"entryPx": 1}}
        )
        self.assertEqual(adopted, [])
        self.assertEqual(trackers, {"ZEC_USDT_long": {"entryPx": 1}})
        self.assertEqual(fetch_calls, [])
        self.assertEqual(manage_calls, [])

    def test_side_mismatch_intent_is_not_adopted(self):
        pos = {"instId": "ZEC_USDT", "posSide": "short", "pos": "10"}
        intents = [{"instId": "ZEC_USDT", "side": "buy", "ts": NOW_MS - 1}]
        adopted, *_ = self._run(positions=[pos], intents=intents)
        self.assertEqual(adopted, [])

    def test_instrument_not_in_pool_is_skipped(self):
        pos = {"instId": "MAGMA_USDT", "posSide": "short", "pos": "10"}
        intents = [{"instId": "MAGMA_USDT", "side": "sell", "ts": NOW_MS - 1}]
        adopted, trackers, *_ = self._run(positions=[pos], intents=intents)
        self.assertEqual(adopted, [])
        self.assertEqual(trackers, {})

    def test_invalid_market_data_is_skipped(self):
        pos = {"instId": "ZEC_USDT", "posSide": "long", "pos": "10"}
        intents = [{"instId": "ZEC_USDT", "side": "buy", "ts": NOW_MS - 1}]

        def bad_fetch(item, all_positions, usdt_available):
            return {"instId": "ZEC_USDT", "market_data_valid": False}

        adopted, trackers, actions, _, manage_calls = self._run(
            positions=[pos], intents=intents, fetch=bad_fetch
        )
        self.assertEqual(adopted, [])
        self.assertEqual(trackers, {})
        self.assertEqual(manage_calls, [])

    def test_fetch_exception_is_recorded_and_skipped(self):
        pos = {"instId": "ZEC_USDT", "posSide": "long", "pos": "10"}
        intents = [{"instId": "ZEC_USDT", "side": "buy", "ts": NOW_MS - 1}]

        def boom(item, all_positions, usdt_available):
            raise RuntimeError("kline timeout")

        adopted, trackers, actions, _, manage_calls = self._run(
            positions=[pos], intents=intents, fetch=boom
        )
        self.assertEqual(adopted, [])
        self.assertEqual(manage_calls, [])
        self.assertTrue(any("因子抓取失败" in a for a in actions))

    def test_manage_exception_is_recorded_and_skipped(self):
        pos = {"instId": "ZEC_USDT", "posSide": "long", "pos": "10"}
        intents = [{"instId": "ZEC_USDT", "side": "buy", "ts": NOW_MS - 1}]

        def boom_manage(f, curr_pos, trk, timestamp_full, executed):
            raise RuntimeError("tracker write failed")

        adopted, trackers, actions, _, _ = self._run(
            positions=[pos], intents=intents, manage=boom_manage
        )
        self.assertEqual(adopted, [])
        self.assertEqual(trackers, {})
        self.assertTrue(any("建档异常" in a for a in actions))

    def test_has_matching_open_intent_side_aliases(self):
        self.assertTrue(has_matching_open_intent(
            [{"instId": "ZEC_USDT", "side": "sell", "ts": NOW_MS - 1}],
            inst_id="ZEC_USDT", pos_side="short", now_ms=NOW_MS, ttl_ms=TTL_MS,
        ))
        self.assertTrue(has_matching_open_intent(
            [{"instId": "ZEC_USDT", "side": "long", "ts": NOW_MS - 1}],
            inst_id="ZEC_USDT", pos_side="long", now_ms=NOW_MS, ttl_ms=TTL_MS,
        ))
        self.assertFalse(has_matching_open_intent(
            [{"instId": "ZEC_USDT", "side": "sell", "ts": NOW_MS - 1}],
            inst_id="ZEC_USDT", pos_side="long", now_ms=NOW_MS, ttl_ms=TTL_MS,
        ))

    def test_scheduler_registers_tracker_adopt_job(self):
        from astra_gateway.scheduler import JOBS

        spec = next((job for job in JOBS if job.name == "tracker_adopt"), None)
        self.assertIsNotNone(spec)
        self.assertEqual(spec.script, "tracker_adopt.py")
        self.assertEqual(spec.interval_seconds, 60)


if __name__ == "__main__":
    unittest.main()
