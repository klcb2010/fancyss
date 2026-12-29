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

# 管理会话提示逻辑变更后同步递增静态资源查询版本，兼容新版页面的版本化 URL。
import re
asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"
if asp.exists():
    page = asp.read_text(encoding="utf-8", errors="surrogateescape")
    pattern = re.compile(r'(<script[^>]+src="/res/ss-admin\\.js\\?v=)([^"]+)("></script>)')
    match = pattern.search(page)
    if match:
        current = match.group(2)
        if not current.endswith("-modhint"):
            page = page[:match.start(2)] + current + "-modhint" + page[match.end(2):]
            asp.write_text(page, encoding="utf-8", errors="surrogateescape")
            print("    ss-admin.js cache version: bumped for mod hint")
        else:
            print("    ss-admin.js cache version: already bumped")
    else:
        raise SystemExit("ERROR: ss-admin.js script reference not found; refusing stale cache")
