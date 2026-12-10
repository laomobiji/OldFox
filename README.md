<div align="center">

# AstraQuant · Gate 专版

**自托管 7×24 Gate.io V4 USDT 永续合约 AI 量化决策与控制终端**

**简体中文** · [English](README.en.md) · [在线演示](https://gate.astraquant.top/) · [Gate 官方 20% 返佣通道](https://www.gatewebsite.com/share/LAOMOBIJ) · [TradeSkill 技能库](https://tradeskill.si/exchanges/gate.html)

</div>

---

## 核心特性

**AstraQuant Gate 专版** 为 **Gate.io V4 USDT 本位永续合约**（`BTC_USDT`、`ETH_USDT`、`SOL_USDT` 等）独立打造，单所单一状态机零交叉污染：

- **Gate V4 原生签名与行情链路**：HMAC-SHA512 请求直签（严格优先读取 `id_string` 防大整数精度截断），原生集成 `contract_stats` 多空比/持仓量序列与 7 梯队量化因子。
- **独立价格条件触发保护（Synthetic OCO）**：基于 Gate `/api/v4/futures/usdt/price_orders` 完整管理止盈止损双腿，支持原生 `amend`、市价入场成交后瞬时补挂保护以及平仓清孤儿挂单。
- **双钥极简接入与合规严格模式**：Gate V4 仅需 `API Key + Secret Key`（无需 Passphrase）；支持 `ASTRA_STRICT_PROMO_MODE=1` 一键隐藏全部推广链接便于纯净截图演示。

## 快速启动

```bash
git clone https://github.com/laomobiji/AstraQuant-gate.git
cd AstraQuant-gate
cp backend/env.example backend/.env
# 编辑 backend/.env 填入 Gate 沙盒/实盘 API Key & Secret 与大模型配置
docker compose up -d --build
```

## Gate 官方邀请与自愿渠道归因说明

- **Gate 新户 20% 手续费返佣**：[gatewebsite.com/share/LAOMOBIJ](https://www.gatewebsite.com/share/LAOMOBIJ) · [国际站备用](https://www.gate.com/share/LAOMOBIJ)（邀请码 `LAOMOBIJ`）
- **自愿渠道归因**：仅当管理员显式开启渠道归因且配置 `ASTRA_GATE_CHANNEL_ID` 时，写单请求头才附带 `X-Gate-Channel-Id`。

## 姊妹开源技能库：TradeSkill（AI IDE 技能 & 图解教程）

- **Gate 免密投研与 CLI 技能**：[TradeSkill Gate 专区](https://tradeskill.si/exchanges/gate.html)（[`0xethanq/crypto-trading-skills`](https://github.com/0xethanq/crypto-trading-skills)），支持直接在 Claude Code / Cursor / Codex 对话看盘与查风险。
- **专版部署与 20% 返佣指南**：[7×24 Gate AI 量化终端指南](https://tradeskill.si/guides/astraquant-247-gate-ai-trading-bot.html) · [费率返佣计算器](https://tradeskill.si/rebates.html?venue=gate)
