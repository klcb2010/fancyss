#!/usr/bin/env python3
"""Restore the fork's simplified rule-update schedule in the shunt-v2 Vue UI."""
import pathlib
import re
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")

def read(path):
    return path.read_text(encoding="utf-8", errors="surrogateescape")

def write(path, value):
    path.write_text(value, encoding="utf-8", errors="surrogateescape")

def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise SystemExit("ERROR: %s anchor expected once, found %d" % (label, count))
    return text.replace(old, new, 1)

def remove_select(text, marker):
    pos = text.find(marker)
    if pos < 0:
        return text
    end = text.find("</select>", pos)
    if end < 0:
        raise SystemExit("ERROR: unterminated select for " + marker)
    return text[:pos] + text[end + len("</select>"):]

def remove_input(text, marker):
    pos = text.find(marker)
    if pos < 0:
        return text
    end = text.find("/>", pos)
    if end < 0:
        raise SystemExit("ERROR: unterminated input for " + marker)
    return text[:pos] + text[end + 2:]

# 1) Normalize legacy interval/custom modes to disabled when loading settings,
#    and only write the four supported schedule fields back to DBus.
host = ROOT / "webs/src/runtime/host.js"
if not host.exists():
    raise SystemExit("ERROR: webs/src/runtime/host.js not found")
h = read(host)
old_mode = "mode: String(db_ss.ss_basic_rule_update || '0'),"
new_mode = "mode: ['0', '1', '2', '3'].includes(String(db_ss.ss_basic_rule_update || '0')) ? String(db_ss.ss_basic_rule_update || '0') : '0',"
if "fss_rule_schedule_simple_v2" not in h:
    h = replace_once(h, old_mode, "// fss_rule_schedule_simple_v2: retire interval/custom modes.\n          " + new_mode, "rule schedule snapshot mode")
    pattern = re.compile(
        r"    saveRuleSchedule\(sched\) \{\n.*?\n    \},\n    saveAutoUpdateSchedule\(sched\) \{",
        re.S,
    )
    replacement = """    // fss_rule_schedule_simple_v2: only disabled/daily/weekly/monthly schedules.
    saveRuleSchedule(sched) {
      const mode = String(sched.mode ?? '0');
      const hour = String(sched.hour ?? '4');
      const min = String(sched.min ?? '0');
      const week = String(sched.week ?? '1');
      const day = String(sched.day ?? '1');
      const validInt = (value, low, high) => /^\\d+$/.test(value) && Number(value) >= low && Number(value) <= high;
      if (!['0', '1', '2', '3'].includes(mode)) return Promise.resolve({ ok: false, message: '规则自动更新周期无效' });
      if (mode !== '0' && (!validInt(hour, 0, 23) || !validInt(min, 0, 59))) {
        return Promise.resolve({ ok: false, message: '请选择有效的规则更新时间' });
      }
      if (mode === '2' && !validInt(week, 1, 7)) return Promise.resolve({ ok: false, message: '请选择有效的星期' });
      if (mode === '3' && !validInt(day, 1, 31)) return Promise.resolve({ ok: false, message: '请选择有效的日期' });
      const dbus_post = {
        ss_basic_rule_update: mode,
        ss_basic_rule_update_time: hour,
        ss_basic_rule_update_min: min,
        ss_basic_rule_update_week: week,
        ss_basic_rule_update_day: day,
      };
      Object.assign(db_ss, dbus_post);
      push_data('ss_rule_update.sh', 1, dbus_post);
      return Promise.resolve({ ok: true });
    },
    saveAutoUpdateSchedule(sched) {"""
    h, count = pattern.subn(lambda _match: replacement, h, count=1)
    if count != 1:
        raise SystemExit("ERROR: Vue saveRuleSchedule method boundary not found")
    write(host, h)
    print("    Vue host: rule schedule limited to disabled/daily/weekly/monthly")
else:
    print("    Vue host: simplified rule schedule already patched")

# 2) Remove interval and custom-hour controls from the Vue page.
view = ROOT / "webs/src/components/UpdateManagerApp.vue"
if not view.exists():
    raise SystemExit("ERROR: UpdateManagerApp.vue not found")
v = read(view)
if "fss_rule_schedule_simple_v2" not in v:
    v = replace_once(
        v,
        "const showRuleInter = computed(() => ruleSched.value.mode === '4');\nconst showRuleInterHour = computed(() => ruleSched.value.mode === '4' && ruleSched.value.interPre === '2');\nconst showRuleInterDay = computed(() => ruleSched.value.mode === '4' && ruleSched.value.interPre === '3');\nconst showRuleCustom = computed(() => ruleSched.value.mode === '5');\nconst showRuleHour = computed(() => ['1', '2', '3'].includes(ruleSched.value.mode) || (ruleSched.value.mode === '4' && ruleSched.value.interPre === '3'));",
        "// fss_rule_schedule_simple_v2: only fixed calendar schedules remain.\nconst showRuleHour = computed(() => ['1', '2', '3'].includes(ruleSched.value.mode));",
        "Vue rule schedule computed controls",
    )
    v = replace_once(v, '              <option value="3">每月</option>\n              <option value="4">每隔</option>\n              <option value="5">自定义小时</option>',
                    '              <option value="3">每月</option>',
                    "Vue rule schedule options")
    v = remove_select(v, '<select v-if="showRuleInterHour"')
    v = remove_select(v, '<select v-if="showRuleInterDay"')
    v = remove_select(v, '<select v-if="showRuleInter"')
    v = remove_input(v, '<input\n              v-if="showRuleCustom"')
    v = v.replace(
        "  if (ruleSched.value.mode === '5' && ruleSchedulePreview.value.normalizedCustom) {\n    ruleSched.value.custom = ruleSchedulePreview.value.normalizedCustom;\n  }\n",
        "",
        1,
    )
    v = v.replace(
        "const ruleSchedulePreview = computed(() => buildRuleSchedulePreview(ruleSched.value));",
        "// fss_rule_schedule_simple_v2: legacy interval/custom values are normalized by the host.\nconst ruleSchedulePreview = computed(() => buildRuleSchedulePreview(ruleSched.value));",
        1,
    )
    write(view, v)
    print("    Vue update manager: interval/custom controls removed")
else:
    print("    Vue update manager: simplified rule schedule already patched")

# 3) Ensure legacy DBus modes cannot register a cron task on the new UI path.
cron = ROOT / "fancyss/scripts/ss_cron.sh"
if not cron.exists():
    raise SystemExit("ERROR: fancyss/scripts/ss_cron.sh not found")
c = read(cron)
old_case = 'case "$ss_basic_rule_update" in\n\t1|2|3|4|5)'
new_case = '# fss_rule_schedule_simple_v2: only calendar schedules are supported.\n\tcase "$ss_basic_rule_update" in\n\t1|2|3)'
if "fss_rule_schedule_simple_v2" not in c:
    c = replace_once(c, old_case, new_case, "rule cron registration modes")
    write(cron, c)
    print("    ss_cron.sh: interval/custom modes disabled")
else:
    print("    ss_cron.sh: simplified rule schedule already patched")
