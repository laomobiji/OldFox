---
description: 改动 src/web 下的界面、样式、组件、动效、文案排版前，先按本表加载对应 skill，并遵守老狐狸的设计令牌与测试约束
globs: src/web/src/**/*.vue,src/web/src/**/*.ts,src/web/src/styles/**,src/web/site/**
alwaysApply: true
---

# 界面与设计：先加载 skill，再动手

任何涉及界面（`.vue`、`styles/`、`components/`、`views/`、`site/`）的改动，**先读对应 SKILL.md 再写代码**，不要凭感觉优化。

## skill 路由

| 任务 | 先读 |
|---|---|
| 整个页面/流程体检、要一份分级问题清单 | `.trae/skills/better-interface/SKILL.md`（它会分发到下面几个） |
| 圆角、阴影、描边、图标状态、表面层次 | `.trae/skills/better-ui/SKILL.md` |
| 分组对齐、栅格、响应式断点、中英文变长后的布局 | `.trae/skills/better-layout/SKILL.md` |
| 字阶、行高、换行、标点、数字对齐 | `.trae/skills/better-typography/SKILL.md` |
| 配色、语义色、对比度、CVD 可辨性 | `.trae/skills/better-colors/SKILL.md` |
| 键盘焦点、ARIA、可访问名、表单、读屏播报 | `.trae/skills/better-accessibility/SKILL.md` |
| 审本次分支/未提交改动引入的界面回归 | `.trae/skills/interface-review/SKILL.md` |
| 320–1920 宽度批量扫横向溢出（需 Playwright，没装就走 `no-browser.md` 的静态推演） | `.trae/skills/viewport-audit/SKILL.md` |
| 对着代码过一遍 UX/无障碍合规清单 | `.trae/skills/web-design-guidelines/SKILL.md` + `references/command.md` |
| 从零做新页面、落地页视觉方向（**只用于 `site/` 与全新页面**） | `.trae/skills/frontend-design/SKILL.md` |
| 动效选型与缓动、时长 | `.trae/skills/ui-motion-effects/SKILL.md` |

`better-write`/文案类建议对齐 `src/web/src/locales/` 的 zh + en 两套，别只改中文。

## 本项目硬约束（skill 的建议与此冲突时，以此为准）

1. **Vue 3.5 SFC + TypeScript + Vite**，不是 React。skill 里的 React/JSX/Next、`tailwind.config` 示例一律翻译成本项目写法，不新增依赖、不新增构建配置。
2. **只用 `src/web/src/styles/tokens.css` 里的令牌**：颜色 `--ds-*`、圆角 `--r-*`/`--ds-radius-*`、间距 `--ds-space-*` / `--sp-*`、字阶走既有 scale。不写死 px 色值和半径，不写行内 `style`（`inlineStyleTokenBypass`、`radiusToken`、`spacingScale`、`typeScale`、`semanticColorTokensAndCvd`、`transitionToken` 这些测试会拦）。
3. **Tailwind v4**：样式写在 class 或既有 CSS 层（`base.css` / `components.css` / `admin-workbench.css`）里，不引入 `<style>` 里的新硬编码值，不制造 dead CSS（`deadCss`、`deadUtilities` 会拦）。
4. **双主题**：任何颜色改动必须浅色和深色都验一遍，告警/涨跌语义色不得偏离既有契约（`statToneContract`）。
5. **i18n**：界面文案不许硬编码中文（`hardcodedChineseUiText`、`componentChineseCopy` 会拦），一律走 `locales/zh|en`。
6. **无障碍是既有资产不是新需求**：`SkipLink`、`BaseDrawer`/`BaseDialog` 焦点陷阱、`useRovingTabs`、`BaseLoadingAnnounce` 已有的，别绕开重写。
7. **不许改删 `src/web/tests/` 下任何测试**来让改动"通过"。改完必须 `npm run typecheck` 与 `node --test` 全绿。
8. 审稿类 skill 先出**报告**再改代码；不要在一次提交里混入跨领域（排版+动效+布局）的大改。

## 动线与顺序

基线（改动前先跑一遍，坏的要先报）：
`cd src/web && npm run typecheck && node --test`

优化顺序固定：**可访问性与功能性缺陷 → 响应式破版 → 排版/间距/圆角一致性 → 视觉细节 → 动效**。每完成一档跑一次测试，通过后再进下一档。
