import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'

const read = (p) => fs.readFileSync(path.resolve(p), 'utf-8')

test('用户端壳：UserLayout 带跳转链接、切页焦点与 5 个账户中心子路由', () => {
  const layout = read('src/layouts/UserLayout.vue')
  const router = read('src/router/index.ts')
  const nav = read('src/config/nav.ts')

  assert.match(layout, /<SkipLink\s*\/>/, 'UserLayout 必须渲染 SkipLink')
  assert.match(layout, /useRouteFocus\(\)/, 'UserLayout 必须接入切页焦点')
  assert.match(
    layout,
    /<main[\s\S]{0,120}id="main-content"[\s\S]{0,120}tabindex="-1"/,
    'UserLayout 主内容区必须可聚焦',
  )
  assert.match(layout, /v-for="item in userNav"/, 'UserLayout 侧栏必须渲染 userNav')

  for (const p of ['', 'portfolio', 'notifications', 'security', 'profile']) {
    const full = `/user${p ? `/${p}` : ''}`
    assert.ok(nav.includes(`path: '${full}'`), `userNav 缺少 ${full}`)
  }
  for (const c of [
    'UserOverviewPanel',
    'UserPortfolioPanel',
    'UserNotificationsPanel',
    'UserSecurityPanel',
    'UserProfilePanel',
  ]) {
    assert.ok(fs.existsSync(path.resolve(`src/views/user/${c}.vue`)), `缺少面板 ${c}.vue`)
    assert.ok(router.includes(`${c}.vue`), `路由未挂载 ${c}`)
  }
})

test('角色导航：superadmin 专属项按角色裁剪，路由守卫校验角色', () => {
  const nav = read('src/config/nav.ts')
  const router = read('src/router/index.ts')
  const adminLayout = read('src/layouts/AdminLayout.vue')

  assert.match(nav, /superadminOnly\?: boolean/)
  assert.match(nav, /key: 'admin-backup'[\s\S]{0,400}superadminOnly: true/)
  assert.match(nav, /export function adminGroupsFor\(isSuperadmin: boolean\)/)
  assert.match(router, /meta: \{ superadminOnly: true \}/)
  assert.match(router, /to\.meta\.superadminOnly && !auth\.isSuperadmin/)
  assert.match(adminLayout, /adminGroupsFor\(auth\.isSuperadmin\)/)
  assert.doesNotMatch(adminLayout, /v-for="g in adminGroups"/, '后台导航必须使用按角色裁剪后的列表')
})

test('顶部栏与移动端底栏按登录态切换登录 / 账户中心 / 管理后台', () => {
  const topbar = read('src/components/dashboard/TopBar.vue')
  const tabbar = read('src/components/dashboard/MobileTabBar.vue')

  assert.match(topbar, /userAuth\.isAuthenticated/)
  assert.match(topbar, /to="\/user\/login"/)
  assert.match(topbar, /to="\/user"/)
  assert.match(topbar, /to="\/admin\/agent"/)
  assert.match(topbar, /userAuth\.logout\(\)/)
  assert.match(tabbar, /userAuth\.isAuthenticated \? '\/user' : '\/user\/login'/)
})
