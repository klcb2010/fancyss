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

# Parse latest_2.txt ref: v<ver>, v<ver>-<commit>, or v<ver>-<commit>-<variant> (lite|minimal).
xray_parse_ref() {
	local ref="$1" ver commit="" variant=""
	case "$ref" in v*) ver=${ref#v} ;; *) return 1 ;; esac
	case "$ver" in *-*)
		commit=${ver#*-}; ver=${ver%%-*}
		case "$commit" in *-*)
			variant=${commit#*-}; commit=${commit%%-*}
			case "$variant" in lite|minimal) ;; *) return 1 ;; esac ;;
		esac
		case "$commit" in ''|*[!0-9a-f]*) return 1 ;; esac
		[ "${#commit}" -ge 7 ] && [ "${#commit}" -le 40 ] || return 1 ;;
	esac
	[ -n "$ver" ] || return 1
	printf '%s%s\n' "$ver" "${commit:+ $commit}"
}

# Xray banners can abbreviate a longer commit from the release directory.
xray_same_commit() {
	local left="$1" right="$2"
	case "$left$right" in *[!0-9a-f]*) return 1 ;; esac
	[ "${#left}" -ge 7 ] && [ "${#right}" -ge 7 ] || return 1
	case "$left" in "$right"*) return 0 ;; esac
	case "$right" in "$left"*) return 0 ;; *) return 1 ;; esac
}

# get xray location
_TARGET_FILE=$(readlink /koolshare/bin/xray)
if [ -z "${_TARGET_FILE}" ];then
	_TARGET_FILE=/koolshare/bin/xray
fi

get_latest_version(){
	local VERSION_FILE=$1
	rm -rf /tmp/xray_latest_info.txt
	echo_date "检测Xray最新版本..."
	curl --connect-timeout 8 -s ${url_main}/${VERSION_FILE}.txt > /tmp/xray_latest_info.txt
	if [ "$?" == "0" ];then
		if [ -z "$(cat /tmp/xray_latest_info.txt)" ];then
			echo_date "获取Xray最新版本信息失败！使用备用服务器检测！"
			failed_warning_xray
		fi
		if [ -n "$(cat /tmp/xray_latest_info.txt|grep 404)" ];then
			echo_date "获取Xray最新版本信息失败！使用备用服务器检测！"
			failed_warning_xray
		fi
		XVERSION_RAW=$(tr -d '\r\n' < /tmp/xray_latest_info.txt)
		XVERSION=${XVERSION_RAW#v}
		XVERSION=${XVERSION%%-*}
		[ -z "${XVERSION}" ] && XVERSION="0"
		
		echo_date "检测到Xray最新版本：${XVERSION_RAW}（核心版本：${XVERSION}）"
		if [ ! -f "${_TARGET_FILE}" ];then
			echo_date "xray安装文件丢失！重新下载！"
			CUR_VER="0"
		else
			CUR_VER=$(run xray -version 2>/dev/null | head -n 1 | cut -d " " -f2 | sed 's/v//g')
			[ -z "${CUR_VER}" ] && CUR_VER="0"
			echo_date "当前已安装Xray版本：${CUR_VER}"
		fi
		COMP=$(versioncmp ${CUR_VER} ${XVERSION})
		if [ "${COMP}" == "1" ];then
			[ "${CUR_VER}" != "0" ] && echo_date "Xray已安装版本号低于更新版本，开始更新程序..."
			update_now "${XVERSION_RAW}"
		elif [ "${COMP}" == "-1" ];then
			[ "${CUR_VER}" != "0" ] && echo_date "Xray已安装版本号高于更新版本，开始降级程序..."
			update_now "${XVERSION_RAW}"
		else
			XRAY_LOCAL_VER=$(${_TARGET_FILE} version 2>/dev/null | head -n 1 | cut -d " " -f2)
			[ -n "${XRAY_LOCAL_VER}" ] && dbus set ss_basic_xray_version="${XRAY_LOCAL_VER}"
			echo_date "Xray已安装版本号等于更新版本，退出更新程序!"
		fi
	else
		echo_date "获取Xray最新版本信息失败！使用备用服务器检测！"
		failed_warning_xray
	fi
}

update_xray() {
	local ref online commit="" installed local_commit="" info cmp arch target digest candidate
	local url candidate_commit=""
	arch=$(xray_arch "$(get_pkg_arch)") || { update_log "未知 Xray 平台。"; return 1; }
	target=$(readlink -f /koolshare/bin/xray) || return 1
	update_fetch "$url_main/latest_2.txt" "$work/latest" || return 1
	ref=$(cat "$work/latest")
	info=$(xray_parse_ref "$ref") || { update_log "Xray 版本或提交标识无效。"; return 1; }
	online=${info%% *}; [ "$info" = "$online" ] || commit=${info#* }
	installed=0.0.0
	if [ -e "$target" ]; then
		info=$(xray_info "$target") || { update_log "无法读取已安装 Xray 版本。"; return 1; }
		installed=${info%% *}; [ "$info" = "$installed" ] || local_commit=${info#* }
	fi
	cmp=$(update_compare "$online" "$installed") || { update_log "Xray 版本信息无效。"; return 1; }
	update_log "Xray 本地版本 $installed${local_commit:+-$local_commit}，在线版本 $ref。"
	case "$cmp" in
	0) if [ -n "$commit" ] && ! xray_same_commit "$local_commit" "$commit"; then
			update_log "版本相同，构建不同或未知，保留当前构建。"
		else update_log "版本相同，保留当前安装。"; fi
		return 0 ;;
	-1) update_log "在线版本较旧，保留当前安装。"; return 0 ;;
	esac
	url="$url_main/$ref"
	update_fetch "$url/sha256sum.txt" "$work/sums" || return 1
	digest=$(awk -v name="xray_$arch" '$2==name {
		if(NF!=2 || length($1)!=64 || $1 !~ /^[0-9a-f]+$/) exit 1
		sum=$1; count++
	} END {if(count!=1) exit 1; print sum}' "$work/sums") || { update_log "Xray 架构 SHA-256 清单无效。"; return 1; }
	update_fetch "$url/xray_$arch" "$work/xray" && update_verify "$work/xray" "$digest" || return 1
	chmod 755 "$work/xray" && candidate=$(xray_info "$work/xray") || { update_log "新核心无法在本机运行。"; return 1; }
	case "$candidate" in *" "*) candidate_commit=${candidate#* } ;; esac
	[ "${candidate%% *}" = "$online" ] && { [ -z "$commit" ] || xray_same_commit "$candidate_commit" "$commit"; } ||
		{ update_log "二进制版本或提交与发布清单不符。"; return 1; }
	install_xray "$target" "$digest"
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
		start_xray
	else
		move_binary
	fi
}

move_binary(){
	echo_date "开始更新xray二进制文件... "
	mv /tmp/xray/xray ${_TARGET_FILE}
	chmod +x ${_TARGET_FILE}
	if [ -f ${_TARGET_FILE} -a ! -f /koolshare/bin/xray ];then
		ln -sf ${_TARGET_FILE} /koolshare/bin/xray
	fi
	XRAY_LOCAL_VER=$(run /koolshare/bin/xray -version 2>/dev/null | head -n 1 | cut -d " " -f2)
	XRAY_LOCAL_DATE=$(run /koolshare/bin/xray -version 2>/dev/null | head -n 1 | cut -d " " -f5)
	[ -n "$XRAY_LOCAL_VER" ] && dbus set ss_basic_xray_version="$XRAY_LOCAL_VER"
	[ -n "$XRAY_LOCAL_DATE" ] && dbus set ss_basic_xray_date="$XRAY_LOCAL_DATE"
	echo_date "xray二进制文件更新成功... "
}

start_xray() {
	# tfo start
	if [ "$ss_basic_tfo" == "1" ]; then
		echo_date 开启tcp fast open支持.
		echo 3 >/proc/sys/net/ipv4/tcp_fastopen
	fi
	# xray start
	if [ "${ss_basic_xguard}" == "1" ];then
		echo_date "开启Xray主进程 + Xray守护..."
		# use perp to start xray
		mkdir -p /koolshare/perp/xray/
		cat >/koolshare/perp/xray/rc.main <<-EOF
			#!/bin/sh
			source /koolshare/scripts/base.sh
			CMD="xray run -c /koolshare/ss/xray.json"
			
			exec 2>&1
			exec \$CMD
			
		EOF
		chmod +x /koolshare/perp/xray/rc.main
		chmod +t /koolshare/perp/xray/
		run perpctl -u xray >/dev/null 2>&1
	else
		echo_date "开启Xray主进程..."
		cd /koolshare/bin
		run_bg xray run -c $XRAY_CONFIG_FILE
	fi
	local XPID
	local i=25
	until [ -n "$XPID" ]; do
		i=$(($i - 1))
		XPID=$(pidof xray)
		if [ "$i" -lt 1 ]; then
			echo_date "Xray进程启动失败！"
			close_in_five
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
