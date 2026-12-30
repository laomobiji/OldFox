"""子账户跟单执行器：镜像主账户开平仓、按子账户风控策略定仓。"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts import copy_trader as CT
from scripts import okx_rest as OKX
from astra_backend.time_utils import BJ_TZ


MAIN_ENV = SimpleNamespace(mode="live", venue="gate", account_id="", api_key="k", secret_key="s", passphrase="")
SUB_ENV = SimpleNamespace(mode="live", venue="gate", account_id="acc_test", api_key="k2", secret_key="s2", passphrase="")


class CopyTraderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.account_dir = self.root / "data" / "accounts" / "acc_test"
        self.account_dir.mkdir(parents=True)
        self.main_dir = self.root / "data"
        self.main_dir.mkdir(parents=True, exist_ok=True)

        patcher = mock.patch.dict(os.environ, {
            "ASTRA_ACCOUNT_ID": "acc_test",
            "ASTRA_DATA_DIR": str(self.account_dir),
            "ASTRA_EDITION": "GATE",
        })
        patcher.start()
        self.addCleanup(patcher.stop)

        self.main_tracker = {
            "instId": "BTC_USDT",
            "name": "BTC",
            "side": "long",
            "entryPx": 49000.0,
            "entryTs": 1790000000,
            "entryTime": "2026-12-26 10:00:00",
            "currentSz": 100.0,
            "initialSz": 100.0,
            "initialStopPx": 48500.0,
            "trailingStopPx": 49000.0,
            "takeProfitPx": 51000.0,
            "strategy_tag": "趋势跟随",
            "position_uid": "main-btc-1",
        }
        (self.main_dir / "position_trackers.json").write_text(
            json.dumps({"BTC_USDT_long": self.main_tracker}, ensure_ascii=False), encoding="utf-8"
        )

        self.sub_positions: list[dict] = []
        self.main_positions = [
            {"instId": "BTC_USDT", "posSide": "long", "pos": "100", "avgPx": "49000", "lever": "10", "margin": "490"},
            {"instId": "SPCX_USDT", "posSide": "long", "pos": "5", "avgPx": "20", "lever": "6", "margin": "16"},
        ]
        self.placed: list[dict] = []
        self.closed: list[tuple] = []
        self.leveraged: list[tuple] = []

        def fake_positions(*, inst_id=None, env=None, **kwargs):
            if env is MAIN_ENV:
                return list(self.main_positions)
            return list(self.sub_positions)

        def fake_place_order(inst_id, side, size, **kwargs):
            self.placed.append({"inst_id": inst_id, "side": side, "size": size, **kwargs})
            if inst_id == "BTC_USDT":
                self.sub_positions.append({
                    "instId": "BTC_USDT", "posSide": "long", "pos": str(int(size)),
                    "avgPx": "50000", "lever": str(kwargs.get("leverage") or 5), "margin": "200",
                })
            return [{"ordId": "o-1", "filledSize": str(size), "status": "finished"}]

        def fake_close_position(inst_id, pos_side="net", **kwargs):
            self.closed.append((inst_id, pos_side))
            self.sub_positions[:] = [p for p in self.sub_positions if not (p["instId"] == inst_id and p["posSide"] == pos_side)]
            return [{"ordId": "c-1"}]

        patches = [
            mock.patch.object(CT, "_main_environment", return_value=MAIN_ENV),
            mock.patch("scripts.okx_runtime.current_environment", return_value=SUB_ENV),
            mock.patch.object(OKX, "positions", side_effect=fake_positions),
            mock.patch.object(OKX, "balances", return_value=[{"totalEq": "1000", "details": [{"ccy": "USDT", "availEq": "1000"}]}]),
            mock.patch.object(OKX, "ticker", return_value={"last": "50000"}),
            mock.patch.object(OKX, "set_leverage", side_effect=lambda inst, lev, **kw: self.leveraged.append((inst, lev)) or [{"ok": True}]),
            mock.patch.object(OKX, "place_order", side_effect=fake_place_order),
            mock.patch.object(OKX, "close_position", side_effect=fake_close_position),
            mock.patch.object(OKX, "positions_history", return_value=[{
                "instId": "HYPE_USDT", "direction": "long", "closeAvgPx": "21.0",
                "realizedPnl": "-0.5", "uTime": str(int(datetime(2026, 12, 26, 14, 59, 30, tzinfo=BJ_TZ).timestamp() * 1000)),
                "_raw": {"fee": "-0.1"},
            }]),
            mock.patch.object(CT, "_instrument_spec", return_value=SimpleNamespace(ct_val=0.0001, min_size=1.0, step_size=1.0, max_leverage=50.0, tick_size=0.1)),
            mock.patch.object(CT.rc, "RISK_PER_TRADE_EQUITY_RATIO", 0.02),
            mock.patch.object(CT.rc, "MAX_RISK_PER_TRADE_USDT", 0.0),
            mock.patch.object(CT.rc, "MAX_MARGIN_EQUITY_RATIO", 0.20),
            mock.patch.object(CT.rc, "SINGLE_ASSET_EQUITY_RATIO", 0.30),
            mock.patch.object(CT.rc, "MAX_SINGLE_ASSET_MARGIN", 0.0),
            mock.patch.object(CT.rc, "MIN_LEVERAGE", 2.0),
            mock.patch.object(CT.rc, "MAX_LEVERAGE", 5.0),
            mock.patch.object(CT.rc, "MAX_SAME_DIRECTION_POSITIONS", 4),
            mock.patch.object(CT.rc, "MAX_CONCURRENT_POSITIONS_CAP", 0),
            mock.patch.object(CT.rc, "MAX_PORTFOLIO_OPEN_RISK_R", 3.0),
            mock.patch.object(CT.rc, "MAX_TOTAL_EXPOSURE_USDT", 0.0),
            mock.patch.object(CT.rc, "effective_daily_loss_limit", return_value=0.0),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_open_mirror_uses_risk_sizing_and_skips_missing_tracker(self):
        summary = CT.run_cycle(now=datetime(2026, 12, 26, 15, 0, tzinfo=BJ_TZ))
        actions = {a["inst"]: a for a in summary["actions"]}
        self.assertEqual(actions["SPCX_USDT"]["action"], "skip_open")
        self.assertIn("缺少追踪器", actions["SPCX_USDT"]["reason"])
        self.assertEqual(len(self.placed), 1)
        order = self.placed[0]
        self.assertEqual(order["inst_id"], "BTC_USDT")
        self.assertEqual(order["size"], 200.0)  # 1000U * 2% / (1000 * 0.0001) = 200 张
        self.assertEqual(self.leveraged, [("BTC_USDT", 5)])  # 主账户 10x 被 MAX_LEVERAGE=5 收敛
        self.assertEqual(order["attach_sl"], 49000.0)
        self.assertEqual(order["attach_tp"], 51000.0)

        trackers = json.loads((self.account_dir / "position_trackers.json").read_text(encoding="utf-8"))
        local = trackers["BTC_USDT_long"]
        self.assertEqual(local["copy_source"], "main")
        self.assertEqual(local["copy_main_uid"], "main-btc-1")
        self.assertEqual(local["currentSz"], 200.0)
        ledger = json.loads((self.account_dir / "trading_ledger.json").read_text(encoding="utf-8"))
        holding = [row for row in ledger if row.get("status") == "holding"]
        self.assertEqual(len(holding), 1)
        self.assertEqual(holding[0]["inst"], "BTC")
        self.assertEqual(holding[0]["copy_trade"], True)
        state = json.loads((self.account_dir / "copy_trader_state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["positions"]["main-btc-1"]["status"], "open")

    def test_closes_position_not_held_by_main(self):
        self.sub_positions = [{"instId": "HYPE_USDT", "posSide": "long", "pos": "5", "avgPx": "20", "lever": "6", "margin": "16"}]
        summary = CT.run_cycle(now=datetime(2026, 12, 26, 15, 0, tzinfo=BJ_TZ))
        actions = [a for a in summary["actions"] if a["inst"] == "HYPE_USDT"]
        self.assertEqual(actions[0]["action"], "closed")
        self.assertEqual(self.closed, [("HYPE_USDT", "long")])
        ledger = json.loads((self.account_dir / "trading_ledger.json").read_text(encoding="utf-8"))
        closed = [row for row in ledger if row.get("status") == "closed" and row.get("inst") == "HYPE"]
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["net_pnl"], -0.5)

    def test_does_not_reopen_after_sub_position_stopped_out(self):
        state = {"positions": {"main-btc-1": {"status": "open", "inst": "BTC_USDT", "side": "long"}}}
        (self.account_dir / "copy_trader_state.json").write_text(json.dumps(state), encoding="utf-8")
        summary = CT.run_cycle(now=datetime(2026, 12, 26, 15, 0, tzinfo=BJ_TZ))
        btc = [a for a in summary["actions"] if a["inst"] == "BTC_USDT"]
        self.assertTrue(btc)
        self.assertEqual(btc[0]["action"], "skip_open")
        self.assertEqual(self.placed, [])
        state_after = json.loads((self.account_dir / "copy_trader_state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_after["positions"]["main-btc-1"]["status"], "closed")
        self.assertEqual(state_after["positions"]["main-btc-1"]["reason"], "sub_position_gone")

    def test_reconciles_stale_holding_when_exchange_position_is_gone(self):
        (self.account_dir / "trading_ledger.json").write_text(json.dumps([{
            "id": "stale-wld", "inst": "WLD", "side": "做多", "status": "holding",
            "open_time": "2026-12-26 15:06:00", "open_px": 1.2, "sz": 100, "margin": 12, "copy_trade": True,
        }], ensure_ascii=False), encoding="utf-8")
        (self.account_dir / "position_trackers.json").write_text(json.dumps({
            "WLD_USDT_long": {"instId": "WLD_USDT", "posSide": "long", "name": "WLD", "currentSz": 100.0},
        }, ensure_ascii=False), encoding="utf-8")
        (self.account_dir / "copy_trader_state.json").write_text(json.dumps({
            "positions": {"wld-uid": {"status": "open", "inst": "WLD_USDT", "side": "long"}},
        }, ensure_ascii=False), encoding="utf-8")

        summary = CT.run_cycle(now=datetime(2026, 12, 26, 15, 0, tzinfo=BJ_TZ))
        self.assertTrue(
            any(a["action"] == "reconciled_stale" and a["inst"] == "WLD" for a in summary["actions"])
        )
        ledger = json.loads((self.account_dir / "trading_ledger.json").read_text(encoding="utf-8"))
        wld = [row for row in ledger if row.get("inst") == "WLD"]
        self.assertEqual(len(wld), 1)
        self.assertEqual(wld[0]["status"], "closed")
        self.assertIn("对账清理", wld[0]["exit_reason"])
        trackers = json.loads((self.account_dir / "position_trackers.json").read_text(encoding="utf-8"))
        self.assertNotIn("WLD_USDT_long", trackers)
        state = json.loads((self.account_dir / "copy_trader_state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["positions"]["wld-uid"]["status"], "closed")
        self.assertEqual(state["positions"]["wld-uid"]["reason"], "reconciled_no_exchange_position")

    def test_dry_run_places_no_orders_and_writes_no_files(self):
        summary = CT.run_cycle(dry_run=True, now=datetime(2026, 12, 26, 15, 0, tzinfo=BJ_TZ))
        self.assertTrue(any(a["action"] == "open" and a["inst"] == "BTC_USDT" for a in summary["actions"]))
        self.assertEqual(self.placed, [])
        self.assertEqual(self.closed, [])
        self.assertFalse((self.account_dir / "position_trackers.json").exists())
        self.assertFalse((self.account_dir / "copy_trader_state.json").exists())
        self.assertFalse((self.account_dir / "trading_ledger.json").exists())


class SchedulerTargetTests(unittest.TestCase):
    def _fake_account(self):
        return [{"id": "acc_test", "name": "测试子账户", "enabled": True, "has_credentials": True, "auto_trading": True}]

    def test_copy_trader_only_runs_for_subaccounts_and_ai_only_for_main(self):
        from astra_gateway import scheduler as S

        with mock.patch("astra_backend.trading_accounts.list_accounts", return_value=self._fake_account()), \
             mock.patch("astra_backend.trading_accounts.is_auto_trading", return_value=True), \
             mock.patch("astra_backend.trading_accounts.runtime_overrides", return_value={"venue": "gate"}), \
             mock.patch("astra_backend.trading_accounts.account_data_dir", return_value=Path("/tmp/acc_test")):
            main_targets = S.trader_targets("trader")
            self.assertEqual([label for label, _ in main_targets], ["main"])
            copy_targets = S.trader_targets("copy_trader")
            self.assertEqual([label for label, _ in copy_targets], ["测试子账户"])
            self.assertEqual(copy_targets[0][1]["ASTRA_ACCOUNT_ID"], "acc_test")
            watchdog_targets = S.trader_targets("protection_watchdog")
            self.assertEqual([label for label, _ in watchdog_targets], ["main", "测试子账户"])

    def test_ledger_sync_runs_for_subaccounts_only_and_silently(self):
        from astra_gateway import scheduler as S

        with mock.patch("astra_backend.trading_accounts.list_accounts", return_value=self._fake_account()), \
             mock.patch("astra_backend.trading_accounts.is_auto_trading", return_value=True), \
             mock.patch("astra_backend.trading_accounts.runtime_overrides", return_value={"venue": "gate"}), \
             mock.patch("astra_backend.trading_accounts.account_data_dir", return_value=Path("/tmp/acc_test")):
            targets = S.trader_targets("ledger_sync")
            self.assertEqual([label for label, _ in targets], ["测试子账户"])
            self.assertEqual(targets[0][1]["ASTRA_LEDGER_SYNC_SILENT"], "1")
            self.assertIn("ledger_sync", S.ACCOUNT_FANOUT_JOBS)


class LedgerAccuracyTests(unittest.TestCase):
    def test_gate_close_row_maps_fee_funding_open_px_and_lever(self):
        row = {
            "instId": "ZEC_USDT", "direction": "long", "closeAvgPx": "853.0", "openAvgPx": "871.78",
            "realizedPnl": "-18.069", "uTime": "1798654653000",
            "_raw": {"pnl_fee": "-0.7934", "pnl_fund": "0.0123", "pnl_pnl": "-17.288", "leverage": "7"},
        }
        info = CT._close_info_from_row(row, {}, "2026-12-30 02:17:33")
        self.assertTrue(info["from_history"])
        self.assertEqual(info["open_px"], 871.78)
        self.assertEqual(info["fee"], -0.7934)
        self.assertEqual(info["funding_fee"], 0.0123)
        self.assertEqual(info["gross_pnl"], -17.288)
        self.assertEqual(info["lever"], 7.0)

    def test_ledger_diff_keeps_rows_written_by_concurrent_sync(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        account_dir = Path(tmp.name)
        ledger_file = account_dir / "trading_ledger.json"
        ledger_file.write_text(json.dumps([
            {"id": "from_sync", "status": "closed", "inst": "ETH", "net_pnl": 1.0},
        ], ensure_ascii=False), encoding="utf-8")
        before: list[dict] = []
        after = [{"id": "copy_gate_ZEC_多_1", "status": "closed", "inst": "ZEC", "net_pnl": -2.0}]
        CT._write_ledger_diff(ledger_file, account_dir, before, after)
        merged = json.loads(ledger_file.read_text(encoding="utf-8"))
        self.assertEqual({row["id"] for row in merged}, {"from_sync", "copy_gate_ZEC_多_1"})


if __name__ == "__main__":
    unittest.main()
