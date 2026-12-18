#!/usr/bin/env python3
"""延长管理会话失效提示的间隔。

fancyss/res/ss-admin.js 的 fssAdminSessionHint() 在 RPC 被 FSS_DENIED 时
弹「管理请求未获授权，请确认已登录。」，原本 10 秒节流。

插件升级/应用过程中 install.sh 会重启 websocketd，页面持有的授权 nonce
必然短暂失效，于是升级期间这个提示会反复弹。改为 120 秒一次，
既保留真实授权问题的提醒，又避免升级时刷屏。幂等。
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = ROOT / "fancyss/res/ss-admin.js"
MARK = "fss_hint_throttle"

if not target.exists():
    print("    WARNING: fancyss/res/ss-admin.js not found")
    sys.exit(0)

text = target.read_text(encoding="utf-8", errors="surrogateescape")
if MARK in text:
    print("    ss-admin.js: already patched")
    sys.exit(0)

old = """var fssAdminLastHint = 0;
function fssAdminSessionHint() {
\tif (Date.now()-fssAdminLastHint < 10000) return;
"""

new = """var fssAdminLastHint = 0;
function fssAdminSessionHint() {
\t// fss_hint_throttle: 升级/应用期间 websocketd 会重启、会话短暂失效属正常，
\t// 放宽到 120 秒一次，避免升级过程中反复弹"管理请求未获授权"。
\tif (Date.now()-fssAdminLastHint < 120000) return;
"""

if text.count(old) != 1:
    print("    WARNING: fssAdminSessionHint anchor not found (%d)" % text.count(old))
    sys.exit(0)

target.write_text(text.replace(old, new), encoding="utf-8", errors="surrogateescape")
print("    ss-admin.js: patched")

# 管理会话提示逻辑变更后必须同步递增静态资源版本号，避免浏览器继续使用旧缓存。
asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"
if asp.exists():
    page = asp.read_text(encoding="utf-8", errors="surrogateescape")
    old_src = '<script src="/res/ss-admin.js?v=11"></script>'
    new_src = '<script src="/res/ss-admin.js?v=12"></script>'
    if old_src in page:
        if page.count(old_src) != 1:
            raise SystemExit("ERROR: duplicated ss-admin.js script reference")
        page = page.replace(old_src, new_src, 1)
        asp.write_text(page, encoding="utf-8", errors="surrogateescape")
        print("    ss-admin.js cache version: v12")
    elif new_src in page:
        print("    ss-admin.js cache version: already v12")
    else:
        raise SystemExit("ERROR: ss-admin.js script reference not found; refusing stale cache")
