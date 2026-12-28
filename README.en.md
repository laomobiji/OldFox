<div align="center">

# OldFox · Gate Edition

**Self-Hosted 24/7 Gate.io V4 USDT-M Perpetual AI Quant Workstation**

**v1.0.3** · [简体中文](README.md) · **English** · [Gate 20% Fee Rebate](https://www.gatesee.com/share/LAOMOBIJ)

</div>

---

## What it is

**OldFox** is a single-venue, self-hosted live trading workstation for **Gate.io V4 USDT-settled perpetual futures** (`BTC_USDT`, `ETH_USDT`, `SOL_USDT`, ...). One process runs the whole chain:

**market data & seven-tier factors → multi-seat AI council → hard risk gates → Gate V4 execution with exchange-side protective legs → trade ledger & strategy review**

Open `http://127.0.0.1:8080` and you land on the **Trading Cockpit** (`/cockpit`) by default: one HUD for account risk, signal network, active positions and the latest AI market thesis, with one-click access to the live dashboard, AI decisions, strategy review and trade ledger.

The repository also ships a standalone **promo website** (`src/web/site`) for product presentation and deployment guidance.

## Highlights

- **Trading Cockpit (default landing page)**: fox status globe + risk level, equity and daily PnL, signal network, active positions, tail logs and market thesis, plus self-check, refresh and quick links to AI decisions / ledger / workbench.
- **Native Gate V4 plumbing**: HMAC-SHA512 signing with `id_string` precision safety; `api.gateio.ws` for live and `fx-api-testnet.gateio.ws` for sandbox, with zero cross-venue state leakage.
- **Synthetic OCO protection**: full TP/SL lifecycle over `/api/v4/futures/usdt/price_orders`, including native `amend`, TP1/TP2 scale-out legs and instant post-fill mounting.
- **30-second cloud protection watchdog**: an independent loop verifies coverage and expiry, renews strictly replace-then-cancel, sweeps orphan legs after a position goes flat, and repairs gaps automatically.
- **Multi-seat AI council**: trend, momentum, quant and CIO seats vote independently, then consolidate into a final action with confidence; models and reasoning effort are configurable per seat.
- **Seven-tier quant factor matrix**: all 20 trading symbols expand trend, momentum, volatility, structure, positioning and derivatives factors, sourced from Gate public endpoints and local computation.
- **Live dashboard & AI decision stream**: K-line workstation with indicators, positions and open-order panels, and per-cycle AI rationale / action / confidence / risk-gate status.
- **Strategy review & self-evolution**: post-trade attribution, risk audit, cadence audit and momentum analysis over closed samples, distilled into reusable experience rules.
- **Trade ledger**: entry/exit averages, fees and funding netted out, holding time, exit attribution (take-profit, stop-out, scale-out, AI close) and CSV export.
- **Risk gates**: confidence floor, per-trade risk budget, same-direction cap, margin usage cap, daily MTM circuit breaker and leverage ceiling — all hot-configurable at runtime.
- **Two themes & multi-entry console**: light by default (minimal white + fox orange), one-click dark; includes user center, admin console and built-in docs.
- **Promo website**: a separate static site covering highlights, terminal demo, workflow, deployment and FAQ.

## Screenshots

| Promo website | Trading Cockpit (default) |
|---|---|
| ![Website](src/api/docs/images/v101_website.png) | ![Cockpit](src/api/docs/images/v101_cockpit_en.png) |

| Live dashboard | AI decisions |
|---|---|
| ![Dashboard](src/api/docs/images/v101_dashboard_en.png) | ![Decisions](src/api/docs/images/v101_decisions_en.png) |

| Strategy review | Trade ledger |
|---|---|
| ![Review](src/api/docs/images/v101_review_en.png) | ![Ledger](src/api/docs/images/v101_ledger_en.png) |

## Quick Start

### Docker (recommended)

```bash
git clone https://github.com/laomobiji/OldFox.git
cd OldFox
cp src/api/env.example src/api/.env
# Fill in Gate API credentials and your LLM configuration
docker compose up -d --build
```

### Windows host

```powershell
git clone https://github.com/laomobiji/OldFox.git
cd OldFox
copy src\api\env.example src\api\.env
# Edit src\api\.env, then start
.\start.ps1
```

### Promo website (optional)

```bash
cd src/web
npm install
npm run dev:website   # dev preview at http://127.0.0.1:5180/
npm run build:website # static output in src/web/dist-website/
```

> Building the frontend requires Node.js ≥ 24 (see `engines` in `src/web/package.json`).

## Routes

| Path | Description |
|---|---|
| `/` | Redirects to `/cockpit` |
| `/cockpit` | Trading Cockpit (default landing page) |
| `/trading` | Live dashboard / K-line workstation |
| `/factors` | AI decision stream |
| `/news` | Market news |
| `/lab` | Strategy review & experience rules |
| `/history` | Trade ledger (CSV export) |
| `/docs` | Built-in documentation |
| `/user` | User center (auth, accounts, notifications, security) |
| `/admin` | Admin console (strategy, risk, models, seats, backups, ...) |

## Minimal configuration

The only mandatory entries in `src/api/.env`:

```dotenv
# Gate V4 — two-key auth, no passphrase (live)
GATE_LIVE_API_KEY=...
GATE_LIVE_SECRET_KEY=...
ASTRA_GATE_ENV=live            # demo = sandbox; use GATE_SANDBOX_API_KEY / GATE_SANDBOX_SECRET_KEY

# Any OpenAI-compatible Chat Completions provider
LLM_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
LLM_API_KEY=...
LLM_MODEL=your-model-id
```

Every other risk parameter (confidence floor, per-trade risk ratio, same-direction cap, margin usage cap, daily loss breaker, max leverage) is editable at runtime in the admin console — no restart required. Once the API is up, `GET /api/v1/health` reports the version and credential status.

## Official Gate invitation & compliance attribution

- **20% fee rebate for new accounts**: [gatesee.com/share/LAOMOBIJ](https://www.gatesee.com/share/LAOMOBIJ) (code `LAOMOBIJ`)
- **Opt-in channel attribution**: orders attach `X-Gate-Channel-Id` **only** when explicitly enabled by the operator and `ASTRA_GATE_CHANNEL_ID` is configured. Off by default.

## Risk notice

This is a self-hosted trading tool, not investment advice. Perpetual futures are leveraged and you can lose your entire balance. Run the full flow in sandbox (`ASTRA_GATE_ENV=demo`) and make sure stop-loss coverage stays at 100% before going live.

## License

See [LICENSE](LICENSE) (GNU AGPL-3.0 + Commons Clause v1.0 + Anti-Scam addendum).
