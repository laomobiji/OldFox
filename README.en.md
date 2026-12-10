<div align="center">

# AstraQuant · Gate Edition

**Self-Hosted 24/7 Gate.io V4 USDT-M Perpetual AI Quant Workstation**

[English](README.en.md) · [简体中文](README.md) · [Live Demo](https://gate.astraquant.top/) · [20% Fee Rebate](https://www.gate.com/share/LAOMOBIJ) · [TradeSkill CLI](https://tradeskill.si/en/exchanges/gate.html)

</div>

---

## Overview

**AstraQuant Gate Edition** is the dedicated single-venue distribution built specifically for **Gate.io V4 USDT-Settled Perpetual Futures** (`BTC_USDT`, `ETH_USDT`, `SOL_USDT`, ...):

- **Native Gate V4 Signed REST & Public Data**: HMAC-SHA512 request signing (`id_string` precision safe), Gate `contract_stats` derivatives telemetry, and 7-tier quantitative factor scoring.
- **Independent Trigger SL/TP Protection**: Synthetic OCO lifecycle over Gate `/api/v4/futures/usdt/price_orders` with native amend, orphan-order sweep on `close_position`, and instant post-fill protective mounting.
- **Zero Cross-Venue Leakage**: Clean standalone codebase targeting `api.gateio.ws` (Live) and `fx-api-testnet.gateio.ws` (Sandbox), with optional `ASTRA_STRICT_PROMO_MODE=1` clean mode.

## Quick Start

```bash
git clone https://github.com/laomobiji/AstraQuant-gate.git
cd AstraQuant-gate
cp backend/env.example backend/.env
# Configure Gate API Key/Secret (2-key auth, no passphrase needed) + LLM key in backend/.env
docker compose up -d --build
```

## Official Gate Invitation & Compliance Attribution

- **New Account 20% Fee Rebate**: Register via [gate.com/share/LAOMOBIJ](https://www.gate.com/share/LAOMOBIJ) (`LAOMOBIJ`)
- **Opt-In Channel Attribution**: Orders attach `X-Gate-Channel-Id` **only** when explicitly enabled by the operator and `ASTRA_GATE_CHANNEL_ID` is configured.

## Sister Project: TradeSkill CLI & Illustrated Setup Guide

- **Gate CLI & Research Skills**: [TradeSkill Gate Hub](https://tradeskill.si/en/exchanges/gate.html) ([`0xethanq/crypto-trading-skills`](https://github.com/0xethanq/crypto-trading-skills)) — Official keyless market intelligence & risk audit skills for Claude Code, Cursor, and Codex.
- **Step-by-Step Setup & Rebate Walkthrough**: [24/7 Gate AI Trading Bot Guide](https://tradeskill.si/en/guides/astraquant-247-gate-ai-trading-bot.html) · [Rebate Calculator](https://tradeskill.si/en/rebates.html?venue=gate)
