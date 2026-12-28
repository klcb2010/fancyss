#!/bin/sh
set -eu

repo="$(cd "$(dirname "$0")/../.." && pwd)"
helper="$repo/fancyss/scripts/ss_wan_start_guard.sh"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT HUP INT TERM

[ -r "$helper" ] || { echo "WAN guard helper missing: $helper" >&2; exit 1; }

cat >"$tmp/partial-apply.sh" <<'SH'
wan_services_ready() {
	[ "$SERVICE_HEALTHY" = "1" ]
}
apply_settings_signature() {
	printf '%s\n' "$CONFIG_SIGNATURE"
}
SH

FSS_WAN_GUARD_STATE="$tmp/state"
FSS_WAN_GUARD_PARTIAL_LIB="$tmp/partial-apply.sh"
SERVICE_HEALTHY=1
CONFIG_SIGNATURE=config-A
WAN_SIGNATURE=wan-A
ss_basic_status=1
export SERVICE_HEALTHY CONFIG_SIGNATURE WAN_SIGNATURE ss_basic_status
. "$helper"

fss_wan_refresh() { return 0; }
fss_wan_signature() { printf '%s\n' "$WAN_SIGNATURE"; }
echo_date() { :; }

assert_rejected() {
	if fss_wan_guard_can_reuse; then
		echo "expected WAN fast path to be rejected: $1" >&2
		exit 1
	fi
}

assert_rejected "missing baseline"
fss_wan_guard_save
fss_wan_guard_can_reuse

WAN_SIGNATURE=wan-B
assert_rejected "WAN signature changed"
WAN_SIGNATURE=wan-A
CONFIG_SIGNATURE=config-B
assert_rejected "plugin configuration changed"
CONFIG_SIGNATURE=config-A
SERVICE_HEALTHY=0
assert_rejected "proxy/DNS health check failed"
SERVICE_HEALTHY=1
ss_basic_status=0
assert_rejected "plugin is not running"
ss_basic_status=1

# The full-start path may begin with a stale shell snapshot (status=0);
# saving must refresh the DBus state after apply_ss has set it to 1.
DBUS_STATUS=1
DBUS_WAIT=0
dbus() {
	[ "$1" = get ] || return 1
	case "$2" in
		ss_basic_status) echo "$DBUS_STATUS" ;;
		ss_basic_wait) echo "$DBUS_WAIT" ;;
		*) return 1 ;;
	esac
}
ss_basic_status=0
fss_wan_guard_save
[ "$ss_basic_status" = "1" ]

# A new successful full start establishes the new baseline atomically.
WAN_SIGNATURE=wan-B
CONFIG_SIGNATURE=config-B
fss_wan_guard_save
fss_wan_guard_can_reuse
[ ! -e "$FSS_WAN_GUARD_STATE.$$" ]

echo "WAN-start guard checks passed"
