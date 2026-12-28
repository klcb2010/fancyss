#!/bin/sh
# WAN-start fast path: reuse running proxy services only when both the WAN
# snapshot and the effective plugin configuration are unchanged.
FSS_WAN_GUARD_STATE="${FSS_WAN_GUARD_STATE:-/var/run/fancyss-wan-start.state}"
FSS_WAN_GUARD_PARTIAL_LIB="${FSS_WAN_GUARD_PARTIAL_LIB:-/koolshare/scripts/ss_partial_apply.sh}"

fss_wan_guard_log() {
	if type echo_date >/dev/null 2>&1; then
		echo_date "[wan-guard] $*"
	else
		echo "[wan-guard] $*"
	fi
}

fss_wan_guard_load() {
	if type apply_settings_signature >/dev/null 2>&1 && type wan_services_ready >/dev/null 2>&1; then
		return 0
	fi
	[ -r "$FSS_WAN_GUARD_PARTIAL_LIB" ] || return 1
	. "$FSS_WAN_GUARD_PARTIAL_LIB" || return 1
	type apply_settings_signature >/dev/null 2>&1 && type wan_services_ready >/dev/null 2>&1
}

fss_wan_guard_snapshot() {
	local wan_sig config_sig
	type fss_wan_refresh >/dev/null 2>&1 || return 1
	type fss_wan_signature >/dev/null 2>&1 || return 1
	fss_wan_refresh || return 1
	wan_sig="$(fss_wan_signature)" || return 1
	[ -n "$wan_sig" ] || return 1
	config_sig="$(apply_settings_signature)" || return 1
	[ -n "$config_sig" ] || return 1
	printf 'wan=%s\n%s\n' "$wan_sig" "$config_sig"
}

fss_wan_guard_can_reuse() {
	local current previous
	[ "$ss_basic_status" = "1" ] || {
		fss_wan_guard_log "插件当前未处于运行状态，执行完整启动。"
		return 1
	}
	fss_wan_guard_load || {
		fss_wan_guard_log "健康检查组件不可用，执行完整启动。"
		return 1
	}
	wan_services_ready || {
		fss_wan_guard_log "代理或 DNS 服务未通过健康检查，执行完整启动。"
		return 1
	}
	current="$(fss_wan_guard_snapshot)" || {
		fss_wan_guard_log "无法取得 WAN/配置签名，执行完整启动。"
		return 1
	}
	[ -s "$FSS_WAN_GUARD_STATE" ] || {
		fss_wan_guard_log "尚无运行基线，执行首次完整启动。"
		return 1
	}
	previous="$(cat "$FSS_WAN_GUARD_STATE" 2>/dev/null)" || previous=""
	[ -n "$previous" ] && [ "$current" = "$previous" ] || {
		fss_wan_guard_log "WAN 参数或插件配置已变化，执行完整启动。"
		return 1
	}
	fss_wan_guard_log "WAN 参数、插件配置均未变化，代理与 DNS 服务正常，仅刷新防火墙规则。"
	return 0
}

# Save a baseline only after a full start/restart has brought all required
# listeners back. A failed start must not become the next fast-path baseline.
fss_wan_guard_save() {
	local current tmp
	fss_wan_guard_load || return 1
	# apply_ss may have changed these DBus values in a pipeline subshell.
	# Refresh the exported snapshot before the post-start health check.
	if type dbus >/dev/null 2>&1; then
		local current_status current_wait
		current_status="$(dbus get ss_basic_status 2>/dev/null)"
		current_wait="$(dbus get ss_basic_wait 2>/dev/null)"
		[ -z "$current_status" ] || ss_basic_status="$current_status"
		ss_basic_wait="$current_wait"
	fi
	wan_services_ready || return 1
	current="$(fss_wan_guard_snapshot)" || return 1
	umask 077
	mkdir -p "$(dirname "$FSS_WAN_GUARD_STATE")" || return 1
	tmp="$FSS_WAN_GUARD_STATE.$$"
	if ! printf '%s\n' "$current" >"$tmp"; then
		rm -f "$tmp"
		return 1
	fi
	if ! mv -f "$tmp" "$FSS_WAN_GUARD_STATE"; then
		rm -f "$tmp"
		return 1
	fi
	return 0
}
