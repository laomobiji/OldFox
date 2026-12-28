<div align="center">

# 老狐狸 OldFox · Gate 专版

**自托管 7×24 Gate.io V4 USDT 永续合约 AI 量化决策与控制终端**

**v1.0.3** · **简体中文** · [English](README.en.md) · [Gate 官方 20% 返佣通道](https://www.gatesee.com/share/LAOMOBIJ)

</div>

---

## 它是什么

**老狐狸 OldFox** 是面向 **Gate.io V4 USDT 本位永续合约**（`BTC_USDT`、`ETH_USDT`、`SOL_USDT` 等）的单所自托管实盘终端。一个进程跑完整条链路：

**行情与七梯队因子 → 多席位 AI 投委会 → 硬风控闸门 → Gate V4 下单与云端保护腿 → 交易台账与策略复盘**

打开 `http://127.0.0.1:8080` 默认进入**交易座舱**（`/cockpit`）：一张 HUD 看全账户风险、信号网络、活动持仓与 AI 主线判断，再一键进入实盘看板、AI 决策、策略复盘与交易台账。

仓库同时包含独立的**官网宣传页**（`src/web/site`），用于对外展示与下载引导。

## 核心能力

- **交易座舱（默认首页）**：狐狸状态球 + 风险等级、总权益与当日盈亏、信号网络、活动持仓、末篇日志与主线判断；支持自检、刷新、直达 AI 决策 / 台账 / 工作台。
- **Gate V4 原生链路**：HMAC-SHA512 直签，优先读取 `id_string` 避免大整数精度截断；实盘走 `api.gateio.ws`，沙盒走 `fx-api-testnet.gateio.ws`，无跨所状态污染。
- **独立价格条件保护（Synthetic OCO）**：基于 `/api/v4/futures/usdt/price_orders` 管理止盈止损双腿，支持原生 `amend`、分批止盈 TP1/TP2 拆腿，以及成交后瞬时补挂。
- **30 秒云端保护看护**：`protection_watchdog` 独立巡检持仓覆盖率与到期时间，先挂后撤地续期，回收平仓后的残留保护腿，缺口自动补齐。
- **多席位 AI 投委会**：趋势 / 动量 / 量化 / CIO 等角色分别表态并汇总为最终动作与置信度，支持按席位配置模型与推理强度。
- **七梯队量化因子矩阵**：20 个交易标的全部展开趋势、动量、波动、结构、筹码与衍生品因子，数据来自 Gate 公开接口与本地计算。
- **实盘看板与 AI 决策流**：K 线工作站、指标叠加、持仓与挂单面板、每轮 AI 决策的理由 / 动作 / 置信度 / 风控拦截状态一览。
- **策略复盘与自进化**：按已平仓样本做战绩归因、风控审查、节奏审计与动能分析，沉淀为可回读的经验规则。
- **交易台账**：开平仓均价、手续费与资金费率净扣、持仓时长、出场归因（止盈 / 止损 / 分批止盈 / AI 主动平仓），支持 CSV 导出。
- **风控闸门**：置信度门禁、单笔风险预算、同向持仓上限、保证金占用上限、单日 MTM 熔断与杠杆上限，全部可在后台热配置。
- **双主题与多端入口**：默认浅色（极简白底 + 狐狸橙）、一键深色；提供用户中心、管理控制台与系统文档。
- **官网宣传页**：独立静态站点，包含核心能力、终端演示、工作流、部署与常见问题，与交易终端分离构建。

## 界面预览

| 官网宣传页 | 交易座舱（默认首页） |
|---|---|
| ![官网宣传页](src/api/docs/images/v101_website.png) | ![交易座舱](src/api/docs/images/v101_cockpit.png) |

| 实盘看板 | AI 决策 |
|---|---|
| ![实盘看板](src/api/docs/images/v101_dashboard.png) | ![AI 决策](src/api/docs/images/v101_decisions.png) |

| 策略复盘 | 交易台账 |
|---|---|
| ![策略复盘](src/api/docs/images/v101_review.png) | ![交易台账](src/api/docs/images/v101_ledger.png) |

## 快速启动

### Docker（推荐）

```bash
git clone https://github.com/laomobiji/OldFox.git
cd OldFox
cp src/api/env.example src/api/.env
# 编辑 src/api/.env：填入 Gate API 凭证与大模型配置
docker compose up -d --build
```

### Windows 本机

```powershell
git clone https://github.com/laomobiji/OldFox.git
cd OldFox
copy src\api\env.example src\api\.env
# 编辑 src\api\.env 后启动
.\start.ps1
```

### 官网宣传页（可选）

```bash
cd src/web
npm install
npm run dev:website   # 开发预览 http://127.0.0.1:5180/
npm run build:website # 产物输出到 src/web/dist-website/
```

> 前端构建需要 Node.js ≥ 24（见 `src/web/package.json` 的 `engines`）。

## 访问入口

| 路径 | 说明 |
|---|---|
| `/` | 自动跳转到 `/cockpit` |
| `/cockpit` | 交易座舱（默认首页） |
| `/trading` | 实盘看板 / K 线工作台 |
| `/factors` | AI 决策时序流 |
| `/news` | 市场快讯 |
| `/lab` | 策略复盘与经验规则 |
| `/history` | 交易台账（CSV 导出） |
| `/docs` | 系统文档 |
| `/user` | 用户中心（登录 / 账户 / 通知 / 安全） |
| `/admin` | 管理控制台（策略、风控、模型、席位、备份等） |

## 最小配置

`src/api/.env` 里真正必须填的只有这几项：

```dotenv
# Gate V4：双钥认证，不需要 Passphrase（实盘）
GATE_LIVE_API_KEY=...
GATE_LIVE_SECRET_KEY=...
ASTRA_GATE_ENV=live            # demo = 沙盒，改用 GATE_SANDBOX_API_KEY / GATE_SANDBOX_SECRET_KEY

# 大模型（任选一个兼容 OpenAI Chat Completions 的供应商）
LLM_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
LLM_API_KEY=...
LLM_MODEL=your-model-id
```

其余风控参数（置信度门禁、单笔风险比例、同向持仓上限、保证金占用上限、日亏熔断、最大杠杆）可在后台热改，无需重启；API 启动后可用 `GET /api/v1/health` 确认版本与凭证状态。

## Gate 官方邀请与合规归因

- **新户 20% 手续费返佣**：[gatesee.com/share/LAOMOBIJ](https://www.gatesee.com/share/LAOMOBIJ)（邀请码 `LAOMOBIJ`）
- **可选渠道归因**：仅当管理员显式开启且配置 `ASTRA_GATE_CHANNEL_ID` 时，下单请求头才附带 `X-Gate-Channel-Id`；默认完全关闭。

## 风险声明

本项目是自托管交易工具，不构成投资建议。永续合约带杠杆，可能损失全部本金。上线实盘前请先在沙盒（`ASTRA_GATE_ENV=demo`）跑通完整流程，并确认止损保护覆盖率始终为 100%。

## 许可证

见 [LICENSE](LICENSE)（GNU AGPL-3.0 + Commons Clause v1.0 + Anti-Scam 附加条款）。
