#!/usr/bin/env node
/**
 * yuanbao_login.js — 腾讯元宝登录态获取脚本（tencent-video-music skill 配套）
 *
 * 功能：
 *  1. 用 Playwright 打开 yuanbao.tencent.com 登录页（headful 小窗，可扫码或手机号+验证码）
 *  2. 登录成功后自动提取 .tencent.com 域下的 hy_user / hy_token / hy_source cookie
 *  3. 写回两处配置：
 *     a) wxchannels-down 的 accounts.json（account-manager.upsertAccount 格式）
 *     b) media-parser 的 .env（YUANBAO_COOKIE=...）
 *  4. 自验：带 Origin/Referer 调元宝 get_parse_result 接口，确认 cookie 有效
 *
 * 用法：
 *   node yuanbao_login.js                 # 交互式：弹出浏览器，人工完成登录
 *   node yuanbao_login.js --headless      # 尝试无头（仅手机号+验证码通道可用时才行）
 *   node yuanbao_login.js --skip-verify   # 跳过接口验证
 *
 * 依赖：playwright（npm 全局或本地）、chromium
 */

const fs = require("fs");
const path = require("path");
const os = require("os");
// playwright 解析顺序：本地 node_modules → 全局 @playwright/cli 内嵌 → 报错
function loadPlaywright() {
  const appdata = process.env.APPDATA || path.join(os.homedir(), "AppData", "Roaming");
  try { return require("playwright"); } catch {}
  try { return require(path.join(appdata, "npm/node_modules/@playwright/cli/node_modules/playwright")); } catch {}
  try { return require("playwright-core"); } catch {}
  try { return require(path.join(appdata, "npm/node_modules/@playwright/cli/node_modules/playwright-core")); } catch {}
  console.error("[yuanbao_login] 找不到 playwright，请先: npm i -g playwright 或本地 npm i playwright");
  process.exit(1);
}
const { chromium } = loadPlaywright();

const ARGS = process.argv.slice(2);
const HEADLESS = ARGS.includes("--headless");
const SKIP_VERIFY = ARGS.includes("--skip-verify");

// ── 配置路径 ──
const WX_DIR = process.env.TVM_WXCHANNELS_DIR || path.join(os.homedir(), "WorkBuddy", "2026-12-23-20-23-23", "wxchannels-down");
const ACCOUNTS_PATH = path.join(WX_DIR, "accounts.json");
const MP_DIR = process.env.TVM_MEDIA_PARSER_DIR || path.join(os.homedir(), "WorkBuddy", "2026-12-23-23-51-52", "tools", "media-parser");
const ENV_PATH = path.join(MP_DIR, ".env");

const LOGIN_URL = "https://yuanbao.tencent.com/";
const COOKIE_NAMES = ["hy_user", "hy_token", "hy_source"];

function log(msg) { console.log(`[yuanbao_login] ${msg}`); }

async function main() {
  log(HEADLESS ? "无头模式启动（注意：若元宝只支持扫码登录，无头模式无法完成，请改 headful）" : "弹出浏览器窗口，请在窗口内完成登录（扫码 / 手机号+验证码均可）");

  const browser = await chromium.launch({
    headless: HEADLESS,
    channel: "chrome",          // 优先本机 Chrome，登录态风控更友好；失败自动退回内置 chromium
    args: ["--window-size=520,760"],
  }).catch(() => chromium.launch({ headless: HEADLESS, args: ["--window-size=520,760"] }));

  const ctx = await browser.newContext({ viewport: { width: 500, height: 720 } });
  const page = await ctx.newPage();
  await page.goto(LOGIN_URL, { waitUntil: "domcontentloaded" });

  // 尝试点出「手机号登录」入口（存在才点，不存在就留给用户手动选）
  try {
    const phoneTab = page.locator('text=/手机号|短信登录|验证码登录/').first();
    if (await phoneTab.isVisible({ timeout: 3000 })) {
      await phoneTab.click();
      log("已自动点击「手机号/验证码登录」入口");
    }
  } catch { /* 没找到就不管，用户手动处理 */ }

  // 等登录成功：元宝登录后会出现 hy_user cookie
  log("等待登录完成（最长 5 分钟，登录成功后窗口自动关闭）…");
  let cookies = null;
  const deadline = Date.now() + 5 * 60 * 1000;
  while (Date.now() < deadline) {
    const cur = await ctx.cookies("https://yuanbao.tencent.com");
    const got = cur.filter(c => COOKIE_NAMES.includes(c.name));
    const names = new Set(got.map(c => c.name));
    if (names.has("hy_user") && names.has("hy_token")) { cookies = got; break; }
    await page.waitForTimeout(1500);
  }
  await browser.close();

  if (!cookies) {
    console.error("[yuanbao_login] 超时未拿到 hy_user/hy_token，登录未完成。重跑本脚本再试一次。");
    process.exit(1);
  }

  const cookieStr = cookies.map(c => `${c.name}=${c.value}`).join("; ");
  const userId = (cookies.find(c => c.name === "hy_user") || {}).value || "unknown";
  log(`登录态获取成功 userId=${userId}`);

  if (SKIP_VERIFY) {
    log("--skip-verify 跳过接口验证，直接写入配置");
  } else {
    const ok = await verifyCookie(cookieStr);
    if (!ok) {
      console.error("[yuanbao_login] cookie 接口验证未通过（可能是网络/代理问题），仍会写入但建议重跑验证");
    }
  }

  // ── 写 accounts.json ──
  const acc = JSON.parse(fs.readFileSync(ACCOUNTS_PATH, "utf-8"));
  const existing = acc.accounts.find(a => a.cookie && a.cookie.includes(`hy_user=${userId}`));
  if (existing) {
    existing.cookie = cookieStr;
    log(`accounts.json：更新已有账号 ${existing.id}`);
  } else {
    acc.accounts.push({
      id: `acc_${userId.slice(0, 8)}`,
      userId,
      nickname: `元宝账号_${userId.slice(0, 8)}`,
      cookie: cookieStr,
      addedAt: new Date().toISOString(),
    });
    log(`accounts.json：新增账号 acc_${userId.slice(0, 8)}（现共 ${acc.accounts.length} 个账号）`);
  }
  fs.writeFileSync(ACCOUNTS_PATH, JSON.stringify(acc, null, 2));

  // ── 写 media-parser .env ──
  let env = fs.readFileSync(ENV_PATH, "utf-8");
  if (/^YUANBAO_COOKIE=/m.test(env)) {
    env = env.replace(/^YUANBAO_COOKIE=.*$/m, `YUANBAO_COOKIE=${cookieStr}`);
  } else {
    env += `\nYUANBAO_COOKIE=${cookieStr}\n`;
  }
  fs.writeFileSync(ENV_PATH, env);
  log("media-parser .env 已更新 YUANBAO_COOKIE");

  log("⚠️ 提醒：accounts.json 不热加载，wxchannels-down 需重启（taskkill //F //IM node.exe 后重跑 server.js）；media-parser 同理需重启 python app.py");
  log("全部完成 ✅");
}

async function verifyCookie(cookieStr) {
  try {
    const res = await fetch("https://yuanbao.tencent.com/api/weixin/get_parse_result", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Origin": "https://yuanbao.tencent.com",
        "Referer": "https://yuanbao.tencent.com/",
        "Cookie": cookieStr,
      },
      body: JSON.stringify({ type: "video_channel_url", url: "https://weixin.qq.com/sph/test", scene: 1 }),
    });
    const j = await res.json();
    // code=0 或 20001(token无效) 之外基本都算通；这里只看能不能正常返回 JSON
    log(`接口验证返回 code=${j.code} msg=${j.msg}`);
    return j.code === 0 || j.msg === "success";
  } catch (e) {
    log(`接口验证异常：${e.message}`);
    return false;
  }
}

main().catch(e => { console.error("[yuanbao_login] 异常退出：", e); process.exit(1); });
