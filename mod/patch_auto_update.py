#!/usr/bin/env python3
"""在 fancyss 仓库内注入「插件自动更新」开关。

由 mod/apply.sh 调用，构建前执行，幂等：
  - fancyss/webs/Module_shadowsocks.asp   更新管理页新增「插件自动更新」下拉 + 保存
  - fancyss/ss/ssconfig.sh                启动/重启时按开关注册 ssautoupdate 定时任务
  - fancyss/scripts/ss_cron.sh            局部应用时同样注册，并读取开关字段
  - fancyss/scripts/ss_partial_apply.sh   让开关字段参与 cron 变更判定

配置字段：ss_basic_auto_update(0禁用/1每天/2每周/3每月，缺省=1)、ss_basic_auto_update_time(0-23，缺省 5)、ss_basic_auto_update_min(0-59，缺省 30)、ss_basic_auto_update_week(1-7，缺省 1)、ss_basic_auto_update_day(1-31，缺省 1)
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
MARK = "ss_basic_auto_update"


def read(p):
    return p.read_text(encoding="utf-8", errors="surrogateescape")


def write(p, s):
    p.write_text(s, encoding="utf-8", errors="surrogateescape")


def warn(msg):
    print("    WARNING: " + msg)


# --------------------------------------------------------------------------
# 1) Web UI
# --------------------------------------------------------------------------
asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"
if asp.exists():
    s = read(asp)
    if "fss_app_v2" in s:
        print("    web ui: upstream uses the new shunt-v2 UI; legacy auto-update controls skipped")
    else:
        if MARK in s:
            print("    web ui: already patched")
        else:
            ok = True
    
            # 1a) 配置字段列表（页面初始化时从 dbus 读取）
            anchor = '\t  "ss_basic_rule_update_time",\n'
            if s.count(anchor) == 1:
                s = s.replace(
                    anchor,
                    anchor
                    + '\t  "ss_basic_auto_update",\n'
                    + '\t  "ss_basic_auto_update_time",\n'
                    + '\t  "ss_basic_auto_update_min",\n'
                    + '\t  "ss_basic_auto_update_week",\n'
                    + '\t  "ss_basic_auto_update_day",\n',
                )
            else:
                ok = False
                warn("field list anchor not found")
    
            # 1b) 显隐联动
            vis_candidates = [
                '\tshowhide("ss_basic_rule_update_time", showHour);\n',
                '\tshowhide("ss_basic_rule_update_time", a);\n',
            ]
            anchor = next((c for c in vis_candidates if s.count(c) == 1), None)
            if anchor:
                s = s.replace(
                    anchor,
                    anchor
                    + '\tvar _auel = document.getElementById("ss_basic_auto_update");\n'
                    + '\tif (_auel) {\n'
                    + '\t\tvar _aumode = String(_auel.value || "1");\n'
                    + '\t}\n',
                )
            else:
                ok = False
                warn("update_visibility anchor not found")
    
            # 独立显隐函数：不依赖规则更新的预览/显隐逻辑。
            vis_func = """function update_auto_update_visibility() {
    	var modeEl = E("ss_basic_auto_update");
    	if (!modeEl) return;
    	var mode = String(modeEl.value || "1");
    	showhide("ss_basic_auto_update_week", mode === "2");
    	showhide("ss_basic_auto_update_day", mode === "3");
    	showhide("ss_basic_auto_update_time", mode !== "0");
    	showhide("ss_basic_auto_update_min", mode !== "0");
    }"""
            if "function update_auto_update_visibility()" not in s:
                vis_anchor = "function update_visibility() {"
                if s.count(vis_anchor) == 1:
                    s = s.replace(vis_anchor, vis_func + vis_anchor, 1)
                else:
                    ok = False
                    warn("update_visibility function anchor not found")
    
            # 在统一显隐入口调用，并由插件周期下拉框直接触发。
            s = s.replace(
                "\tupdate_rule_schedule_visibility();\n",
                "\tupdate_rule_schedule_visibility();\n"
                + '\t$(document).off("change.autoUpdate", "#ss_basic_auto_update").on("change.autoUpdate", "#ss_basic_auto_update", update_auto_update_visibility);\n'
                + "\tupdate_auto_update_visibility();\n",
                1,
            )
            s = s.replace(
                "id:'ss_basic_auto_update', type:'select', func:'u',",
                "id:'ss_basic_auto_update', type:'select', func:'onchange=\"update_auto_update_visibility();\"',",
                1,
            )
    
            # 设置页 tab 9 显示完成后再执行一次，确保控件已进入 DOM。
            tab_anchor = "\t\tupdate_visibility();\n\t},\n\t10: function()"
            if s.count(tab_anchor) == 1:
                s = s.replace(
                    tab_anchor,
                    "\t\tupdate_visibility();\n\t\tupdate_auto_update_visibility();\n\t},\n\t10: function()",
                    1,
                )
            else:
                ok = False
                warn("settings tab visibility anchor not found")
    
            # 1c) 保存逻辑
            anchor = "\tif (arg == 1) {\n"
            block = (
                "\tif (arg == 3) {\n"
                '\t\tdbus_post["ss_basic_auto_update"] = E("ss_basic_auto_update").value;\n'
                '\t\tdbus_post["ss_basic_auto_update_time"] = E("ss_basic_auto_update_time").value;\n'
                '\t\tdbus_post["ss_basic_auto_update_min"] = E("ss_basic_auto_update_min").value;\n'
                '\t\tdbus_post["ss_basic_auto_update_week"] = E("ss_basic_auto_update_week").value;\n'
                '\t\tdbus_post["ss_basic_auto_update_day"] = E("ss_basic_auto_update_day").value;\n'
                '\t\tpush_data("ss_rule_update.sh", 3, dbus_post);\n'
                "\t\treturn;\n"
                "\t}\n"
            )
            if s.count(anchor) == 1:
                s = s.replace(anchor, block + anchor)
            else:
                ok = False
                warn("updatelist anchor not found")
    
            # 1d) 表格新行（紧跟「规则定时更新任务」的保存按钮）
            marker = "onclick=\"updatelist(1)\">保存设置</a>' },"
            idx = s.find(marker)
            if idx > 0:
                line_start = s.rfind("\n", 0, idx) + 1
                prefix = s[line_start:idx]
                prefix = prefix[: len(prefix) - len(prefix.lstrip())]
                # 该行是「规则定时更新任务」multi 数组的最后一项，
                # 新行必须插在数组结束标记 ]}, 之后，否则会被并入上一行而不渲染。
                line_end = s.find("\n", idx)
                if line_end < 0:
                    line_end = len(s)
                else:
                    line_end += 1
                close = s.find("]},\n", line_end)
                if close < 0:
                    raise SystemExit("ERROR: rule update row close marker not found")
                # 新行与其它 title 行同缩进（取 ]}, 所在行的前导空白）
                close_line_start = s.rfind("\n", 0, close) + 1
                prefix = s[close_line_start:close]
                line_end = close + len("]},\n")
                row = (
                    prefix + "{ title: '插件自动更新', hint:'44', multi: [\n"
                    + prefix + "\t{ id:'ss_basic_auto_update', type:'select', func:'onchange=\"update_auto_update_visibility();\"', style:'width:auto', options:[[\"1\", \"每天\"], [\"2\", \"每周\"], [\"3\", \"每月\"], [\"0\", \"禁用\"]], value:'1'},\n"
                    + prefix + "\t{ id:'ss_basic_auto_update_week', type:'select', func:'u', style:'width:auto', options:option_rule_week, value:'1'},\n"
                    + prefix + "\t{ id:'ss_basic_auto_update_day', type:'select', func:'u', style:'width:auto', options:option_rule_day, value:'1'},\n"
                    + prefix + "\t{ id:'ss_basic_auto_update_time', type:'select', func:'u', style:'width:auto', options:option_ruleu, value:'5'},\n"
                    + prefix + "\t{ id:'ss_basic_auto_update_min', type:'select', func:'u', style:'width:auto', options:option_rule_min, value:'30'},\n"
                    + prefix + "\t{ suffix: '&nbsp;<a type=\"button\" class=\"ss_btn\" style=\"cursor:pointer\" onclick=\"updatelist(3)\">保存设置</a>' },\n"
                    + prefix + "]},\n"
                )
                s = s[:line_end] + row + s[line_end:]
            else:
                ok = False
                warn("rule update row not found")
    
            if not ok:
                raise SystemExit("ERROR: auto-update web UI patch incomplete; refusing to build a broken package")
    
            # 防止 Python 字符串转义错误把字面量 \\t / \\n 写进 ASP JavaScript。
            if "\\\\t\\\\tupdate_visibility" in s or "\\n\\\\tupdate_auto_update_visibility" in s:
                raise SystemExit("ERROR: invalid escaped JavaScript inserted in settings tab callback")
    
            write(asp, s)
            print("    web ui: patched and validated")
    
    

# --------------------------------------------------------------------------
# 2) ssconfig.sh：启动/重启时注册定时任务
# --------------------------------------------------------------------------
CRON_BLOCK_CONFIG = """\t# 定时检查并更新 fancyss 本体
\tcru d ssautoupdate >/dev/null 2>&1
\tauto_update_mode="${ss_basic_auto_update:-1}"
\tauto_update_hour="${ss_basic_auto_update_time:-5}"
\tauto_update_min="${ss_basic_auto_update_min:-30}"
\tauto_update_week="${ss_basic_auto_update_week:-1}"
\tauto_update_day="${ss_basic_auto_update_day:-1}"
\tcase "$auto_update_min" in ''|*[!0-9]*) auto_update_min=30 ;; esac
\t[ "$auto_update_min" -le 59 ] || auto_update_min=30
\tcase "$auto_update_hour" in ''|*[!0-9]*) auto_update_hour=5 ;; esac
\t[ "$auto_update_hour" -le 23 ] || auto_update_hour=5
\tcase "$auto_update_mode" in
\t\t1) auto_update_schedule="$auto_update_min $auto_update_hour * * *"; auto_update_desc="每天" ;;
\t\t2) case "$auto_update_week" in 1|2|3|4|5|6|7) ;; *) auto_update_week=1 ;; esac
\t\t   [ "$auto_update_week" != 7 ] || auto_update_week=0
\t\t   auto_update_schedule="$auto_update_min $auto_update_hour * * $auto_update_week"; auto_update_desc="每周" ;;
\t\t3) case "$auto_update_day" in ''|*[!0-9]*) auto_update_day=1 ;; esac
\t\t   [ "$auto_update_day" -ge 1 ] && [ "$auto_update_day" -le 31 ] || auto_update_day=1
\t\t   auto_update_schedule="$auto_update_min $auto_update_hour $auto_update_day * *"; auto_update_desc="每月" ;;
\t\t*) auto_update_schedule="" ;;
\tesac
\tif [ -n "$auto_update_schedule" ]; then
\t\techo_date "⏰️fancyss自动更新任务启用，${auto_update_desc}${auto_update_hour}:$(printf '%02d' "$auto_update_min")检测新版本."
\t\tcru a ssautoupdate "$auto_update_schedule /bin/sh /koolshare/scripts/ss_update.sh 0 scheduled >> /tmp/upload/ss_auto_update.log 2>&1"
\telse
\t\techo_date "❎️fancyss自动更新任务未启用！"
\tfi

"""

CRON_BLOCK_CRON = """\t# 定时检查并更新 fancyss 本体
\tcru d ssautoupdate
\tauto_update_mode="${ss_basic_auto_update:-1}"
\tauto_update_hour="${ss_basic_auto_update_time:-5}"
\tauto_update_min="${ss_basic_auto_update_min:-30}"
\tauto_update_week="${ss_basic_auto_update_week:-1}"
\tauto_update_day="${ss_basic_auto_update_day:-1}"
\tcase "$auto_update_min" in ''|*[!0-9]*) auto_update_min=30 ;; esac
\t[ "$auto_update_min" -le 59 ] || auto_update_min=30
\tcase "$auto_update_hour" in ''|*[!0-9]*) auto_update_hour=5 ;; esac
\t[ "$auto_update_hour" -le 23 ] || auto_update_hour=5
\tcase "$auto_update_mode" in
\t\t1) auto_update_schedule="$auto_update_min $auto_update_hour * * *" ;;
\t\t2) case "$auto_update_week" in 1|2|3|4|5|6|7) ;; *) auto_update_week=1 ;; esac
\t\t   [ "$auto_update_week" != 7 ] || auto_update_week=0
\t\t   auto_update_schedule="$auto_update_min $auto_update_hour * * $auto_update_week" ;;
\t\t3) case "$auto_update_day" in ''|*[!0-9]*) auto_update_day=1 ;; esac
\t\t   [ "$auto_update_day" -ge 1 ] && [ "$auto_update_day" -le 31 ] || auto_update_day=1
\t\t   auto_update_schedule="$auto_update_min $auto_update_hour $auto_update_day * *" ;;
\t\t*) auto_update_schedule="" ;;
\tesac
\tif [ -n "$auto_update_schedule" ]; then
\t\tcru a ssautoupdate "$auto_update_schedule /bin/sh /koolshare/scripts/ss_update.sh 0 scheduled >> /tmp/upload/ss_auto_update.log 2>&1"
\tfi

"""



targets = [
    (ROOT / "fancyss/ss/ssconfig.sh", CRON_BLOCK_CONFIG),
    (ROOT / "fancyss/scripts/ss_cron.sh", CRON_BLOCK_CRON),
]

for path, block in targets:
    if not path.exists():
        warn("%s not found" % path.relative_to(ROOT))
        continue
    s = read(path)
    changed = False
    if path.name == "ssconfig.sh" and 'host_service "$@"' in s:
        print("    ssconfig.sh: boot auto-update is injected into host_service entrypoint below")
        continue

    if MARK in s:
        print("    %s: cron block already patched" % path.name)
    else:
        anchor = "write_cron_job() {\n"
        if s.count(anchor) == 1 and block:
            s = s.replace(anchor, anchor + block)
            changed = True
        else:
            warn("%s: write_cron_job anchor not found" % path.name)

        # Keep ssautoupdate registered when the proxy service is stopped.
    # ss_cron.sh 局部应用时需读取开关字段。
    # 独立判断：旧版本可能只插入了 cron 块、没插 key 列表，不能因为 MARK 存在就跳过。
    if path.name == "ss_cron.sh":
        key_anchor = "for key in ss_basic_rule_update ss_basic_rule_update_time "
        if "for key in ss_basic_auto_update " in s and "ss_basic_auto_update_week" in s and "ss_basic_auto_update_day" in s:
            print("    ss_cron.sh: key list already patched")
        elif s.count(key_anchor) == 1:
            s = s.replace(
                key_anchor,
                "for key in ss_basic_auto_update ss_basic_auto_update_time ss_basic_auto_update_min ss_basic_auto_update_week ss_basic_auto_update_day "
                "ss_basic_rule_update ss_basic_rule_update_time ",
            )
            changed = True
        else:
            warn("ss_cron.sh: read_cron_settings key list not found")

        # Include the auto-update tag in cron backup/restore handling.
        s = s.replace(
            "for tag in ssupdate ssnodeupdate sslatencyjob ss_reboot; do",
            "for tag in ssautoupdate ssupdate ssnodeupdate sslatencyjob ss_reboot; do",
        )
        s = s.replace(
            'case "$tag" in ssupdate|ssnodeupdate|sslatencyjob|ss_reboot)',
            'case "$tag" in ssautoupdate|ssupdate|ssnodeupdate|sslatencyjob|ss_reboot)',
        )

    if changed:
        write(path, s)
        print("    %s: patched" % path.name)

# --------------------------------------------------------------------------
# 3) ss_partial_apply.sh：开关字段参与 cron 变更判定
# --------------------------------------------------------------------------
partial = ROOT / "fancyss/scripts/ss_partial_apply.sh"
if partial.exists():
    s = read(partial)
    if "auto_update(_(time|min|week|day))?" in s:
        print("    ss_partial_apply.sh: already patched")
    else:
        partial_candidates = [
            ("ss_basic_(rule_update(_", "ss_basic_(auto_update(_(time|min|week|day))?|rule_update(_"),
            (
                "(rule_update(_time)?|node_update(_day|_hr)?",
                "(rule_update(_time)?|auto_update(_(time|min|week|day))?|node_update(_day|_hr)?",
            ),
        ]
        hit = next(((o, n) for o, n in partial_candidates if s.count(o) == 1), None)
        if hit:
            s = s.replace(hit[0], hit[1])
            write(partial, s)
            print("    ss_partial_apply.sh: patched")
        else:
            warn("ss_partial_apply.sh: cron field regex not found")


# --------------------------------------------------------------------------
# 4) Dedicated cron-only save action; never restart the proxy for schedule edits.
# --------------------------------------------------------------------------
AUTO_CRU_FUNCTION = """# [fss_auto_update_cru] Apply only the plugin auto-update cron entry.
auto_update_cron_expr() {
\tlocal mode="${ss_basic_auto_update:-1}"
\tlocal hour="${ss_basic_auto_update_time:-5}"
\tlocal min="${ss_basic_auto_update_min:-30}"
\tlocal week="${ss_basic_auto_update_week:-1}"
\tlocal day="${ss_basic_auto_update_day:-1}"
\trule_update_uint_in_range "$hour" 0 23 || return 1
\trule_update_uint_in_range "$min" 0 59 || return 1
\thour=$(rule_update_strip_zeros "$hour")
\tmin=$(rule_update_strip_zeros "$min")
\tcase "$mode" in
\t1) printf '%s %s * * *\\n' "$min" "$hour" ;;
\t2)
\t\trule_update_uint_in_range "$week" 1 7 || return 1
\t\tweek=$(rule_update_strip_zeros "$week")
\t\t[ "$week" -ne 7 ] || week=0
\t\tprintf '%s %s * * %s\\n' "$min" "$hour" "$week"
\t\t;;
\t3)
\t\trule_update_uint_in_range "$day" 1 31 || return 1
\t\tday=$(rule_update_strip_zeros "$day")
\t\tprintf '%s %s %s * *\\n' "$min" "$hour" "$day"
\t\t;;
\t0) return 2 ;;
\t*) return 1 ;;
\tesac
}

change_auto_cru() {
\tlocal schedule rc
\tread_cron_settings || return 1
\tcru d ssautoupdate >/dev/null 2>&1 || :
\tif [ "${ss_basic_auto_update:-1}" = "0" ]; then
\t\tupdate_log "插件自动更新已关闭。"
\t\treturn 0
\tfi
\tschedule=$(auto_update_cron_expr) || {
\t\tupdate_log "插件自动更新时间设置无效，请检查周期、日期和时间。"
\t\treturn 1
\t}
\tcru a ssautoupdate "$schedule /bin/sh /koolshare/scripts/ss_update.sh 0 scheduled" || return 1
\tupdate_log "插件自动更新计划已保存（cron: $schedule）。"
}
"""
cron_lib = ROOT / "fancyss/scripts/ss_cron.sh"
if cron_lib.exists():
    s = read(cron_lib)
    if "[fss_auto_update_cru]" in s:
        print("    ss_cron.sh: dedicated auto-update cron action already patched")
    else:
        anchor = "write_cron_job() {\n"
        if s.count(anchor) == 1:
            write(cron_lib, s.replace(anchor, AUTO_CRU_FUNCTION + "\n" + anchor, 1))
            print("    ss_cron.sh: dedicated auto-update cron action patched")
        else:
            warn("ss_cron.sh: write_cron_job anchor not found")

rule_script = ROOT / "fancyss/scripts/ss_rule_update.sh"
if rule_script.exists():
    s = read(rule_script)
    case_old = """2:*:1|2:*:2)
\tcase "$1" in ''|*[!0-9]*) exit 1 ;; esac
\taction=update; [ "$2" != 1 ] || action=settings ;;
"""
    case_new = """2:*:1|2:*:2)
\tcase "$1" in ''|*[!0-9]*) exit 1 ;; esac
\taction=update; [ "$2" != 1 ] || action=settings ;;
2:*:3)
\tcase "$1" in ''|*[!0-9]*) exit 1 ;; esac
\taction=auto_settings ;;
"""
    if "2:*:3)" not in s:
        if s.count(case_old) == 1:
            s = s.replace(case_old, case_new, 1)
        else:
            warn("ss_rule_update.sh: settings action anchor not found")
    dispatch_lines = s.splitlines()
    dispatch_index = next((
        i for i, line in enumerate(dispatch_lines)
        if 'if [ "$action" = settings ]' in line and 'rule_worker "$action"' in line
    ), None)
    if dispatch_index is not None:
        indent = dispatch_lines[dispatch_index][:len(dispatch_lines[dispatch_index]) - len(dispatch_lines[dispatch_index].lstrip())]
        dispatch_lines[dispatch_index] = indent + 'if [ "$action" = settings ]; then change_cru; elif [ "$action" = auto_settings ]; then change_auto_cru; else rule_worker "$action"; fi'
        s = "\n".join(dispatch_lines) + ("\n" if s.endswith("\n") else "")
        write(rule_script, s)
        print("    ss_rule_update.sh: auto-update cron-only action patched")
    elif any('auto_settings' in line and 'change_auto_cru' in line for line in dispatch_lines):
        print("    ss_rule_update.sh: auto-update cron-only action already patched")
    else:
        raise SystemExit("ERROR: ss_rule_update.sh action dispatch anchor not found; refusing to build without auto-update save handler")
else:
    warn("ss_rule_update.sh not found")

update_script = ROOT / "fancyss/scripts/ss_update.sh"
if update_script.exists():
    s = read(update_script)
    if "*:scheduled)" in s:
        print("    ss_update.sh: scheduled update entry already patched")
    else:
        anchor = """*:update-prerelease)
\tupdate_rpc "$1" update_ss prerelease
\t;;
"""
        block = anchor + """*:scheduled)
\tupdate_rpc "$1" update_ss auto
\t;;
"""
        if s.count(anchor) == 1:
            write(update_script, s.replace(anchor, block, 1))
            print("    ss_update.sh: scheduled update entry patched")
        else:
            warn("ss_update.sh: scheduled entry anchor not found")
else:
    warn("ss_update.sh not found")

# Register plugin updates at boot even when the proxy service itself is disabled.
AUTO_BOOT_CRON_FUNCTION = """# [fss_auto_update_boot] keep plugin updates independent from proxy enable state.
register_auto_update_cron() {
	local mode hour min week day schedule=""
	type cru >/dev/null 2>&1 || return 0
	mode="$(dbus get ss_basic_auto_update 2>/dev/null)"; [ -n "$mode" ] || mode=1
	hour="$(dbus get ss_basic_auto_update_time 2>/dev/null)"; [ -n "$hour" ] || hour=5
	min="$(dbus get ss_basic_auto_update_min 2>/dev/null)"; [ -n "$min" ] || min=30
	week="$(dbus get ss_basic_auto_update_week 2>/dev/null)"; [ -n "$week" ] || week=1
	day="$(dbus get ss_basic_auto_update_day 2>/dev/null)"; [ -n "$day" ] || day=1
	cru d ssautoupdate >/dev/null 2>&1 || :
	case "$hour" in ''|*[!0-9]*) hour=5 ;; esac
	[ "$hour" -le 23 ] || hour=5
	case "$min" in ''|*[!0-9]*) min=30 ;; esac
	[ "$min" -le 59 ] || min=30
	case "$mode" in
	1) schedule="$min $hour * * *" ;;
	2)
		case "$week" in 1|2|3|4|5|6|7) ;; *) week=1 ;; esac
		[ "$week" != 7 ] || week=0
		schedule="$min $hour * * $week"
		;;
	3)
		case "$day" in ''|*[!0-9]*) day=1 ;; esac
		[ "$day" -ge 1 ] && [ "$day" -le 31 ] || day=1
		schedule="$min $hour $day * *"
		;;
	esac
	if [ -n "$schedule" ]; then
		cru a ssautoupdate "$schedule /bin/sh /koolshare/scripts/ss_update.sh 0 scheduled"
	fi
}
"""
config = ROOT / "fancyss/ss/ssconfig.sh"
if config.exists():
    s = read(config)
    if 'host_service "$@"' in s:
        if "[fss_auto_update_boot]" not in s:
            source_anchor = '. /koolshare/scripts/ss_log.sh\n'
            action_anchor = '\thost_service "$@"\n'
            if s.count(source_anchor) != 1:
                raise SystemExit("ERROR: ssconfig.sh log source anchor not unique for boot auto-update")
            if s.count(action_anchor) != 1:
                raise SystemExit("ERROR: ssconfig.sh host_service dispatch anchor not unique for boot auto-update")
            s = s.replace(source_anchor, source_anchor + AUTO_BOOT_CRON_FUNCTION + "\n", 1)
            call = '\t\tcase "$SERVICE_ACTION" in\n\t\tstart|start_nat|restart|apply) register_auto_update_cron ;;\n\t\tesac\n'
            s = s.replace(action_anchor, call + action_anchor, 1)
            write(config, s)
            print("    ssconfig.sh: auto-update scheduler registered before host_service (even when proxy disabled)")
        else:
            print("    ssconfig.sh: host_service auto-update boot scheduler already patched")
    else:
        if "[fss_auto_update_boot]" not in s:
            anchor = "write_cron_job() {\n"
            if s.count(anchor) == 1:
                s = s.replace(anchor, AUTO_BOOT_CRON_FUNCTION + "\n" + anchor, 1)
            else:
                warn("ssconfig.sh: write_cron_job anchor not found for boot scheduler")
        start_anchor = """start)
\t# start on wan-start
\tset_lock
\tif [ "$ss_basic_enable" == "1" ]; then"""
        start_new = """start)
\t# start on wan-start
\tset_lock
\tregister_auto_update_cron
\tif [ "$ss_basic_enable" == "1" ]; then"""
        if start_anchor in s:
            s = s.replace(start_anchor, start_new, 1)
        elif "register_auto_update_cron" not in s:
            warn("ssconfig.sh: boot scheduler call anchor not found")
        write(config, s)
        print("    ssconfig.sh: auto-update scheduler registered at boot")
else:
    warn("ssconfig.sh not found for boot scheduler")


# --------------------------------------------------------------------------
# 5) Authorize the dedicated plugin auto-update form fields and load them
#    before applying its cron entry. The action is separately allowlisted
#    in ss_admin_policy.sh; the field schema must agree with that policy.
# --------------------------------------------------------------------------
fields_script = ROOT / "fancyss/scripts/ss_admin_fields.sh"
if fields_script.exists():
    fields = read(fields_script)
    marker = '[fss_auto_update_admin_fields]'
    if marker not in fields:
        old = '''\t\t\telif $op == "rule-update" then false'''
        new = '''\t\t\telif $op == "rule-update" and $action == "3" then
\t\t\t\tIN("ss_basic_auto_update","ss_basic_auto_update_time","ss_basic_auto_update_min","ss_basic_auto_update_week","ss_basic_auto_update_day")
\t\t\telif $op == "rule-update" then false'''
        if fields.count(old) != 1:
            raise SystemExit("ERROR: ss_admin_fields.sh rule-update field policy anchor not unique")
        fields = fields.replace(old, new, 1)
        fields = fields.replace(
            'elif $op == "rule-update" and $action == "3" then',
            '# ' + marker + '\n\t\t\telif $op == "rule-update" and $action == "3" then',
            1,
        )
        write(fields_script, fields)
        print("    ss_admin_fields.sh: plugin auto-update fields explicitly authorized")
    else:
        print("    ss_admin_fields.sh: plugin auto-update field policy already patched")
else:
    raise SystemExit("ERROR: ss_admin_fields.sh not found; cannot authorize plugin auto-update settings")


# Load the five auto-update fields inside read_cron_settings().
# Use line-based editing: upstream keeps this list on continued shell lines.
cron_lib = ROOT / "fancyss/scripts/ss_cron.sh"
if not cron_lib.exists():
    raise SystemExit("ERROR: ss_cron.sh not found; cannot load plugin auto-update settings")

cron_lines = read(cron_lib).splitlines(keepends=True)
func_start = next((i for i, line in enumerate(cron_lines)
                   if line.strip() == "read_cron_settings() {"), None)
if func_start is None:
    raise SystemExit("ERROR: read_cron_settings() not found in ss_cron.sh")

func_end = next((i for i in range(func_start + 1, len(cron_lines))
                 if cron_lines[i].strip() == "}"), None)
if func_end is None:
    raise SystemExit("ERROR: read_cron_settings() closing brace not found")

required_keys = (
    "ss_basic_auto_update",
    "ss_basic_auto_update_time",
    "ss_basic_auto_update_min",
    "ss_basic_auto_update_week",
    "ss_basic_auto_update_day",
)
read_block = "".join(cron_lines[func_start:func_end + 1])
missing = [key for key in required_keys if key not in read_block]
if missing:
    key_line = next((i for i in range(func_start + 1, func_end)
                     if cron_lines[i].startswith("\tfor key in ")), None)
    if key_line is None:
        raise SystemExit("ERROR: for-key list not found inside read_cron_settings()")
    prefix = "\tfor key in "
    original = cron_lines[key_line][len(prefix):]
    cron_lines[key_line] = prefix + " ".join(required_keys) + " " + chr(92) + "\n"
    cron_lines.insert(key_line + 1, "\t\t" + original)
    updated_block = "".join(cron_lines[func_start:func_end + 2])
    if any(key not in updated_block for key in required_keys):
        raise SystemExit("ERROR: failed to inject all auto-update fields into cron input loader")
    write(cron_lib, "".join(cron_lines))
    print("    ss_cron.sh: plugin auto-update DBus fields added to cron input loader")
else:
    print("    ss_cron.sh: plugin auto-update DBus fields already present in cron input loader")



# Security bridge: action 3 is exclusively the plugin auto-update schedule.
fields_lib = ROOT / "fancyss/scripts/ss_admin_fields.sh"
if fields_lib.exists():
    f = read(fields_lib)
    old = chr(9) * 3 + 'elif $op == "rule-update" and $action == "1" then'
    new = old + chr(10) + chr(9) * 4 + 'IN("ss_basic_auto_update","ss_basic_auto_update_time","ss_basic_auto_update_min","ss_basic_auto_update_week","ss_basic_auto_update_day")' + chr(10) + old
    if 'elif $op == "rule-update" and $action == "3" then' not in f:
        if f.count(old) != 1:
            raise SystemExit("ERROR: cannot locate unique rule-update whitelist in ss_admin_fields.sh")
        f = f.replace(old, new, 1)
        write(fields_lib, f)
        print("    ss_admin_fields.sh: action 3 auto-update fields whitelisted")

rule_script = ROOT / "fancyss/scripts/ss_rule_update.sh"
if rule_script.exists():
    f = read(rule_script)
    if "2:*:3)" not in f:
        anchor = ("2:*:1|2:*:2)" + chr(10)
                  + chr(9) + 'case "$1" in \'\'|*[!0-9]*) exit 1 ;; esac' + chr(10)
                  + chr(9) + 'action=update; [ "$2" != 1 ] || action=settings ;;')
        if f.count(anchor) != 1:
            raise SystemExit("ERROR: cannot locate unique rule-update action parser")
        injected = (anchor + chr(10) + "2:*:3)" + chr(10)
                    + chr(9) + 'case "$1" in \'\'|*[!0-9]*) exit 1 ;; esac' + chr(10)
                    + chr(9) + "action=auto_settings ;;")
        f = f.replace(anchor, injected, 1)
    old_dispatch = 'if [ "$action" = settings ]; then change_cru; else rule_worker "$action"; fi'
    new_dispatch = 'if [ "$action" = settings ]; then change_cru; elif [ "$action" = auto_settings ]; then change_auto_cru; else rule_worker "$action"; fi'
    if old_dispatch in f:
        f = f.replace(old_dispatch, new_dispatch, 1)
    elif new_dispatch not in f:
        raise SystemExit("ERROR: cannot locate rule-update action dispatcher")
    write(rule_script, f)
    print("    ss_rule_update.sh: action 3 dispatched to auto-update cron handler")

policy = ROOT / "fancyss/scripts/ss_admin_policy.sh"
if policy.exists():
    f = read(policy)
    if '2:rule-update) case "$2" in 1|2|3) return 0 ;; *) return 1 ;; esac ;;' not in f:
        raise SystemExit("ERROR: rule-update action policy anchor not found")
    print("    ss_admin_policy.sh: rule-update action 3 permitted")
