#!/bin/sh
# fancyss 更新脚本 (干净输出，多架构通用，针对 klcb2010/fancyss 仓库)
# - 自动判断本地版本
# - 获取在线最新版本（支持 socks5 代理）
# - 版本不同才升级
# - 自动选择正确的包（GT-AX6000 等 aarch64 用 hnd_v8_full）
# - 自动解压执行 install.sh
# - BusyBox / curl / wget 兼容

run() {
    "$@"
}

echo_date() {
    TZ=UTC-8 date "+【%Y%m%d %H:%M:%S】: $*"
}

# 注册/取消「插件自动更新」定时任务（开关存 dbus，默认开启）
setup_auto_update_cron() {
    auto_switch=$(dbus get ss_basic_auto_update 2>/dev/null)
    [ -n "$auto_switch" ] || auto_switch=1
    auto_hour=$(dbus get ss_basic_auto_update_time 2>/dev/null)
    [ -n "$auto_hour" ] || auto_hour=4

    cru d ssautoupdate >/dev/null 2>&1

    if [ "$auto_switch" = "1" ]; then
        cru a ssautoupdate "30 ${auto_hour} * * * /bin/sh /koolshare/scripts/ss_update.sh update >> /tmp/upload/ss_auto_update.log 2>&1"
        echo_date "⏰️ 插件自动更新任务已启用，每天 ${auto_hour}:30 检测新版本"
    else
        echo_date "❎️ 插件自动更新任务已关闭"
    fi
}

# 根据 CPU 架构选择包（默认 full，不自动切换 lite）
choose_package() {
    local cpu=$(uname -m 2>/dev/null || echo "unknown")
    local pkg="fancyss_hnd_v8_full.tar.gz"  # GT-AX6000 等主流新机默认这个

    case "$cpu" in
        armv7l|armv6l)
            pkg="fancyss_arm_full.tar.gz"
            ;;
        aarch64)
            # 新 Broadcom HND v8 平台（4.19+ 内核）统一用 hnd_v8
            pkg="fancyss_hnd_v8_full.tar.gz"
            ;;
        mips|mipsel)
            if grep -qi "IPQ64" /proc/cpuinfo 2>/dev/null; then
                pkg="fancyss_ipq64_full.tar.gz"
            else
                pkg="fancyss_ipq32_full.tar.gz"
            fi
            ;;
        qca*)
            pkg="fancyss_qca_full.tar.gz"
            ;;
        mtk*)
            pkg="fancyss_mtk_full.tar.gz"
            ;;
        *)
            echo_date "未知架构 ${cpu}，默认使用 fancyss_hnd_v8_full.tar.gz" >&2
            ;;
    esac

    # 调试信息输出到 stderr，避免污染返回值
    echo_date "选中的包: $pkg (架构: $cpu)" >&2

    # 只返回纯包名（不带任何额外输出）
    echo "$pkg"
}

update_ss() {
    echo_date "fancyss 升级脚本启动（mod 版）"
    # 读取本地版本（优先 fancyss 路径，兼容旧 ss）
    if [ -f "/jffs/.koolshare/fancyss/version" ]; then
        local_ver=$(cat /jffs/.koolshare/fancyss/version 2>/dev/null)
    elif [ -f "/jffs/.koolshare/ss/version" ]; then
        local_ver=$(cat /jffs/.koolshare/ss/version 2>/dev/null)
    else
        local_ver=""
    fi
    echo_date "本地版本: ${local_ver:-未安装或未定义}"

    main_url="https://github.com/klcb2010/fancyss"
    version_url="${main_url}/releases/latest"

    # curl 兼容（优先 fancyss 自带 curl，如果没有用系统）
    if [ -x "/koolshare/bin/curl-fancyss" ]; then
        curl_bin="/koolshare/bin/curl-fancyss"
    else
        curl_bin="$(which curl 2>/dev/null || echo curl)"
    fi
    ln -sf "$curl_bin" /tmp/curl-update 2>/dev/null

    # 检测本地 socks5 代理是否可用（端口 23456 常见）
    socks_proxy=""
    if netstat -nl 2>/dev/null | grep -q ":23456.*LISTEN"; then
        socks_proxy="-x socks5h://127.0.0.1:23456"
    fi

    echo_date "获取在线最新版本"
    latest_tag=$(run /tmp/curl-update -4sk -L -I $socks_proxy "${version_url}" \
        | grep -i '^location:' | awk -F '/' '{print $NF}' | tr -d '\r\n\t ')

    # fallback wget 或直接解析
    if [ -z "$latest_tag" ]; then
        latest_tag=$(wget -qO- --tries=2 "${version_url}" 2>/dev/null \
            | grep -o 'releases/tag/[^"]*' | head -n1 | cut -d'/' -f3 | tr -d '\r\n\t ')
    fi

    if [ -z "$latest_tag" ]; then
        echo_date "无法获取最新版本，退出"
        exit 1
    fi

    # 彻底清理 latest_tag 中的所有空白/换行/回车
    latest_tag=$(echo "$latest_tag" | tr -d '\r\n\t ')
    latest_clean=$(echo "$latest_tag" | sed 's/^v//')

    echo_date "在线版本 : ${latest_clean}"

    # 对比版本
    if [ -n "$local_ver" ] && [ "$local_ver" = "$latest_clean" ]; then
        echo_date "本地已是最新版本 ${local_ver}，无需更新"
        exit 0
    fi

    echo_date "检测到新版本 ${latest_clean}，开始更新"

    cd /tmp || exit 1
    # 清理旧包与上次解压残留（必须在下载之前，避免误删本次下载的安装包）
    rm -f fancyss_*.tar.gz 2>/dev/null
    rm -rf /tmp/shadowsocks /tmp/install.sh 2>/dev/null

    package_file=$(choose_package)
    download_url="${main_url}/releases/download/${latest_tag}/${package_file}"

    # 调试：显示实际拼接的 URL（上线后可注释）
    echo_date "拼接的下载 URL: ${download_url}"

    echo_date "下载包: ${package_file}"
    rm -f "${package_file}" 2>/dev/null

    # GitHub 直连失败时依次切换镜像；每个地址单独限时，避免卡在一个不可达节点。
    # gh-proxy / ghproxy 仅作为下载托底，版本与文件名始终由正式 Release 标签决定。
    download_ok=0
    download_urls="
${download_url}
https://gh-proxy.com/${download_url}
https://ghproxy.net/${download_url}
https://ghfast.top/${download_url}
"
    for candidate_url in $download_urls; do
        echo_date "尝试下载源: ${candidate_url}"
        rm -f "${package_file}" 2>/dev/null

        run /tmp/curl-update -4k -f -sS -L --connect-timeout 8 --max-time 120 \
            --retry 1 --retry-delay 2 $socks_proxy "${candidate_url}" -o "${package_file}"
        curl_rc=$?

        if [ "$curl_rc" -ne 0 ] || [ ! -s "${package_file}" ]; then
            rm -f "${package_file}" 2>/dev/null
            wget -q --tries=1 --timeout=45 --no-check-certificate \
                "${candidate_url}" -O "${package_file}" 2>/dev/null
        fi

        if [ -s "${package_file}" ] \
            && tar -tzf "${package_file}" >/tmp/fss_pkg.list 2>/dev/null \
            && grep -q '^shadowsocks/install.sh$' /tmp/fss_pkg.list; then
            download_ok=1
            echo_date "下载源成功且安装入口校验通过: ${candidate_url}"
            break
        fi
        rm -f "${package_file}" 2>/dev/null
        echo_date "当前下载源失败或文件不是有效 tar.gz，切换下一个镜像"
    done

    if [ "$download_ok" != "1" ] || [ ! -s "${package_file}" ]; then
        echo_date "所有下载源均失败，目标文件: ${package_file}"
        echo_date "请检查网络，或确认 ${latest_tag} 的 Release 包已经发布完成"
        exit 1
    fi


    # 完整性校验：tar 能读且确实包含 install.sh，避免残缺包继续往下走
    if ! tar -tzf "${package_file}" >/tmp/fss_pkg.list 2>/tmp/fss_pkg.err; then
        echo_date "安装包损坏（tar 校验失败）：$(tail -n1 /tmp/fss_pkg.err 2>/dev/null)"
        echo_date "已删除损坏文件，请重新点击升级"
        rm -f "${package_file}" 2>/dev/null
        exit 1
    fi
    if ! grep -q '^shadowsocks/install.sh$' /tmp/fss_pkg.list; then
        echo_date "安装包内容异常：未找到 shadowsocks/install.sh"
        rm -f "${package_file}" /tmp/fss_pkg.list 2>/dev/null
        exit 1
    fi

    echo_date "下载完成，开始解压并安装"
    if ! tar -zxf "${package_file}" -C /tmp; then
        echo_date "解压失败，请重新点击升级"
        rm -f "${package_file}" 2>/dev/null
        exit 1
    fi

    install_script="/tmp/shadowsocks/install.sh"
    if [ ! -f "${install_script}" ]; then
        install_script=$(find /tmp -name install.sh -type f 2>/dev/null | head -n1)
    fi
    if [ -z "$install_script" ]; then
        echo_date "未找到 install.sh，解压或包异常"
        rm -f "${package_file}" 2>/dev/null
        exit 1
    fi

    chmod +x "$install_script"
    echo_date "执行安装脚本: ${install_script}"
    sh "$install_script"
    install_rc=$?

    new_ver=$(dbus get ss_basic_version_local 2>/dev/null)
    if [ "${new_ver}" = "${latest_clean}" ]; then
        echo_date "升级完成，当前版本：${new_ver}"
        # 安装过程会清空测速缓存，这里补跑一次批量延迟测速，
        # 否则要等下一轮 15 分钟定时任务页面才有数字。
        if [ -x /koolshare/scripts/ss_webtest.sh ]; then
            ( sleep 20; /bin/sh /koolshare/scripts/ss_webtest.sh 2 >/dev/null 2>&1 ) >/dev/null 2>&1 &
            echo_date "已排队一次延迟测速，约半分钟后节点列表会显示延迟"
        fi
    else
        echo_date "升级未生效：安装后版本为 ${new_ver:-未知}，目标版本 ${latest_clean}（install 返回 ${install_rc}）"
        exit 1
    fi

    # 清理临时文件
    rm -rf /tmp/shadowsocks /tmp/install.sh "${package_file}" 2>/dev/null

    echo_date "更新完成"
}

case "$1" in
    update)
        update_ss
        ;;
    cron|save)
        setup_auto_update_cron
        ;;
    *)
        echo "用法: sh $0 update | cron"
        ;;
esac
 /tmp/fss_pkg.list; then
            download_ok=1
            echo_date "下载源成功且安装入口校验通过: ${candidate_url}"
            break
        fi
        rm -f "${package_file}" 2>/dev/null
        echo_date "当前下载源失败或文件不是有效 tar.gz，切换下一个镜像"
    done

    if [ "$download_ok" != "1" ] || [ ! -s "${package_file}" ]; then
        echo_date "所有下载源均失败，目标文件: ${package_file}"
        echo_date "请检查网络，或确认 ${latest_tag} 的 Release 包已经发布完成"
        exit 1
    fi

    # 完整性校验：tar 能读且确实包含 install.sh，避免残缺包继续往下走
    if ! tar -tzf "${package_file}" >/tmp/fss_pkg.list 2>/tmp/fss_pkg.err; then
        echo_date "安装包损坏（tar 校验失败）：$(tail -n1 /tmp/fss_pkg.err 2>/dev/null)"
        echo_date "已删除损坏文件，请重新点击升级"
        rm -f "${package_file}" 2>/dev/null
        exit 1
    fi
    if ! grep -q '^shadowsocks/install.sh$' /tmp/fss_pkg.list; then
        echo_date "安装包内容异常：未找到 shadowsocks/install.sh"
        rm -f "${package_file}" /tmp/fss_pkg.list 2>/dev/null
        exit 1
    fi

    echo_date "下载完成，开始解压并安装"
    if ! tar -zxf "${package_file}" -C /tmp; then
        echo_date "解压失败，请重新点击升级"
        rm -f "${package_file}" 2>/dev/null
        exit 1
    fi

    install_script="/tmp/shadowsocks/install.sh"
    if [ ! -f "${install_script}" ]; then
        install_script=$(find /tmp -name install.sh -type f 2>/dev/null | head -n1)
    fi
    if [ -z "$install_script" ]; then
        echo_date "未找到 install.sh，解压或包异常"
        rm -f "${package_file}" 2>/dev/null
        exit 1
    fi

    chmod +x "$install_script"
    echo_date "执行安装脚本: ${install_script}"
    sh "$install_script"
    install_rc=$?

    new_ver=$(dbus get ss_basic_version_local 2>/dev/null)
    if [ "${new_ver}" = "${latest_clean}" ]; then
        echo_date "升级完成，当前版本：${new_ver}"
        # 安装过程会清空测速缓存，这里补跑一次批量延迟测速，
        # 否则要等下一轮 15 分钟定时任务页面才有数字。
        if [ -x /koolshare/scripts/ss_webtest.sh ]; then
            ( sleep 20; /bin/sh /koolshare/scripts/ss_webtest.sh 2 >/dev/null 2>&1 ) >/dev/null 2>&1 &
            echo_date "已排队一次延迟测速，约半分钟后节点列表会显示延迟"
        fi
    else
        echo_date "升级未生效：安装后版本为 ${new_ver:-未知}，目标版本 ${latest_clean}（install 返回 ${install_rc}）"
        exit 1
    fi

    # 清理临时文件
    rm -rf /tmp/shadowsocks /tmp/install.sh "${package_file}" 2>/dev/null

    echo_date "更新完成"
}

case "$1" in
    update)
        update_ss
        ;;
    cron|save)
        setup_auto_update_cron
        ;;
    *)
        echo "用法: sh $0 update | cron"
        ;;
esac
