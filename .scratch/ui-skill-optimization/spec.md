# 用 UI skill 优化老狐狸界面（spec）

Status: ready-for-agent

## 目标

用 `.trae/skills/` 下新装的 UI skill，对老狐狸的前端做一轮**有据可依**的界面体检与修复。产出是可复现的分级问题清单 + 分批落地的改动，不是"重做一套视觉"。

## 范围（按优先级，一次只做一个面）

1. `dashboard` 实盘看板：`KpiRibbon`、`ChartWorkstation`、`PositionsOrdersPanel`、`TrajectoryPanel`、`CouncilVerdictRail`
2. 后台控制台：`src/views/admin/**`，尤其 `StrategyCenterPage`、`LlmPage`、`SecurityPage`
3. 台账与复盘：`LedgerView`、`EvolutionView`、`MatrixView`
4. 落地页：`src/web/site/**`（唯一允许用 `frontend-design` 定视觉方向的地方）

不在范围内：`@media` 之外的全局重写、更换组件库、改 `tokens.css` 的既有命名、任何后端与交易逻辑。

## 执行步骤

### 0. 基线

```bash
cd src/web
npm run typecheck
node --test 2>&1 | tail -30
```

有失败先记下来报给我，别边修边掩盖。

### 1. 体检（只出报告，不改代码）

- 读 `.trae/skills/better-interface/SKILL.md`，对上面第 1 个面做跨领域审稿，产出一份分级报告：
  - `Blocker`：功能性、可访问性触发器（键盘走不到、焦点丢失、对比度不达 WCAG AA、目标 <24px）、窄屏破版
  - `Should`：排版与间距不一致、圆角/阴影不统一、数字未等宽对齐、中英混排换行
  - `Nice`：视觉细节、动效节奏
- 每条必须带 `文件:行` 与证据（触发的是哪条规则），不许写"感觉不好看"。
- 跨领域的细分判断分别引用 `better-a11y / better-layout / better-typography / better-colors / better-ui`，不要自己造规则。

### 2. 合规扫描（只出报告）

- 读 `.trae/skills/web-design-guidelines/SKILL.md`，按其 `file:line` 格式对 `src/web/src/components/**` 与 `src/web/src/views/**` 出一遍清单。
- 与第 1 步重合的合并去重；冲突的以本项目 `docs/` 与 `tokens.css` 的既有约定为准。

### 3. 响应式（二选一）

- 装了 Playwright：读 `viewport-audit/SKILL.md`，对 `vite dev` 起的 `/#/` 各 route 跑 `sweep.mjs`，320→1920 记横向溢出区间。
- 没装：读 `viewport-audit/no-browser.md`，用静态推演只报"确定性"结论（固定 px 宽、`nowrap` 长文本、无 `flex-wrap` 的行、固定列数栅格、无滚动祖先的 `<table>`/`<pre>`）。

### 4. 修（分档提交，逐档验证）

顺序：Blocker → 响应式破版 → Should → Nice。每档：

1. 只改该档的问题，改动落在既有组件与既有 CSS 层里；
2. 用项目令牌（`--ds-*` / `--r-*` / `--sp-*`），浅色+深色都验；
3. 文案改动同步 `locales/zh` 与 `locales/en`；
4. `npm run typecheck && node --test` 必须全绿，不许改测试；
5. 一档一个 commit，commit message 写清用了哪个 skill 的哪条规则。

### 5. 收尾

在 `.scratch/ui-skill-optimization/report.md` 汇总：修了什么、依据哪条规则、还剩什么没修及原因（例如需要新依赖、需要产品决策）。

## 完成标准

- 四档报告齐、每条可核对；
- 所有测试通过，typecheck 干净，无新增依赖；
- 没有为了让改动通过而修改或删除 `src/web/tests/` 下的任何断言；
- 深色/浅色两个主题均未出现对比度回退。

## 禁止

- 用 `taste-skill` 式的"重定视觉方向"、换字体、换主色；
- 借优化之名重构路由、状态管理、数据层；
- 绕过 `BaseDialog` / `BaseDrawer` / `useRovingTabs` 另写一套交互。
