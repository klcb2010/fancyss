#!/usr/bin/env python3
"""在 fancyss 仓库内注入「插件自动更新」开关。

由 mod/apply.sh 调用，构建前执行，幂等：
  - fancyss/webs/Module_shadowsocks.asp   更新管理页新增「插件自动更新」下拉 + 保存
  - fancyss/ss/ssconfig.sh                启动/重启时按开关注册 ssautoupdate 定时任务
  - fancyss/scripts/ss_cron.sh            局部应用时同样注册，并读取开关字段
  - fancyss/scripts/ss_partial_apply.sh   让开关字段参与 cron 变更判定

开关字段：ss_basic_auto_update(1/0，缺省=1 即开启)、ss_basic_auto_update_time(0-23，缺省 4)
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
                + '\t  "ss_basic_auto_update_time",\n',
            )
        else:
            ok = False
            warn("field list anchor not found")

        # 1b) 显隐联动
        anchor = '\tshowhide("ss_basic_rule_update_time", a);\n'
        if s.count(anchor) == 1:
            s = s.replace(
                anchor,
                anchor
                + '\tvar _auel = document.getElementById("ss_basic_auto_update");\n'
                + '\tif (_auel) showhide("ss_basic_auto_update_time", _auel.value == "1");\n',
            )
        else:
            ok = False
            warn("update_visibility anchor not found")

        # 1c) 保存逻辑
        anchor = "\tif (arg == 1) {\n"
        block = (
            "\tif (arg == 3) {\n"
            '\t\tdbus_post["ss_basic_auto_update"] = E("ss_basic_auto_update").value;\n'
            '\t\tdbus_post["ss_basic_auto_update_time"] = E("ss_basic_auto_update_time").value;\n'
            '\t\tpush_data("ss_update.sh", "cron", dbus_post);\n'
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
                + prefix + "\t{ id:'ss_basic_auto_update', type:'select', func:'u', style:'width:auto', options:[[\"0\", \"关闭\"], [\"1\", \"开启\"]], value:'1'},\n"
                + prefix + "\t{ id:'ss_basic_auto_update_time', type:'select', style:'width:auto', options:option_ruleu, value:'4'},\n"
                + prefix + "\t{ suffix: '&nbsp;<a type=\"button\" class=\"ss_btn\" style=\"cursor:pointer\" onclick=\"updatelist(3)\">保存设置</a>' },\n"
                + prefix + "]},\n"
            )
            s = s[:line_end] + row + s[line_end:]
        else:
            ok = False
            warn("rule update row not found")

        write(asp, s)
        print("    web ui: patched" if ok else "    web ui: partially patched")

# --------------------------------------------------------------------------
# 2) ssconfig.sh：启动/重启时注册定时任务
# --------------------------------------------------------------------------
CRON_BLOCK_CONFIG = """\t# 定时检查并更新 fancyss 本体（默认开启）
\tcru d ssautoupdate >/dev/null 2>&1
\tif [ "${ss_basic_auto_update:-1}" = "1" ]; then
\t\tauto_update_hour="${ss_basic_auto_update_time:-4}"
\t\techo_date "⏰️fancyss自动更新任务启用，每天${auto_update_hour}:30检测新版本."
\t\tcru a ssautoupdate "30 ${auto_update_hour} * * * /bin/sh /koolshare/scripts/ss_update.sh update >> /tmp/upload/ss_auto_update.log 2>&1"
\telse
\t\techo_date "❎️fancyss自动更新任务未启用！"
\tfi

"""

CRON_BLOCK_CRON = """\t# 定时检查并更新 fancyss 本体（默认开启）
\tcru d ssautoupdate
\tif [ "${ss_basic_auto_update:-1}" = "1" ]; then
\t\tcru a ssautoupdate "30 ${ss_basic_auto_update_time:-4} * * * /bin/sh /koolshare/scripts/ss_update.sh update >> /tmp/upload/ss_auto_update.log 2>&1"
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
    if MARK in s:
        print("    %s: already patched" % path.name)
        continue

    anchor = "write_cron_job() {\n"
    if s.count(anchor) == 1 and block:
        s = s.replace(anchor, anchor + block)
    else:
        warn("%s: write_cron_job anchor not found" % path.name)

    anchor_kill = "kill_cron_job() {\n"
    if s.count(anchor_kill) == 1:
        s = s.replace(anchor_kill, anchor_kill + "\tcru d ssautoupdate >/dev/null 2>&1\n")
    else:
        warn("%s: kill_cron_job anchor not found" % path.name)

    # ss_cron.sh 局部应用时需读取开关字段
    if path.name == "ss_cron.sh":
        anchor_keys = (
            "for key in ss_basic_rule_update ss_basic_rule_update_time "
            "ss_basic_node_update ss_basic_node_update_day ss_basic_node_update_hr \\\n"
        )
        if s.count(anchor_keys) == 1:
            s = s.replace(
                anchor_keys,
                "for key in ss_basic_rule_update ss_basic_rule_update_time "
                "ss_basic_auto_update ss_basic_auto_update_time "
                "ss_basic_node_update ss_basic_node_update_day ss_basic_node_update_hr \\\n",
            )
        else:
            warn("ss_cron.sh: read_cron_settings key list not found")

    write(path, s)
    print("    %s: patched" % path.name)

# --------------------------------------------------------------------------
# 3) ss_partial_apply.sh：开关字段参与 cron 变更判定
# --------------------------------------------------------------------------
partial = ROOT / "fancyss/scripts/ss_partial_apply.sh"
if partial.exists():
    s = read(partial)
    if "auto_update(_time)?" in s:
        print("    ss_partial_apply.sh: already patched")
    else:
        old = "(rule_update(_time)?|node_update(_day|_hr)?"
        new = "(rule_update(_time)?|auto_update(_time)?|node_update(_day|_hr)?"
        if s.count(old) == 1:
            s = s.replace(old, new)
            write(partial, s)
            print("    ss_partial_apply.sh: patched")
        else:
            warn("ss_partial_apply.sh: cron field regex not found")
