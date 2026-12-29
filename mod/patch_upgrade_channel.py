#!/usr/bin/env python3
"""把「检查并更新」按钮接到 ss_admin.sh 的合法动作上。

背景：12-08 之后浏览器写操作统一由 ss_admin.sh 受理（带策略白名单），
前端直接 push_data("ss_update.sh") 已不会再被执行——页面弹出升级窗口，
但日志没有任何新内容、版本也不变。

本补丁做三件事（幂等）：
  1. ss_admin_policy.sh：fss_admin_control_allowed 放行 update-plugin
  2. ss_admin.sh：run 分支执行 ss_update.sh update，日志写入 ss_log.txt
  3. Module_shadowsocks.asp：update_ss() 改走 ss_admin.sh，并让该脚本使用实时日志
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
MARK = "update-plugin"


def read(p):
    return p.read_text(encoding="utf-8", errors="surrogateescape")


def write(p, s):
    p.write_text(s, encoding="utf-8", errors="surrogateescape")


def warn(msg):
    print("    WARNING: " + msg)


# ---------------------------------------------------------------- policy
policy = ROOT / "fancyss/scripts/ss_admin_policy.sh"
if policy.exists():
    s = read(policy)
    if MARK in s:
        print("    ss_admin_policy.sh: already patched")
    else:
        old = "\t1:start|1:start_shunt_hot|1:restart|1:stop|1:ack-heartbeat|"
        new = "\t1:update-plugin|1:start|1:start_shunt_hot|1:restart|1:stop|1:ack-heartbeat|"
        if s.count(old) == 1:
            write(policy, s.replace(old, new))
            print("    ss_admin_policy.sh: patched")
        else:
            warn("ss_admin_policy.sh: control_allowed anchor not found")
else:
    warn("fancyss/scripts/ss_admin_policy.sh not found")

# ---------------------------------------------------------------- admin rpc
admin = ROOT / "fancyss/scripts/ss_admin.sh"
if admin.exists():
    s = read(admin)
    if MARK in s:
        print("    ss_admin.sh: already patched")
    else:
        anchor = '\ttest-clear) exec /bin/sh /koolshare/scripts/ss_webtest.sh "$rpc_id" clear_webtest ;;\n'
        block = (
            "\tupdate-plugin)\n"
            "\t\tmkdir -p /tmp/upload || deny\n"
            "\t\t: >/tmp/upload/ss_log.txt || deny\n"
            '\t\thttp_response "$rpc_id" >/dev/null\n'
            "\t\t(\n"
            "\t\t\t/bin/sh /koolshare/scripts/ss_update.sh update\n"
            "\t\t) >>/tmp/upload/ss_log.txt 2>&1\n"
            "\t\techo XU6J03M6 >>/tmp/upload/ss_log.txt\n"
            "\t\texit 0 ;;\n"
        )
        if s.count(anchor) == 1:
            write(admin, s.replace(anchor, anchor + block))
            print("    ss_admin.sh: patched")
        else:
            warn("ss_admin.sh: run-case anchor not found")
else:
    warn("fancyss/scripts/ss_admin.sh not found")

# ---------------------------------------------------------------- web ui
asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"
if asp.exists():
    s = read(asp)
    if 'push_data("ss_admin.sh", "run,update-plugin"' in s:
        print("    web ui: already patched")
    else:
        changed = 0

        old_fn = (
            "function update_ss() {\n"
            "\tvar dbus_post = {};\n"
            '\tdb_ss["ss_basic_action"] = "7";\n'
            '\tpush_data("ss_update.sh", "update", dbus_post);\n'
            "}\n"
        )
        new_fn = (
            "function update_ss() {\n"
            "\t// 新版写操作统一走 ss_admin.sh，直调 ss_update.sh 不再被受理\n"
            '\tpush_data("ss_admin.sh", "run,update-plugin", {});\n'
            "}\n"
        )
        if s.count(old_fn) == 1:
            s = s.replace(old_fn, new_fn)
            changed += 1
        else:
            warn("web ui: update_ss() anchor not found")

        old_re = "|ss_update\\.sh)$/.test(String(script || \"\")))"
        new_re = "|ss_update\\.sh|ss_admin\\.sh)$/.test(String(script || \"\")))"
        if s.count(old_re) == 1:
            s = s.replace(old_re, new_re)
            changed += 1
        else:
            warn("web ui: realtime log regex not found")

        write(asp, s)
        print("    web ui: patched" if changed == 2 else "    web ui: partially patched")
else:
    warn("fancyss/webs/Module_shadowsocks.asp not found")

# ---------------------------------------------------------------- Vue 3 host
host = ROOT / "webs/src/runtime/host.js"
if host.exists():
    hs = read(host)
    anchor = "  if (script === 'ss_config.sh' && typeof w.fssAdminControl === 'function') {\\n    w.fssAdminControl(id, [arg], obj, success);\\n    return;\\n  }"
    block = anchor + """
  if (script === 'ss_update.sh' && typeof w.fssAdminControl === 'function') {
    const action = arg === 'update-stable' ? 'update-plugin-stable'
      : (arg === 'update-prerelease' ? 'update-plugin-prerelease' : 'update-plugin');
    w.fssAdminControl(id, [action], obj, success);
    return;
  }"""
    if "update-plugin-stable" in hs and "script === 'ss_update.sh'" in hs:
        print("    Vue host: update RPC already patched")
    elif hs.count(anchor) == 1:
        write(host, hs.replace(anchor, block, 1))
        print("    Vue host: update RPC patched")
    else:
        warn("Vue host: push_data admin-control anchor not found")
else:
    warn("Vue host: webs/src/runtime/host.js not found")

# Ensure policy permits all three explicitly selected update channels.
if policy.exists():
    s = read(policy)
    old = "\\t1:update-plugin|1:start|1:restart|1:stop|1:ack-heartbeat|"
    new = "\\t1:update-plugin|1:update-plugin-stable|1:update-plugin-prerelease|1:start|1:restart|1:stop|1:ack-heartbeat|"
    if new not in s and old in s:
        write(policy, s.replace(old, new, 1))
        print("    ss_admin_policy.sh: stable/prerelease update actions added")
    elif new in s:
        print("    ss_admin_policy.sh: update actions already complete")
    else:
        warn("ss_admin_policy.sh: update action policy anchor not found")

# The admin RPC dispatches to ss_update.sh with the request ID required by update_rpc().
if admin.exists():
    s = read(admin)
    dispatch = """\\tupdate-plugin|update-plugin-stable|update-plugin-prerelease)
\\t\\t[ "$mode" = run ] || deny
\\t\\tchannel=update
\\t\\tcase "$1" in
\\t\\tupdate-plugin-stable) channel=update-stable ;;
\\t\\tupdate-plugin-prerelease) channel=update-prerelease ;;
\\t\\tesac
\\t\\texec /bin/sh /koolshare/scripts/ss_update.sh "$rpc_id" "$channel" ;;
"""
    anchor = "\\tack-heartbeat)\\n"
    if "update-plugin-stable|update-plugin-prerelease" in s:
        print("    ss_admin.sh: update channel dispatch already patched")
    elif s.count(anchor) == 1:
        write(admin, s.replace(anchor, dispatch + anchor, 1))
        print("    ss_admin.sh: authenticated update channel dispatch patched")
    else:
        warn("ss_admin.sh: update dispatch anchor not found")
