# Setup 分层归因：埋点修复与基线

状态：已实现（2026-12-27）
范围：`scripts/trader/position_exit.py`、`astra_backend/agent/tools_trace.py`、
新增 `scripts/ledger/setup_attribution.py`、`scripts/ledger/backfill_setup_type.py`

## 一、为什么先做这一步

原计划是"按 setup 分层统计战绩"，但排查发现分层标签在源头就是空的，任何统计层
建上去都是空转。三处实测证据：

| 数据源 | 平仓行 | 带 setup 标签 | 带 `net_pnl` | 带 `mfe_r` |
|---|---|---|---|---|
| `position_lifecycle`（astra_trace.db） | 51 | **0** | **5** | 47 |
| `trading_ledger.json` | 157 | 43 | 157 | 0 |
| 台账 ⨝ `closed_trade_evidence.json`（`evidence_join`） | 157 | 43 | 157 | 43 |

根因：`position_exit.py` 建仓时只把 `dual_engine_setup` / 命题卡 `setup_type` 写进
`entry_setup_type`，而这两处实测全为空；`strategy_tag`（真正带六个 setup 标签的那个字段）
根本没被读过 ⇒ `tools_trace` 的 `by_setup` 全部塌进 `legacy`。

## 二、已做

1. `position_exit.py`：新增 `entry_setup_label()`，按 `dual_engine_setup` → 命题卡
   `setup_type` → 六 setup 标签 → `ai_discretionary` 的顺序推导归属。
   关键取舍：**观望时 `strategy_tag` 会被兜底成"顺势回踩/阻力抛压"**，直接写会让
   AI 主观单冒充 setup 战绩；故只在命中六标签时才认，其余明确标 `ai_discretionary`。
2. `tools_trace.py`：`by_setup_type` 增补胜率、盈亏因子、平均 MFE/MAE 与
   `pnl_sample` / `conclusive`（`SETUP_MIN_SAMPLE=20`）。**胜率分母只算真有
   `net_pnl` 的行** —— 该表空值占 46/51，按 0 计入会把"没记录"算成"亏了"。
3. `backfill_setup_type.py`：用证据表的 `strategy_tag` 按 `position_uid` 精确回填
   历史 `entry_setup_type`（只写空值，可重复执行；实测回填 51 行）。
4. `setup_attribution.py`：以"台账 ⨝ 证据"为源，按 setup 与 setup×体制 两个维度
   核算净盈亏/胜率/PF/MFE/MAE，附 `insufficient` 诚实披露。

## 三、基线（43 笔带标签，2026-12-27）

| setup | n | 胜率 | PF | 净 PnL | 均MFE | 均MAE | 可下结论 |
|---|---|---|---|---|---|---|---|
| 顺势回踩 | 21 | 42.9% | 1.03 | +2.68U | 0.60R | -0.28R | 是 |
| 阻力抛压 | 14 | 50.0% | 2.23 | +87.30U | 0.42R | -0.34R | 否（<20） |
| 冲高反转 | 6 | 50.0% | 0.83 | -7.84U | 0.35R | -0.12R | 否 |
| 动量突破 | 2 | 50.0% | 1.15 | +0.33U | 0.26R | -0.34R | 否 |
| 无标签（历史） | 114 | 54.4% | 1.58 | +514.31U | — | — | 是 |

## 四、基线暴露的两件事（比原计划更该优先）

1. **出场在吐钱，不是入场不行**：顺势回踩 21 笔平均曾浮盈 0.60R、最大浮亏仅 0.28R，
   赔率约 2:1，最终却只落 +2.68U（PF 1.03）。问题在离场兑现，不在入场信号。
   这与 `exit_quality` 的 `give_back_r` 口径一致，应先用现有模块看回吐分布。
2. **体制交叉表方向反直觉**：顺势回踩@BEAR_TREND 6 笔 +18.51U、阻力抛压@CHOP
   （做空）8 笔 +61.22U。样本虽薄，但足以说明"趋势里禁止逆势均值回归"这条闸门
   不能靠直觉拍——先确认 `market_regime` 是建仓时快照还是平仓时重算，否则闸门打错地方。

## 五、下一步（按 ROI）

1. 用 `exit_quality.analyze_exit_quality` 查顺势回踩的回吐/兑现率，定位是 TP1 太近、
   棘轮太松还是时间止损太早。
2. 样本攒到 ≥20 前，不据 `by_setup` 结果动 `strat_enabled` 与权重。
3. regime 闸门与拥挤否决（原计划第 1、2 条）等第 1 项定位完再定参，避免"用错方向的数据调参数"。
