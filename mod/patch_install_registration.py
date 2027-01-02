#!/usr/bin/env python3
"""Restore software-center registration after a failed install rollback."""
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = ROOT / "fancyss/scripts/ss_lifecycle.sh"
if not target.exists():
    raise SystemExit("ERROR: ss_lifecycle.sh not found")

text = target.read_text(encoding="utf-8", errors="surrogateescape")
start = text.find("fss_recover_center() {")
end = text.find("\n}\n\nfss_checkpoint_begin()", start)
if start < 0 or end < 0:
    raise SystemExit("ERROR: fss_recover_center function boundary not found")

new = r'''fss_recover_center() {
	# 离线安装器可能在启动 install.sh 前清空 install/version 键。
	# 回滚快照会保留这种缺失状态，因此不能以 install=1/4 作为恢复前提。
	local version local_version install_state current
	version=$(cat "${KSROOT:-/koolshare}/ss/version" 2>/dev/null) || return 0
	printf '%s\n' "$version" | grep -Eq '^[0-9]+[.][0-9]+[.][0-9]+(-[0-9A-Za-z.-]+)?$' || return 0
	local_version=$(dbus get ss_basic_version_local 2>/dev/null || :)
	[ "$local_version" = "$version" ] || return 0

	install_state=$(dbus get softcenter_module_shadowsocks_install 2>/dev/null || :)
	case "$install_state" in 1|4) ;; *) dbus set softcenter_module_shadowsocks_install=4 || return 1 ;; esac
	current=$(dbus get softcenter_module_shadowsocks_version 2>/dev/null || :)
	[ "$current" = "$version" ] || dbus set "softcenter_module_shadowsocks_version=$version" || return 1
	current=$(dbus get softcenter_module_shadowsocks_name 2>/dev/null || :)
	[ "$current" = "shadowsocks" ] || dbus set softcenter_module_shadowsocks_name=shadowsocks || return 1
	current=$(dbus get softcenter_module_shadowsocks_title 2>/dev/null || :)
	[ -n "$current" ] || dbus set "softcenter_module_shadowsocks_title=科学上网" || return 1
	current=$(dbus get softcenter_module_shadowsocks_description 2>/dev/null || :)
	[ -n "$current" ] || dbus set "softcenter_module_shadowsocks_description=科学上网 for AsusWRT/Merlin platform" || return 1

	[ "$(dbus get softcenter_module_shadowsocks_install 2>/dev/null)" = "4" ] &&
		[ "$(dbus get softcenter_module_shadowsocks_version 2>/dev/null)" = "$version" ] &&
		[ "$(dbus get softcenter_module_shadowsocks_name 2>/dev/null)" = "shadowsocks" ]
}'''
text = text[:start] + new + text[end + 2:]
target.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    ss_lifecycle.sh: rollback registration recovery patched")
