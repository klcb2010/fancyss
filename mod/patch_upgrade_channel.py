#!/usr/bin/env python3
"""Route plugin updates through the authenticated admin RPC on both UI generations."""
import pathlib
import sys
ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
def read(path): return path.read_text(encoding="utf-8", errors="surrogateescape")
def write(path, value): path.write_text(value, encoding="utf-8", errors="surrogateescape")
def warn(message): print("    WARNING: " + message)

policy = ROOT / "fancyss/scripts/ss_admin_policy.sh"
if policy.exists():
    s = read(policy)
    old = "\t1:start|1:restart|1:stop|1:ack-heartbeat|"
    new = "\t1:update-plugin|1:update-plugin-stable|1:update-plugin-prerelease|1:start|1:restart|1:stop|1:ack-heartbeat|"
    if new in s: print("    ss_admin_policy.sh: update actions already authorized")
    elif s.count(old) == 1:
        write(policy, s.replace(old, new, 1)); print("    ss_admin_policy.sh: update actions authorized")
    else: warn("ss_admin_policy.sh: control policy anchor not found")
else: warn("ss_admin_policy.sh not found")

admin = ROOT / "fancyss/scripts/ss_admin.sh"
if admin.exists():
    s = read(admin)
    marker = "# [mod-update-plugin-rpc]"
    if marker in s: print("    ss_admin.sh: update RPC already injected")
    else:
        anchor = "\tack-heartbeat)\n"
        block = """\t# [mod-update-plugin-rpc] ss_update.sh update_rpc requires the request id.
\tupdate-plugin|update-plugin-stable|update-plugin-prerelease)
\t\t[ "$mode" = run ] || deny
\t\tchannel=update
\t\tcase "$1" in
\t\tupdate-plugin-stable) channel=update-stable ;;
\t\tupdate-plugin-prerelease) channel=update-prerelease ;;
\t\tesac
\t\texec /bin/sh /koolshare/scripts/ss_update.sh "$rpc_id" "$channel" ;;
"""
        if s.count(anchor) == 1:
            write(admin, s.replace(anchor, block + anchor, 1)); print("    ss_admin.sh: authenticated update RPC injected")
        else: warn("ss_admin.sh: action dispatch anchor not found")
else: warn("ss_admin.sh not found")

host = ROOT / "webs/src/runtime/host.js"
if host.exists():
    s = read(host)
    marker = "mod-update-plugin-vue-rpc"
    if marker in s: print("    Vue host: update RPC already injected")
    else:
        anchor = """  if (script === 'ss_config.sh' && typeof w.fssAdminControl === 'function') {
    w.fssAdminControl(id, [arg], obj, success);
    return;
  }"""
        replacement = anchor + """
  // mod-update-plugin-vue-rpc: route online updates through the authenticated admin policy.
  if (script === 'ss_update.sh' && typeof w.fssAdminControl === 'function') {
    const action = arg === 'update-stable' ? 'update-plugin-stable'
      : (arg === 'update-prerelease' ? 'update-plugin-prerelease' : 'update-plugin');
    w.fssAdminControl(id, [action], obj, success);
    return;
  }"""
        if s.count(anchor) == 1:
            write(host, s.replace(anchor, replacement, 1)); print("    Vue host: authenticated update RPC injected")
        else: warn("Vue host: push_data admin-control anchor not found")
else: warn("Vue host not found")

asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"
if asp.exists():
    s = read(asp)
    old_fn = """function update_ss() {
\tvar dbus_post = {};
\tdb_ss["ss_basic_action"] = "7";
\tpush_data("ss_update.sh", "update", dbus_post);
}
"""
    new_fn = """function update_ss() {
\t// [mod-update-plugin-rpc] authenticated update action
\tpush_data("ss_admin.sh", "run,update-plugin", {});
}
"""
    if old_fn in s:
        s = s.replace(old_fn, new_fn, 1)
        old_re = "|ss_update\\\\.sh)$/.test(String(script || \\"\\")"
        new_re = "|ss_update\\\\.sh|ss_admin\\\\.sh)$/.test(String(script || \\"\\")"
        if s.count(old_re) == 1: s = s.replace(old_re, new_re, 1)
        write(asp, s); print("    legacy web UI: update action routed through admin RPC")
    elif "[mod-update-plugin-rpc]" in s: print("    legacy web UI: update action already patched")
    else: print("    legacy web UI: no matching update_ss() function; Vue host handles updates")
