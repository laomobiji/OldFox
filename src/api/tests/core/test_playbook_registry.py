from __future__ import annotations

import pytest

from astra_backend import playbook_registry as pr


def test_playbook_catalog_defaults_and_version_effective_policy(monkeypatch, tmp_path):
    monkeypatch.setenv("ASTRA_DATA_DIR", str(tmp_path))

    reg = pr.load_playbook_registry(root=tmp_path)
    pb = reg["playbooks"]
    assert pb["S4_DONCHIAN_BREAKOUT"]["state"] == "ACTIVE"
    assert pb["S5_TREND_PULLBACK"]["state"] == "ACTIVE"
    assert pb["CUSTOM_4H_RULES"]["state"] == "ACTIVE"
    assert pb["shock_confirm_fade"]["state"] == "SHADOW_ONLY"
    assert pb["shock_continuation"]["state"] == "SHADOW_ONLY"
    assert pb["wide_range_repricing"]["state"] == "SHADOW_ONLY"

    pol_default = pr.effective_playbook_policy(root=tmp_path)
    assert pol_default["S4_DONCHIAN_BREAKOUT"]["shadow_only"] is False
    assert pol_default["S4_DONCHIAN_BREAKOUT"]["risk_multiplier"] == pytest.approx(1.0)
    assert pol_default["shock_confirm_fade"]["shadow_only"] is True
    assert pol_default["shock_confirm_fade"]["risk_multiplier"] == 0.0

    # Version toggles promote experimental/range playbooks cleanly to CANARY (0.5x) without touching disk
    pol_ver = pr.effective_playbook_policy(
        {
            "allow_experimental_playbooks": True,
            "include_range_repricing": True,
            "playbook_overrides": {"CUSTOM_4H_RULES": "disabled"},
        },
        root=tmp_path,
    )
    assert pol_ver["shock_confirm_fade"]["state"] == "CANARY"
    assert pol_ver["shock_confirm_fade"]["shadow_only"] is False
    assert pol_ver["shock_confirm_fade"]["risk_multiplier"] == pytest.approx(0.25)
    assert pol_ver["wide_range_repricing"]["state"] == "CANARY"
    assert pol_ver["CUSTOM_4H_RULES"]["disabled"] is True
    assert pol_ver["CUSTOM_4H_RULES"]["risk_multiplier"] == 0.0


def test_promotion_gate_blocks_unverified_jump_and_permits_after_evidence(monkeypatch, tmp_path):
    monkeypatch.setenv("ASTRA_DATA_DIR", str(tmp_path))

    # Experimental playbook starts SHADOW_ONLY: cannot jump directly to ACTIVE or CANARY without sample & positive expectancy
    gate_canary = pr.evaluate_playbook_promotion_gate("shock_confirm_fade", "CANARY", root=tmp_path)
    assert gate_canary["allowed"] is False
    assert gate_canary["blockers"]

    gate_active = pr.evaluate_playbook_promotion_gate("shock_confirm_fade", "ACTIVE", root=tmp_path)
    assert gate_active["allowed"] is False

    # Downgrade / Demote always allowed
    gate_demote = pr.evaluate_playbook_promotion_gate("S4_DONCHIAN_BREAKOUT", "DEMOTED", root=tmp_path)
    assert gate_demote["allowed"] is True

    # Feed >=25 positive shadow trades (with realistic notional & gross bps) -> CANARY promotion unlocks
    pos_shadow = [
        {
            "playbook": "shock_confirm_fade",
            "entry_price": 100.0,
            "contracts": 10.0,
            "ct_val": 1.0,
            "gross_pnl": 12.8,
            "net_pnl": 12.0,
            "fee": 0.8,
        }
        for _ in range(26)
    ]
    gate_canary_ok = pr.evaluate_playbook_promotion_gate(
        "shock_confirm_fade", "CANARY", root=tmp_path, shadow_trades=pos_shadow,
    )
    assert gate_canary_ok["allowed"] is True

    # Direct SHADOW_ONLY -> ACTIVE still blocked (must stage via CANARY first)
    gate_skip = pr.evaluate_playbook_promotion_gate(
        "shock_confirm_fade", "ACTIVE", root=tmp_path, shadow_trades=pos_shadow,
    )
    assert gate_skip["allowed"] is False
    assert any("CANARY" in b for b in gate_skip["blockers"])

    # Move to CANARY first, then verify scorecard shows live/shadow blend & Bayesian weight
    saved = pr.save_playbook_override("shock_confirm_fade", state="CANARY", weight=0.8, note="shadow pass", root=tmp_path)
    assert saved["state"] == "CANARY"
    assert saved["weight"] == pytest.approx(0.8)

    scorecard = pr.compute_playbook_scorecards(root=tmp_path, shadow_trades=pos_shadow)
    cards = {c["playbook"]: c for c in scorecard["playbooks"]}
    assert cards["shock_confirm_fade"]["shadow_trades"] == 26
    assert cards["shock_confirm_fade"]["bayesian_win_rate"] > 0.8
    assert cards["shock_confirm_fade"]["bayesian_weight"] > 0.7
