"""多交易账户注册表：元数据、加密凭证与运行期接入。

口径：
- 凭证只写不回显：``list_accounts`` 只暴露 has_credentials / fingerprint；
- 凭证库加密落盘，明文 API Key 不得出现在文件字节中；
- 账户数据目录独立，持仓/台账等运行期文件按 ASTRA_DATA_DIR 隔离；
- ``runtime_overrides`` 是交易进程接入账户身份的唯一入口。
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import astra_gateway.secrets  # noqa: F401 - 先导入再 patch KEY_FILE
from astra_backend import trading_accounts as TA


class _Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        # 凭证密钥库固定在沙箱（secrets.KEY_FILE 在导入期解析 ROOT）。
        self.key_file = self.root / ".astra_secret_key"
        patcher = mock.patch.dict(os.environ, {"ASTRA_DATA_DIR": str(self.root / "data")})
        patcher.start()
        self.addCleanup(patcher.stop)
        key_patcher = mock.patch("astra_gateway.secrets.KEY_FILE", self.key_file)
        key_patcher.start()
        self.addCleanup(key_patcher.stop)

    def _create(self, **kwargs):
        base = dict(name="主账户", venue="okx", environment="demo",
                    api_key="key-aaaa", secret_key="secret-aaaa", passphrase="pass-aaaa",
                    seed_data=False)
        base.update(kwargs)
        return TA.create_account(**base)


class RegistryTests(_Sandbox):
    def test_credentials_are_never_returned_in_clear(self):
        account = self._create()
        self.assertTrue(account["has_credentials"])
        self.assertNotIn("api_key", account)
        self.assertNotIn("secret_key", account)
        self.assertEqual(account["fingerprint"], TA.fingerprint("key-aaaa"))

    def test_secret_store_is_encrypted_on_disk(self):
        self._create()
        raw = TA.secrets_path().read_bytes()
        self.assertNotIn(b"secret-aaaa", raw)
        self.assertNotIn(b"key-aaaa", raw)
        self.assertEqual(TA.load_credentials(TA.list_accounts()[0]["id"])["api_key"], "key-aaaa")

    def test_metadata_registry_holds_no_secrets(self):
        self._create()
        text = TA.registry_path().read_text(encoding="utf-8")
        self.assertNotIn("secret-aaaa", text)
        self.assertNotIn("key-aaaa", text)

    def test_blank_fields_keep_existing_credentials(self):
        account = self._create()
        TA.update_account(account["id"], name="改名", api_key="", secret_key="")
        creds = TA.load_credentials(account["id"])
        self.assertEqual((creds["api_key"], creds["secret_key"]), ("key-aaaa", "secret-aaaa"))
        self.assertEqual(TA.get_account(account["id"])["name"], "改名")

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(TA.TradingAccountError):
            self._create(name="")
        with self.assertRaises(TA.TradingAccountError):
            self._create(environment="paper")
        with self.assertRaises(TA.TradingAccountError):
            self._create(api_key="", secret_key="")
        with self.assertRaises(TA.TradingAccountError):
            TA.delete_account("../escape")

    def test_delete_removes_credentials_and_data_by_default(self):
        account = self._create()
        data_dir = TA.account_data_dir(account["id"])
        data_dir.mkdir(parents=True)
        (data_dir / "position_trackers.json").write_text("{}", encoding="utf-8")
        self.assertTrue(TA.delete_account(account["id"]))
        self.assertEqual(TA.load_credentials(account["id"])["api_key"], "")
        self.assertFalse(data_dir.exists(), "默认一并删除账户数据目录，避免遗留孤立数据")
        self.assertTrue(TA.delete_account(account["id"]) is False)

    def test_delete_can_explicitly_keep_data(self):
        account = self._create()
        data_dir = TA.account_data_dir(account["id"])
        data_dir.mkdir(parents=True)
        TA.delete_account(account["id"], remove_data=False)
        self.assertTrue(data_dir.exists())

    def test_corrupt_secret_store_never_overwritten_on_update(self):
        account = self._create()
        TA.secrets_path().write_bytes(b"not-a-fernet-token")
        with self.assertRaises(TA.TradingAccountError):
            TA.update_account(account["id"], api_key="key-bbbb")


class RuntimeTests(_Sandbox):
    def test_runtime_overrides_shape(self):
        account = self._create(venue="okx", environment="live")
        over = TA.runtime_overrides(account["id"])
        self.assertEqual(over["account_id"], account["id"])
        self.assertEqual((over["venue"], over["mode"]), ("okx", "live"))
        self.assertEqual(over["api_key"], "key-aaaa")

    def test_runtime_overrides_none_without_credentials(self):
        account = self._create()
        TA._clear_credentials(account["id"])
        self.assertIsNone(TA.runtime_overrides(account["id"]))
        self.assertIsNone(TA.runtime_overrides("missing"))

    def test_seed_does_not_copy_shared_configs(self):
        source = Path(os.environ["ASTRA_DATA_DIR"])
        source.mkdir(parents=True)
        (source / "instrument_pool.json").write_text(json.dumps({"instruments": ["BTC-USDT-SWAP"]}), encoding="utf-8")
        account = self._create(seed_data=True)
        target = TA.account_data_dir(account["id"]) / "instrument_pool.json"
        self.assertFalse(target.exists(), "标的池/风控等全局配置共享主目录，不再播种账户副本")
        TA.seed_account_data_dir(account["id"])
        self.assertFalse(target.exists())

    def test_child_account_config_resolves_to_shared_main_dir(self):
        from astra_backend.trading_settings import config_path, shared_data_dir
        main_dir = Path(os.environ["ASTRA_DATA_DIR"])
        child_dir = main_dir / "accounts" / "acc_child001"
        with mock.patch.dict(os.environ, {"ASTRA_DATA_DIR": str(child_dir)}):
            self.assertEqual(shared_data_dir().resolve(), main_dir.resolve())
            self.assertEqual(config_path(main_dir).resolve(), (main_dir / "trading_settings.json").resolve())


class SnapshotRouteTests(_Sandbox):
    """按账户读取余额/持仓/挂单：只读、独立取数、失败不伪造 0 值。"""

    def _call(self, account_id, session="tok"):
        from astra_backend.routers import trading_accounts as R
        with mock.patch.object(R, "require_admin_header", return_value={"id": 1}):
            return R.admin_trading_account_snapshot(account_id, x_astra_session=session)

    def test_requires_session(self):
        from astra_backend.routers import trading_accounts as R
        account = self._create()
        with self.assertRaises(Exception):
            R.admin_trading_account_snapshot(account["id"], x_astra_session=None)

    def test_missing_account_is_404(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            self._call("acc_missing")
        self.assertEqual(ctx.exception.status_code, 404)

    def test_not_ready_without_credentials_has_no_zero_balances(self):
        account = self._create()
        TA._clear_credentials(account["id"])
        out = self._call(account["id"])
        self.assertFalse(out["ready"])
        self.assertIsNone(out["balances"])
        self.assertIn("凭证", out["error"])

    def test_each_section_uses_the_selected_account_identity(self):
        account = self._create(venue="okx", environment="live")
        seen = {}

        def fake_balances(env):
            seen["env"] = env
            return [{"details": [{"ccy": "USDT", "eq": "12"}]}]

        def fake_positions(env):
            seen["positions"] = env.account_id
            return [{"instId": "BTC-USDT-SWAP"}]

        def fake_orders(env):
            raise RuntimeError("network down")

        before = dict(os.environ)
        from scripts import okx_rest
        with mock.patch.object(okx_rest, "balances", fake_balances), \
             mock.patch.object(okx_rest, "positions", fake_positions), \
             mock.patch.object(okx_rest, "pending_orders", fake_orders):
            out = self._call(account["id"])
        self.assertEqual(seen["env"].account_id, account["id"])
        self.assertEqual(seen["env"].mode, "live")
        self.assertEqual(seen["env"].venue, "okx")
        self.assertEqual(seen["env"].api_key, "key-aaaa")
        self.assertEqual(seen["positions"], account["id"])
        self.assertEqual(out["balances"][0]["details"][0]["eq"], "12")
        self.assertIsNone(out["pending_orders"])
        self.assertIn("pending_orders", out["errors"])
        self.assertNotIn("balances", out["errors"])
        self.assertEqual(dict(os.environ), before, "查询不得改动全局身份")


class DashboardRouteTests(_Sandbox):
    """实盘看板按账户视图：资金摘要 + 规范化持仓/挂单，失败不伪造。"""

    def _call(self, account_id, session="tok"):
        from astra_backend.routers import trading_accounts as R
        with mock.patch.object(R, "require_admin_header", return_value={"id": 1}):
            return R.admin_trading_account_dashboard(account_id, x_astra_session=session)

    def test_requires_session(self):
        from astra_backend.routers import trading_accounts as R
        account = self._create()
        with self.assertRaises(Exception):
            R.admin_trading_account_dashboard(account["id"], x_astra_session=None)

    def test_missing_account_is_404(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            self._call("acc_missing")
        self.assertEqual(ctx.exception.status_code, 404)

    def test_not_ready_without_credentials_returns_empty_shapes(self):
        account = self._create()
        TA._clear_credentials(account["id"])
        out = self._call(account["id"])
        self.assertFalse(out["ready"])
        self.assertEqual(out["account"], {})
        self.assertEqual(out["positions"], [])
        self.assertEqual(out["pending_orders"], [])
        self.assertIn("凭证", out["error"])

    def test_positions_and_orders_are_normalized_for_dashboard(self):
        account = self._create(venue="okx", environment="live")
        seen = {}

        def fake_balances(env):
            return [{"details": [{"ccy": "USDT", "eq": "120.5", "availBal": "100", "cashBal": "120.5", "upl": "3.2"}]}]

        def fake_positions(env):
            seen["positions"] = env.account_id
            return [{"instId": "BTC-USDT-SWAP", "posSide": "long", "pos": "10", "avgPx": "60000",
                     "markPx": "61000", "upl": "5.0", "uplRatio": "0.25", "imr": "40",
                     "lever": "5", "notionalUsd": "200"}]

        def fake_orders(env):
            return [{"ordId": "o1", "instId": "BTC-USDT-SWAP", "side": "buy", "posSide": "long",
                     "ordType": "limit", "px": "59000", "sz": "2", "cTime": "1700000000000",
                     "state": "live"}]

        def fake_algos(inst_id, env=None):
            return [{"algoId": "a1", "posSide": "long", "state": "live", "reduceOnly": "true",
                     "sz": "10", "slTriggerPx": "58000", "tpTriggerPx": "63000",
                     "slTriggerPxType": "mark", "tpTriggerPxType": "mark"}]

        from scripts import okx_rest
        with mock.patch.object(okx_rest, "balances", fake_balances), \
             mock.patch.object(okx_rest, "positions", fake_positions), \
             mock.patch.object(okx_rest, "pending_orders", fake_orders), \
             mock.patch.object(okx_rest, "pending_algo_orders", fake_algos):
            out = self._call(account["id"])
        self.assertTrue(out["ready"])
        self.assertEqual(seen["positions"], account["id"])
        self.assertEqual(out["account"]["total_eq"], 120.5)
        self.assertEqual(out["account"]["avail_eq"], 100.0)
        self.assertEqual(out["account"]["upl"], 3.2)
        self.assertEqual(out["account"]["pos_upl_total"], 5.0)
        self.assertEqual(out["account"]["total_pos_margin"], 40.0)
        self.assertEqual(out["account"]["environment"], "live")
        self.assertEqual(len(out["positions"]), 1)
        pos = out["positions"][0]
        self.assertEqual(pos["side"], "long")
        self.assertEqual(pos["margin_usdt"], 40.0)
        self.assertEqual(pos["environment"], "live")
        self.assertEqual(pos["account_mode"], "LIVE")
        self.assertEqual(pos["protectionStatus"], "fully_protected")
        self.assertEqual(pos["exchangeSl"], 58000.0)
        self.assertEqual(out["positions_summary"]["total"], 1)
        self.assertEqual(out["positions_summary"]["long_count"], 1)
        self.assertEqual(len(out["pending_orders"]), 1)
        order = out["pending_orders"][0]
        self.assertEqual(order["ordId"], "o1")
        self.assertEqual(order["side"], "buy")
        self.assertEqual(order["environment"], "live")
        self.assertEqual(order["account_mode"], "LIVE")

    def test_balance_failure_never_fabricates_zero_account(self):
        account = self._create(venue="okx", environment="live")

        def boom(env):
            raise RuntimeError("down")

        from scripts import okx_rest
        with mock.patch.object(okx_rest, "balances", boom), \
             mock.patch.object(okx_rest, "positions", lambda env: []), \
             mock.patch.object(okx_rest, "pending_orders", lambda env: []):
            out = self._call(account["id"])
        self.assertTrue(out["ready"])
        self.assertEqual(out["account"], {})
        self.assertIn("balances", out["errors"])
        self.assertEqual(out["pending_orders"], [])


if __name__ == "__main__":
    unittest.main()
