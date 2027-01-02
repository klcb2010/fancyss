#!/usr/bin/env bash
# fancyss 构建前的本地覆盖层。
#
# 用法：bash mod/apply.sh
# 作用：由 CI 在打包之前执行，把 mod/ 下的定制内容注入仓库工作区。
#       所有本地改动都应该写在这里，而不是直接改仓库原文件，
#       这样上游同步（git merge upstream/3.0 -X theirs）不会把改动覆盖掉。
#
# 1) mod/files/<仓库相对路径>：整文件覆盖到同路径
# 2) 新版 shunt-v2 更新入口由专用补丁接管，不再修改旧 ASP 版本地址

set -euo pipefail

MOD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${MOD_DIR}/.." && pwd)"

echo ">>> mod/apply.sh: ${REPO_ROOT}"

WEB_ASP="fancyss/webs/Module_shadowsocks.asp"
LEGACY_WEB_UI="false"
if [ -f "${REPO_ROOT}/${WEB_ASP}" ] && ! grep -q 'fss_app_v2' "${REPO_ROOT}/${WEB_ASP}"; then
  LEGACY_WEB_UI="true"
fi
echo ">>> legacy web UI compatibility: ${LEGACY_WEB_UI}"

# ---------------------------------------------------------------
# 1) 整文件覆盖
# ---------------------------------------------------------------
if [ -d "${MOD_DIR}/files" ]; then
  while IFS= read -r -d '' src; do
    rel="${src#"${MOD_DIR}/files/"}"
    dst="${REPO_ROOT}/${rel}"
    mkdir -p "$(dirname "${dst}")"
    cp -f "${src}" "${dst}"
    case "${rel}" in
      *.sh|*/websocket) chmod 755 "${dst}" ;;
      *) chmod 644 "${dst}" ;;
    esac
    echo "    inject ${rel}"
  done < <(find "${MOD_DIR}/files" -type f -print0 | sort -z)
fi

# ---------------------------------------------------------------
# 2) 新版 shunt-v2 更新管理与规则计划
#    更新源、插件自动更新和规则自动更新均由 Vue / 后端补丁接管。
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_auto_update.py" "${REPO_ROOT}"
python3 "${MOD_DIR}/patch_update_repository.py" "${REPO_ROOT}"
python3 "${MOD_DIR}/patch_build_custom.py" "${REPO_ROOT}"
python3 "${MOD_DIR}/patch_v2_update_manager.py" "${REPO_ROOT}"
# Stamp the final UI source revision into the ASP script URL to defeat stale browser cache.
python3 - "${REPO_ROOT}" <<'PY_UI_CACHE'
import hashlib
import pathlib
import re
import sys
root = pathlib.Path(sys.argv[1])
sources = [
    root / "webs/src/runtime/host.js",
    root / "webs/src/components/UpdateManagerApp.vue",
]
digest = hashlib.sha256("\n".join(p.read_text(encoding="utf-8") for p in sources).encode("utf-8")).hexdigest()[:16]
page_path = root / "fancyss/webs/Module_shadowsocks.asp"
page = page_path.read_text(encoding="utf-8", errors="surrogateescape")
pattern = re.compile(r'(src="/res/app/shunt-v2\.js\?v=)[^"]+(")')
page, count = pattern.subn(lambda m: m.group(1) + "mod-" + digest + m.group(2), page, count=1)
if count != 1:
    raise SystemExit("ERROR: cannot uniquely version shunt-v2.js cache URL")
page_path.write_text(page, encoding="utf-8", errors="surrogateescape")
print("    shunt-v2.js cache revision: mod-" + digest)
PY_UI_CACHE
python3 "${MOD_DIR}/patch_v2_rule_schedule.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 2b) 最终源码哈希作为 Vue bundle URL 版本，确保每次修改都绕过浏览器旧缓存
# ---------------------------------------------------------------
python3 - "${REPO_ROOT}" <<'PY_UI_CACHE'
import hashlib
import pathlib
import re
import sys
root = pathlib.Path(sys.argv[1])
host = (root / "webs/src/runtime/host.js").read_text(encoding="utf-8")
view = (root / "webs/src/components/UpdateManagerApp.vue").read_text(encoding="utf-8")
page_path = root / "fancyss/webs/Module_shadowsocks.asp"
page = page_path.read_text(encoding="utf-8")
revision = hashlib.sha256((host + "\\n" + view).encode("utf-8")).hexdigest()[:16]
pattern = re.compile(r'(<script[^>]+src="/res/app/shunt-v2\\.js\\?v=)[^"]+("></script>)')
page, count = pattern.subn(lambda m: m.group(1) + "mod-" + revision + m.group(2), page, count=1)
if count != 1:
    raise SystemExit("ERROR: shunt-v2.js cache URL not found uniquely")
page_path.write_text(page, encoding="utf-8")
print("    final Vue cache revision: mod-" + revision)
PY_UI_CACHE

# ---------------------------------------------------------------
# 2a) 编译高级分流 Vue 前端，并将运行时资源纳入安装包
#     页面固定从 /res/app/ 加载；仅有 webs/src 源码不能在路由器上运行。
# ---------------------------------------------------------------
if ! command -v npm >/dev/null 2>&1; then
  echo "ERROR: npm is required to build the advanced shunt UI"
  exit 1
fi
npm ci --prefix "${REPO_ROOT}/webs"
npm run build --prefix "${REPO_ROOT}/webs"
WEB_ASSET_DIR="${REPO_ROOT}/webs/dist"
INSTALL_ASSET_DIR="${REPO_ROOT}/fancyss/res/app"
for asset in shunt-v2.js shunt-v2.css; do
  if [ ! -s "${WEB_ASSET_DIR}/${asset}" ]; then
    echo "ERROR: advanced shunt build output missing: ${WEB_ASSET_DIR}/${asset}"
    exit 1
  fi
done
mkdir -p "${INSTALL_ASSET_DIR}"
install -m 644 "${WEB_ASSET_DIR}/shunt-v2.js" "${INSTALL_ASSET_DIR}/shunt-v2.js"
install -m 644 "${WEB_ASSET_DIR}/shunt-v2.css" "${INSTALL_ASSET_DIR}/shunt-v2.css"
SHUNT_PAGE="${REPO_ROOT}/fancyss/webs/Module_shadowsocks.asp"
if ! grep -Fq '/res/app/shunt-v2.js' "${SHUNT_PAGE}" || ! grep -Fq '/res/app/shunt-v2.css' "${SHUNT_PAGE}"; then
  echo "ERROR: advanced shunt page references do not match packaged assets"
  exit 1
fi
grep -q "pageRevision" "${INSTALL_ASSET_DIR}/shunt-v2.js" || {
  echo "ERROR: advanced shunt JS bundle has no page revision marker"
  exit 1
}
grep -q -- "--fss-page-revision" "${INSTALL_ASSET_DIR}/shunt-v2.css" || {
  echo "ERROR: advanced shunt CSS bundle has no page revision marker"
  exit 1
}
echo "    advanced shunt assets: packaged (JS $(wc -c < "${INSTALL_ASSET_DIR}/shunt-v2.js") bytes, CSS $(wc -c < "${INSTALL_ASSET_DIR}/shunt-v2.css") bytes)"

if [ "${LEGACY_WEB_UI}" = "true" ]; then
# ---------------------------------------------------------------
# 3b) 规则定时更新：与插件自动更新统一为每天/每周/每月/禁用
# ---------------------------------------------------------------
python3 - "${REPO_ROOT}" <<'PY_RULE_SCHEDULE'
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
asp = root / "fancyss/webs/Module_shadowsocks.asp"
cron = root / "fancyss/scripts/ss_cron.sh"

if asp.exists():
    s = asp.read_text(encoding="utf-8", errors="surrogateescape")

    old_options = 'options:[["0", "禁用"], ["1", "每天"], ["2", "每周"], ["3", "每月"], ["4", "每隔"], ["5", "自定义小时"]]'
    new_options = 'options:[["0", "禁用"], ["1", "每天"], ["2", "每周"], ["3", "每月"]]'
    if old_options in s:
        s = s.replace(old_options, new_options, 1)
    elif new_options not in s:
        raise SystemExit("ERROR: rule schedule options not found")

    # 移除「每隔」和「自定义小时」专用控件。
    for field in (
        "ss_basic_rule_update_inter_hour",
        "ss_basic_rule_update_inter_day",
        "ss_basic_rule_update_inter_pre",
        "ss_basic_rule_update_custom",
    ):
        s, count = re.subn(r"^[ \t]*\{ id:'" + re.escape(field) + r"'[^\n]*\n", "", s, count=1, flags=re.M)
        if count == 0 and re.search(r"id:'" + re.escape(field) + r"'", s):
            raise SystemExit("ERROR: failed to remove rule schedule field " + field)
    s, _ = re.subn(r"^[ \t]*\{ suffix: '<span id=\"rule_update_custom_unit\"[^\n]*\n", "", s, count=1, flags=re.M)

    # 显隐逻辑只保留周、日、时、分四类控件。
    start = s.find("function update_rule_schedule_visibility() {")
    end_candidates = [s.find("\nfunction update_visibility() {", start), s.find("\nfunction update_auto_update_visibility() {", start)]
    end_candidates = [pos for pos in end_candidates if pos >= 0]
    end = min(end_candidates) if end_candidates else -1
    if start < 0 or end < 0:
        raise SystemExit("ERROR: rule schedule visibility function boundary not found")
    visibility = """function update_rule_schedule_visibility() {
\tif (!E("ss_basic_rule_update")) return;
\tvar mode = String(E("ss_basic_rule_update").value || "0");
\tshowhide("ss_basic_rule_update_week", mode === "2");
\tshowhide("ss_basic_rule_update_day", mode === "3");
\tshowhide("ss_basic_rule_update_time", mode === "1" || mode === "2" || mode === "3");
\tshowhide("ss_basic_rule_update_min", mode === "1" || mode === "2" || mode === "3");
}"""
    s = s[:start] + visibility + s[end:]

    # 保存时不再验证或提交已移除的自定义小时/间隔字段。
    save_start = s.find('\t\tvar mode = String(E("ss_basic_rule_update").value || "0");', s.find("function updatelist"))
    save_end = s.find('\t\tdbus_post["ss_basic_rule_update"] = mode;', save_start)
    if save_start < 0 or save_end < 0:
        raise SystemExit("ERROR: rule schedule save block not found")
    s = s[:save_start] + '\t\tvar mode = String(E("ss_basic_rule_update").value || "0");\n' + s[save_end:]
    for field in ("inter_pre", "inter_hour", "inter_day", "custom"):
        s = re.sub(r'^[ \t]*dbus_post\["ss_basic_rule_update_' + field + r'"\] = [^\n]*\n', "", s, count=1, flags=re.M)

    asp.write_text(s, encoding="utf-8", errors="surrogateescape")
    print("    rule schedule UI: daily/weekly/monthly/disabled")

if cron.exists():
    s = cron.read_text(encoding="utf-8", errors="surrogateescape")
    start = s.find("rule_update_cron_expr() {")
    end = s.find("\nrule_update_schedule_desc() {", start)
    if start < 0 or end < 0:
        raise SystemExit("ERROR: rule cron expression function boundary not found")
    expr = """rule_update_cron_expr() {
\tlocal mode="${ss_basic_rule_update:-0}"
\tlocal hour="${ss_basic_rule_update_time:-4}"
\tlocal min="${ss_basic_rule_update_min:-0}"
\tlocal week="${ss_basic_rule_update_week:-1}"
\tlocal day="${ss_basic_rule_update_day:-1}"
\tlocal cron_week=""

\t[ -n "$min" ] || min=0
\trule_update_uint_in_range "$min" 0 59 || return 1
\tmin=$(rule_update_strip_zeros "$min")

\tcase "$mode" in
\t1)
\t\trule_update_uint_in_range "$hour" 0 23 || return 1
\t\thour=$(rule_update_strip_zeros "$hour")
\t\tprintf '%s %s * * *\\n' "$min" "$hour"
\t\t;;
\t2)
\t\trule_update_uint_in_range "$hour" 0 23 || return 1
\t\trule_update_uint_in_range "$week" 1 7 || return 1
\t\thour=$(rule_update_strip_zeros "$hour")
\t\tcron_week=$(rule_update_strip_zeros "$week")
\t\t[ "$cron_week" -eq 7 ] && cron_week=0
\t\tprintf '%s %s * * %s\\n' "$min" "$hour" "$cron_week"
\t\t;;
\t3)
\t\trule_update_uint_in_range "$hour" 0 23 || return 1
\t\trule_update_uint_in_range "$day" 1 31 || return 1
\t\thour=$(rule_update_strip_zeros "$hour")
\t\tday=$(rule_update_strip_zeros "$day")
\t\tprintf '%s %s %s * *\\n' "$min" "$hour" "$day"
\t\t;;
\t*)
\t\treturn 1
\t\t;;
\tesac
}"""
    s = s[:start] + expr + s[end:]

    start = s.find("rule_update_schedule_desc() {")
    end = s.find("\nwrite_cron_job() {", start)
    if start < 0 or end < 0:
        raise SystemExit("ERROR: rule schedule description function boundary not found")
    desc = """rule_update_schedule_desc() {
\tlocal mode="${ss_basic_rule_update:-0}"
\tlocal hour="${ss_basic_rule_update_time:-4}"
\tlocal min="${ss_basic_rule_update_min:-0}"
\tlocal week="${ss_basic_rule_update_week:-1}"
\tlocal day="${ss_basic_rule_update_day:-1}"
\tlocal hh="" mm="" wname=""

\t[ -n "$min" ] || min=0
\t[ -n "$hour" ] || hour=4
\thour=$(rule_update_strip_zeros "$hour")
\tmin=$(rule_update_strip_zeros "$min")
\tday=$(rule_update_strip_zeros "$day")
\thh=$(printf '%02d' "$hour" 2>/dev/null || printf '%s' "$hour")
\tmm=$(printf '%02d' "$min" 2>/dev/null || printf '%s' "$min")

\tcase "$mode" in
\t1) printf '每天 %s:%s\\n' "$hh" "$mm" ;;
\t2)
\t\tcase "$week" in
\t\t1) wname="周一" ;; 2) wname="周二" ;; 3) wname="周三" ;;
\t\t4) wname="周四" ;; 5) wname="周五" ;; 6) wname="周六" ;;
\t\t7|0) wname="周日" ;; *) wname="周一" ;;
\t\tesac
\t\tprintf '每%s %s:%s\\n' "$wname" "$hh" "$mm"
\t\t;;
\t3) printf '每月 %s 日 %s:%s\\n' "$day" "$hh" "$mm" ;;
\t*) printf '已关闭\\n' ;;
\tesac
}"""
    s = s[:start] + desc + s[end:]
    s = s.replace('case "$ss_basic_rule_update" in\n\t\t1|2|3|4|5)', 'case "$ss_basic_rule_update" in\n\t\t1|2|3)', 1)

    cron.write_text(s, encoding="utf-8", errors="surrogateescape")
    print("    rule schedule cron: daily/weekly/monthly/disabled")
PY_RULE_SCHEDULE


if [ "${LEGACY_WEB_UI}" = "true" ]; then
# ---------------------------------------------------------------
# 3a) 规则定时更新：移除冗余的 cron 计划预览行
# ---------------------------------------------------------------
python3 - "${REPO_ROOT}/${WEB_ASP}" <<'PY'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
s = path.read_text(encoding="utf-8", errors="surrogateescape")

# 删除规则定时更新行下方的「计划：...（cron: ...）」展示容器。
lines = s.splitlines(keepends=True)
preview_rows = [line for line in lines if 'id="rule_schedule_preview"' in line]
if len(preview_rows) == 1:
    s = s.replace(preview_rows[0], "", 1)
elif len(preview_rows) > 1:
    raise SystemExit("ERROR: duplicate rule schedule preview rows")
elif 'id="rule_schedule_preview"' not in s:
    print("    rule schedule preview row already absent")

# 同时移除仅用于生成该预览文字的 JS，保留前面的控件显隐逻辑。
start_token = 'var previewEl = E("rule_schedule_preview");'
if start_token in s:
    start = s.index(start_token)
    end_token = "\n}\nfunction update_visibility()"
    end = s.find(end_token, start)
    if end < 0:
        raise SystemExit("ERROR: cannot locate end of rule schedule preview block")
    s = s[:start] + s[end:]
elif "rule_schedule_preview" in s:
    raise SystemExit("ERROR: preview element reference remains without expected block")

path.write_text(s, encoding="utf-8", errors="surrogateescape")
print("    rule schedule preview: removed")
PY

else
  echo "    skip legacy UI patch 3b-3a: upstream uses the new UI"
fi

else
  echo "    skip legacy UI patch 3a: upstream uses the new UI"
fi

# ---------------------------------------------------------------
# 4) 插件更新统一走受控管理 RPC（兼容旧 ASP 与新版 Vue）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_upgrade_channel.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 5) 四段版本号（上游版本 + 本地序号）的前端比较（ASP + Vue）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_version_scheme.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 6) 测速残留锁自愈（/tmp/webtest.lock 卡住会让定时测速永久跳过）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_webtest.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 7) ss_config.sh：未定义的 SCHEMA2_POSTSAVE_IDS_KEY 导致 dbus 打印用法
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_config_fix.py" "${REPO_ROOT}"
python3 "${MOD_DIR}/patch_install_registration.py" "${REPO_ROOT}"
sh -n "${REPO_ROOT}/fancyss/scripts/ss_lifecycle.sh" || {
  echo "ERROR: ss_lifecycle.sh syntax check failed after registration patch"
  exit 1
}

# ---------------------------------------------------------------
# 8) 管理会话失效提示节流（ss-admin.js 仍由新版 Vue 宿主使用）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_admin_hint.py" "${REPO_ROOT}"


# ---------------------------------------------------------------
# 8a) NaiveProxy 原始 release 压缩包缓存（保留 tar.xz 供 Actions cache 复用）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_naive_cache.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 9) build-custom.sh：不要再把旧 anytls-go 单节点客户端覆盖成 anytls-zig
#    （3.6.2 起测速改用 anytls-zig -c 批量模式，覆盖后全部节点 failed）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_anytls_bin.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 10) ssconfig.sh：AnyTLS 主代理以 anytls-zig 原名启动
#     （用 .bak 启动会让 /proc/<pid>/comm = anytls-zig.bak，
#       fss_socks_listener 按 comm 名匹配不到，页面状态卡在「等待」）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_anytls_runtime.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 11) ss_base.sh：修复 detect_running_status 覆盖原始第二参数的问题
#     （否则无 PID 文件的 dnsmasq 检测会被误传 --pidfile dnsmasq）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_detect_running_status.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 11a) WAN-start：WAN/配置未变化且代理服务健康时只刷新防火墙
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_wan_start_guard.py" "${REPO_ROOT}"
sh -n "${REPO_ROOT}/fancyss/ss/ssconfig.sh"
sh "${REPO_ROOT}/scripts/tests/wan-start-guard.sh"

if [ "${LEGACY_WEB_UI}" = "true" ]; then
# ---------------------------------------------------------------
# 12) 规则自动更新：仅修改管理页分组标题（通过 mod 注入，避免上游同步覆盖）
# ---------------------------------------------------------------
python3 - "${REPO_ROOT}/${WEB_ASP}" <<'PY_RULE_TITLE'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
s = path.read_text(encoding="utf-8", errors="surrogateescape")
old = "{ title: '规则定时更新任务', hint:'44', multi: ["
new = "{ title: '规则自动更新', hint:'44', multi: ["
if old in s:
    if s.count(old) != 1:
        raise SystemExit("ERROR: duplicate rule schedule title; refusing ambiguous patch")
    s = s.replace(old, new, 1)
elif s.count(new) == 1:
    pass
else:
    raise SystemExit("ERROR: rule schedule title anchor not found or duplicated")
path.write_text(s, encoding="utf-8", errors="surrogateescape")
print("    rule schedule title: injected")
PY_RULE_TITLE

else
  echo "    skip legacy UI patch 12: upstream uses the new UI"
fi

# ---------------------------------------------------------------
# 13) 首页工具栏：移除独立「更新日志」和「帮助」按钮，保留版本入口
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_home_toolbar.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 14) 对所有由 mod 修改的后端脚本做语法检查，避免只通过前端构建
# ---------------------------------------------------------------
for script in \
  ss_config.sh ss_cron.sh ss_rule_update.sh ss_update.sh \
  ss_update_common.sh ss_admin.sh ss_admin_policy.sh ss_webtest.sh; do
  target="${REPO_ROOT}/fancyss/scripts/${script}"
  if [ -f "${target}" ]; then
    bash -n "${target}" || { echo "ERROR: shell syntax check failed: ${target}"; exit 1; }
  fi
done
node --check "${REPO_ROOT}/fancyss/res/ss-admin.js"
echo "    mod shell/JS syntax checks: passed"

echo ">>> mod/apply.sh: done"
