#!/bin/sh

# fancyss script for asuswrt/merlin based router with software center

source /koolshare/scripts/base.sh
eval $(dbus export ss_basic_)
alias echo_date='echo 【$(TZ=UTC-8 date -R +%Y%m%d\ %X)】:'
run(){
	env -i PATH=${PATH} "$@"
}
run_bg(){
	env -i PATH=${PATH} "$@" >/dev/null 2>&1 &
}
XRAY_CONFIG_FILE="/koolshare/ss/xray.json"
url_main="https://raw.githubusercontent.com/klcb2010/fancyss/security/xray-mptcp-2026/binaries/xray"

# arm hnd hnd_v8 qca mtk
pkg_arch=$(dbus get ss_basic_pkg_arch)
[ -n "${pkg_arch}" ] || pkg_arch=$(cat /koolshare/webs/Module_shadowsocks.asp | tr -d '\r' | grep -Eo "PKG_ARCH=.+" | awk -F"=" '{print $2}' |sed 's/"//g')
case $pkg_arch in
arm)
	ARCH=armv5
	;;
hnd)
	ARCH=armv7
	;;
hnd_v8)
	ARCH=arm64
	;;
qca)
	ARCH=armv7
	;;
mtk)
	ARCH=arm64
	;;
esac

# get xray location
_TARGET_FILE=$(readlink /koolshare/bin/xray)
if [ -z "${_TARGET_FILE}" ];then
	_TARGET_FILE=/koolshare/bin/xray
fi

xray_pid_alive() {
	local p="$1" st=""
	[ -n "$p" ] && kill -0 "$p" 2>/dev/null || return 1
	if [ -r "/proc/$p/stat" ]; then
		IFS= read -r st <"/proc/$p/stat" 2>/dev/null || return 1
		st="${st##*) }"
		case "${st%% *}" in Z|X|x) return 1 ;; esac
	fi
	return 0
}

xray_main_pids() {
	local pid args
	for pid in $(pidof xray); do
		xray_pid_alive "$pid" || continue
		args=$(tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null) || continue
		case "$args" in "/koolshare/bin/xray run -c $config "|"xray run -c $config ") echo "$pid" ;; esac
	done
}

xray_expected_port() {
	local cfg="$1" p=""
	if command -v jq >/dev/null 2>&1 && [ -r "$cfg" ]; then
		p=$(jq -r '([.inbounds[]? | .port | select(type == "number" or (type == "string" and test("^[0-9]+$")))] | if index(23456) then 23456 else .[0] // empty end)' "$cfg" 2>/dev/null)
	fi
	case "$p" in
	''|*[!0-9]*) echo "23456" ;;
	*) echo "$p" ;;
	esac
}

xray_proc_now_ticks() {
	local stat_line="" rest=""
	[ -r /proc/self/stat ] || return 1
	IFS= read -r stat_line </proc/self/stat 2>/dev/null || return 1
	rest="${stat_line##*) }"
	[ "$rest" != "$stat_line" ] || return 1
	printf '%s\n' "$rest" | awk '{print $20}'
}

xray_stop_pid() {
	local target_pid="$1" n=0
	[ -n "$target_pid" ] || return 0
	if [ "$supervised" = 1 ]; then
		perpctl d xray >/dev/null 2>&1 || true
	else
		kill "$target_pid" >/dev/null 2>&1 || true
	fi
	while xray_pid_alive "$target_pid" && [ "$n" -lt 120 ]; do
		usleep 50000 2>/dev/null || sleep 0.05 2>/dev/null || sleep 1
		n=$((n+1))
	done
	if xray_pid_alive "$target_pid"; then
		kill -9 "$target_pid" >/dev/null 2>&1 || true
		usleep 50000 2>/dev/null || sleep 0.05 2>/dev/null || true
	fi
}

start_updated_xray() {
	local n=0 _pid="" listen_port="" stable_ms="${XRAY_UPGRADE_STABLE_MS:-1000}" min_st="" got_pid=""
	listen_port=$(xray_expected_port "$config")
	if [ "$supervised" = 1 ]; then
		min_st=$(xray_proc_now_ticks 2>/dev/null || true)
		perpctl u xray || return 1
	else
		env -i PATH="$PATH" "xray.location.asset=$assets" /koolshare/bin/xray run -c "$config" </dev/null >/dev/null 2>&1 9>&- &
		_pid=$!
	fi
	if [ -x /koolshare/bin/proc-tool ]; then
		if [ -n "$_pid" ]; then
			got_pid=$(/koolshare/bin/proc-tool wait --bin xray --match "$config" --pid "$_pid" --port "$listen_port" --proto tcp --stable-ms "$stable_ms" --timeout-ms 6000 2>/dev/null)
			if [ "$?" = "0" ] && [ "$got_pid" = "$_pid" ]; then
				return 0
			fi
			kill "$_pid" >/dev/null 2>&1 || true
			usleep 50000 2>/dev/null || true
			kill -9 "$_pid" >/dev/null 2>&1 || true
			wait "$_pid" >/dev/null 2>&1 || true
			return 1
		else
			if [ -n "$min_st" ]; then
				got_pid=$(/koolshare/bin/proc-tool wait --bin xray --match "$config" --port "$listen_port" --proto tcp --min-start-time "$min_st" --stable-ms "$stable_ms" --timeout-ms 6000 2>/dev/null)
			else
				got_pid=$(/koolshare/bin/proc-tool wait --bin xray --match "$config" --port "$listen_port" --proto tcp --stable-ms "$stable_ms" --timeout-ms 6000 2>/dev/null)
			fi
			if [ "$?" = "0" ] && [ -n "$got_pid" ]; then
				return 0
			fi
			perpctl d xray >/dev/null 2>&1 || true
			return 1
		fi
	fi
}

failed_warning_xray(){
	echo_date "获取Xray最新版本信息失败！请检查到你的网络！"
	exit 1
}

update_now(){
	rm -rf /tmp/xray
	mkdir -p /tmp/xray && cd /tmp/xray

	echo_date "开始下载校验文件：md5sum.txt"
	wget -4 --no-check-certificate --timeout=20 -qO - ${url_main}/$1/md5sum.txt > /tmp/xray/md5sum.txt
	if [ "$?" != "0" ];then
		echo_date "md5sum.txt下载失败！"
		md5sum_ok=0
	else
		md5sum_ok=1
		echo_date "md5sum.txt下载成功..."
	fi
	
	echo_date "开始下载xray程序"
	echo_date "下载地址：${url_main}/$1/xray_${ARCH}"
	wget -4 --no-check-certificate --timeout=20 --tries=1 ${url_main}/$1/xray_${ARCH}
	#curl -L -H "Cache-Control: no-cache" -o /tmp/xray/xray $url_main/$1/xray
	if [ "$?" != "0" ];then
		echo_date "xray下载失败！"
		xray_ok=0
	else
		xray_ok=1
		echo_date "xray程序下载成功..."
		mv xray_${ARCH} xray
	fi

	if [ "${md5sum_ok}" == "1" -a "${xray_ok}" == "1" ];then
		check_md5sum
	else
		echo_date "使用备用服务器下载..."
		echo_date "下载失败，请检查你的网络！"
		exit 1
	fi
}

check_md5sum(){
	cd /tmp/xray
	echo_date "校验下载的文件!"
	XRAY_LOCAL_MD5=$(md5sum xray|awk '{print $1}')
	XRAY_ONLINE_MD5=$(cat md5sum.txt|grep -w xray_${ARCH}|awk '{print $1}')
	if [ "${XRAY_LOCAL_MD5}" == "${XRAY_ONLINE_MD5}" ];then
		echo_date "文件校验通过!"
		install_binary
	else
		echo_date "校验未通过，可能是下载过程出现了什么问题，请检查你的网络！"
		exit 1
	fi
}

install_binary(){
	echo_date "开始覆盖最新二进制!"
	if [ "$(pidof xray)" ];then
		echo_date "为了保证更新正确，先关闭xray主进程... "
		xray_process=$(pidof xray)
		if [ -n "$xray_process" ]; then
			echo_date 关闭xray进程...
			[ -f "/koolshare/perp/xray/rc.main" ] && perpctl d xray >/dev/null 2>&1
			rm -rf /koolshare/perp/xray
			killall xray >/dev/null 2>&1
			kill -9 "$xray_process" >/dev/null 2>&1
		fi
		move_binary
		sleep 1
		got_pid=$(xray_main_pids)
		if [ -n "$got_pid" ] && { [ -z "$_pid" ] || [ "$got_pid" = "$_pid" ]; }; then
			if ! type fss_named_listener >/dev/null 2>&1 || fss_named_listener tcp "$listen_port" xray >/dev/null 2>&1; then
				sleep 1
				if [ "$(xray_main_pids)" = "$got_pid" ]; then
					if ! type fss_named_listener >/dev/null 2>&1 || fss_named_listener tcp "$listen_port" xray >/dev/null 2>&1; then
						return 0
					fi
				fi
				break
			fi
		fi
		n=$((n+1))
	done
	if [ "$supervised" = 1 ]; then
		perpctl d xray >/dev/null 2>&1 || true
	elif [ -n "$_pid" ]; then
		kill "$_pid" >/dev/null 2>&1 || true
		wait "$_pid" >/dev/null 2>&1 || true
	fi
	return 1
}

install_xray() {
	local target="$1" digest="$2" stage="${1%/*}/.fancyss-xray.$$"
	local config=/koolshare/ss/xray.json assets supervised=0 pid n leftover
	cd /koolshare/bin || return 1
	(umask 077; mkdir "$stage") || return 1
	core_stage="$stage"
	cp "$work/xray" "$stage/new" && chmod 755 "$stage/new" && update_verify "$stage/new" "$digest" || return 1
	pid=$(xray_main_pids)
	if [ -n "$pid" ]; then
		case "$pid" in *[!0-9]*) update_log "发现多个活动的主配置进程，已取消更新。"; return 1 ;; esac
		assets=$(tr '\0' '\n' <"/proc/$pid/environ" | sed -n 's/^xray\.location\.asset=//p')
		# Preserve the live core's asset lookup when checking the staged binary.
		[ -n "$assets" ] || assets=${target%/*}
		env "xray.location.asset=$assets" "$stage/new" run -test -c "$config" || { update_log "新核心未通过当前配置检查。"; return 1; }
		ln "$target" "$stage/old" || cp -p "$target" "$stage/old" || return 1
		[ ! -f /koolshare/perp/xray/rc.main ] || supervised=1
	fi
	# A rename within the destination filesystem also preserves /data symlinks.
	mv -f "$stage/new" "$target" || return 1
	if [ -n "$pid" ]; then
		xray_stop_pid "$pid"
		if [ "$(xray_main_pids)" = "$pid" ] || ! start_updated_xray; then
			update_log "新核心未通过端口监听与稳定驻留校验，正在恢复原核心。"
			if [ "$supervised" = 1 ]; then
				perpctl d xray >/dev/null 2>&1 || true
			fi
			for leftover in $(xray_main_pids); do
				[ "$leftover" = "$pid" ] && continue
				kill "$leftover" >/dev/null 2>&1 || true
				usleep 50000 2>/dev/null || true
				kill -9 "$leftover" >/dev/null 2>&1 || true
			done
			mv -f "$stage/old" "$target" || return 1
			if [ -z "$(xray_main_pids)" ]; then
				if start_updated_xray; then
					update_log "已恢复原核心运行。"
				else
					update_log "原核心恢复启动失败，请手动重启插件。"
				fi
			fi
			return 1
		fi
		usleep 250000
	done
	echo_date Xray启动成功，pid：$XPID
}

case $2 in
2)
	true > /tmp/upload/ss_log.txt
	http_response "$1"
	echo_date "===================================================================" | tee -a /tmp/upload/ss_log.txt
	echo_date "                xray程序更新" | tee -a /tmp/upload/ss_log.txt
	echo_date "===================================================================" | tee -a /tmp/upload/ss_log.txt
	get_latest_version latest_2 | tee -a /tmp/upload/ss_log.txt 2>&1
	echo_date "===================================================================" | tee -a /tmp/upload/ss_log.txt
	echo XU6J03M6 | tee -a /tmp/upload/ss_log.txt
	;;
esac
