#!/usr/bin/env python3
"""Restore the fork's update schedule controls in the upstream shunt-v2 Vue UI."""
import hashlib
import pathlib
import re
import sys
ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
def read(path): return path.read_text(encoding="utf-8", errors="surrogateescape")
def write(path, value): path.write_text(value, encoding="utf-8", errors="surrogateescape")
def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1: raise SystemExit("ERROR: %s anchor expected once, found %d" % (label, count))
    return text.replace(old, new, 1)

host = ROOT / "webs/src/runtime/host.js"
if not host.exists(): raise SystemExit("ERROR: webs/src/runtime/host.js not found")
h = read(host)
key_anchor = """  'ss_basic_rule_update_day', 'ss_basic_rule_update_inter_pre', 'ss_basic_rule_update_inter_hour',
  'ss_basic_rule_update_inter_day', 'ss_basic_rule_update_custom',"""
key_block = key_anchor + """
  'ss_basic_auto_update', 'ss_basic_auto_update_time', 'ss_basic_auto_update_min',
  'ss_basic_auto_update_week', 'ss_basic_auto_update_day',"""
if "'ss_basic_auto_update'" not in h:
    h = replace_once(h, key_anchor, key_block, "Vue DBus input keys")
snap_anchor = """        ruleSchedule: {
          mode: String(db_ss.ss_basic_rule_update || '0'),"""
snap_block = """        autoUpdateSchedule: {
          mode: String(db_ss.ss_basic_auto_update || '1'),
          hour: String(db_ss.ss_basic_auto_update_time ?? '5'),
          min: String(db_ss.ss_basic_auto_update_min ?? '30'),
          week: String(db_ss.ss_basic_auto_update_week || '1'),
          day: String(db_ss.ss_basic_auto_update_day || '1'),
        },
        ruleSchedule: {
          mode: String(db_ss.ss_basic_rule_update || '0'),"""
if "autoUpdateSchedule:" not in h:
    h = replace_once(h, snap_anchor, snap_block, "Vue update snapshot")
h = h.replace("String(sched.hour || '4')", "String(sched.hour ?? '5')")
h = h.replace("String(sched.min || '0')", "String(sched.min ?? '0')")
if "saveAutoUpdateSchedule(sched)" not in h:
    save_anchor = """    updateRulesNow() {
      db_ss.ss_basic_action = '8';"""
    save_block = """    saveAutoUpdateSchedule(sched) {
      const mode = String(sched.mode ?? '0');
      const hour = String(sched.hour ?? '5');
      const min = String(sched.min ?? '30');
      const week = String(sched.week ?? '1');
      const day = String(sched.day ?? '1');
      const validInt = (value, low, high) => /^\\d+$/.test(value) && Number(value) >= low && Number(value) <= high;
      if (!['0', '1', '2', '3'].includes(mode)) return Promise.resolve({ ok: false, message: '自动更新周期无效' });
      if (mode !== '0' && (!validInt(hour, 0, 23) || !validInt(min, 0, 59))) {
        return Promise.resolve({ ok: false, message: '请选择有效的更新时刻' });
      }
      if (mode === '2' && !validInt(week, 1, 7)) return Promise.resolve({ ok: false, message: '请选择有效的星期' });
      if (mode === '3' && !validInt(day, 1, 31)) return Promise.resolve({ ok: false, message: '请选择有效的日期' });
      const dbus_post = {
        ss_basic_auto_update: mode,
        ss_basic_auto_update_time: hour,
        ss_basic_auto_update_min: min,
        ss_basic_auto_update_week: week,
        ss_basic_auto_update_day: day,
      };
      return new Promise((resolve) => {
        const id = 1 + Math.floor(Math.random() * 99999999);
        const onOk = (response) => {
          if (!response || String(response.result) !== String(id)) {
            resolve({ ok: false, message: '服务器未确认插件自动更新设置已保存' });
            return;
          }
          Object.assign(db_ss, dbus_post);
          resolve({ ok: true });
        };
        const onErr = (message) => {
          resolve({ ok: false, message: message || '保存插件自动更新设置失败，请检查登录状态' });
          return true;
        };
        if (typeof w.fssAdminControl !== 'function') {
          resolve({ ok: false, message: '当前管理会话不支持安全设置保存，请刷新页面后重试' });
          return;
        }
        w.fssAdminControl(id, ['rule-update', '3'], dbus_post, onOk, onErr);
      });
    },
    updateRulesNow() {
      db_ss.ss_basic_action = '8';"""
    h = replace_once(h, save_anchor, save_block, "Vue auto-update save method")
write(host, h)
print("    Vue host: auto-update schedule read/save bridge ready")

view = ROOT / "webs/src/components/UpdateManagerApp.vue"
if not view.exists(): raise SystemExit("ERROR: UpdateManagerApp.vue not found")
v = read(view)
state_anchor = "const ruleSchedSaving = ref(false);"
state_block = state_anchor + """
const autoUpdateSched = ref({ mode: '1', hour: '5', min: '30', week: '1', day: '1' });
const autoUpdateSaving = ref(false);
const showAutoUpdateWeek = computed(() => autoUpdateSched.value.mode === '2');
const showAutoUpdateDay = computed(() => autoUpdateSched.value.mode === '3');
const showAutoUpdateTime = computed(() => autoUpdateSched.value.mode !== '0');"""
if "const autoUpdateSched = ref(" not in v:
    v = replace_once(v, state_anchor, state_block, "Vue auto-update state")
snap_anchor = """    if (snap.ruleSummary) ruleSummary.value = snap.ruleSummary;
    if (snap.ruleSchedule) ruleSched.value = { ...ruleSched.value, ...snap.ruleSchedule };"""
snap_block = snap_anchor + """
    if (snap.autoUpdateSchedule) autoUpdateSched.value = { ...autoUpdateSched.value, ...snap.autoUpdateSchedule };"""
if "snap.autoUpdateSchedule" not in v:
    v = replace_once(v, snap_anchor, snap_block, "Vue auto-update snapshot binding")
handler_anchor = "async function handleUpdateRulesNow() {\n  try {"
handler_block = """async function handleSaveAutoUpdateSchedule() {
  if (autoUpdateSaving.value) return;
  autoUpdateSaving.value = true;
  try {
    const res = await pagesHost.value?.saveAutoUpdateSchedule?.({ ...autoUpdateSched.value });
    if (!res || res.ok === false) {
      flashNotice('error', res?.message || '保存插件自动更新设置失败');
      return;
    }
    flashNotice('success', '插件自动更新设置已提交');
  } catch (e) {
    flashNotice('error', e?.message || '保存插件自动更新设置失败');
  } finally {
    autoUpdateSaving.value = false;
  }
}

async function handleUpdateRulesNow() {
  try {"""
if "handleSaveAutoUpdateSchedule()" not in v:
    v = replace_once(v, handler_anchor, handler_block, "Vue auto-update handler")
template_anchor = """    <section class="fss-kv-card">
      <template v-if="!noNodes">"""
template_block = """    <section class="fss-kv-card">
      <div class="fss-kv-band">
        <span class="fss-kv-band-left"><span>插件自动更新</span></span>
        <span class="fss-kv-band-right">
          <span class="fss-badge" :class="autoUpdateSched.mode === '0' ? 'fss-badge--muted' : 'fss-badge--direct'">
            {{ autoUpdateSched.mode === '0' ? '定时关闭' : '定时开启' }}
          </span>
        </span>
      </div>
      <div class="fss-kv-row">
        <div class="fss-kv-key"><HintLabel text="插件自动更新" hint-key="plugin_auto_update" /></div>
        <div class="fss-kv-val">
          <div class="fss-kv-ctrl fss-sched-controls">
            <select v-model="autoUpdateSched.mode" class="fss-select" aria-label="选择插件自动更新周期">
              <option value="0">禁用</option>
              <option value="1">每天</option>
              <option value="2">每周</option>
              <option value="3">每月</option>
            </select>
            <select v-if="showAutoUpdateWeek" v-model="autoUpdateSched.week" class="fss-select fss-sched-sel" aria-label="选择插件自动更新星期">
              <option v-for="w in [['1','周一'],['2','周二'],['3','周三'],['4','周四'],['5','周五'],['6','周六'],['7','周日']]" :key="w[0]" :value="w[0]">{{ w[1] }}</option>
            </select>
            <select v-if="showAutoUpdateDay" v-model="autoUpdateSched.day" class="fss-select fss-sched-sel" aria-label="选择插件自动更新日期">
              <option v-for="d in 31" :key="d" :value="String(d)">{{ d }} 日</option>
            </select>
            <select v-if="showAutoUpdateTime" v-model="autoUpdateSched.hour" class="fss-select fss-sched-sel" aria-label="选择插件自动更新时间">
              <option v-for="h in 24" :key="h - 1" :value="String(h - 1)">{{ String(h - 1).padStart(2, '0') }} 时</option>
            </select>
            <select v-if="showAutoUpdateTime" v-model="autoUpdateSched.min" class="fss-select fss-sched-sel" aria-label="选择插件自动更新分钟">
              <option v-for="m in 60" :key="m - 1" :value="String(m - 1)">{{ String(m - 1).padStart(2, '0') }} 分</option>
            </select>
            <button type="button" class="fss-form-btn" :disabled="autoUpdateSaving" @click="handleSaveAutoUpdateSchedule">
              <FssIcon name="check" size="xs" />
              <span>{{ autoUpdateSaving ? '保存中…' : '保存设置' }}</span>
            </button>
          </div>
          <div class="fss-sched-preview">默认每天 05:30 检查正式版更新；禁用后不会注册自动更新任务。</div>
        </div>
      </div>
      <template v-if="!noNodes">"""
if "plugin_auto_update" not in v:
    v = replace_once(v, template_anchor, template_block, "Vue plugin auto-update UI")
# Keep upstream rule scheduling modes (interval and custom-hour modes) intact.
v = v.replace('<HintLabel text="规则定时更新" hint-key="rule_schedule" />', '<HintLabel text="规则自动更新" hint-key="rule_schedule" />')
write(view, v)
print("    Vue update manager: plugin and rule schedule controls ready")

# The Vue source is bundled into shunt-v2.js. Derive the URL revision from
# the patched source so every UI/backend bridge change invalidates browser cache.
asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"
if asp.exists():
    page = read(asp)
    host_source = read(host)
    view_source = read(view)
    revision = hashlib.sha256((host_source + "\n" + view_source).encode("utf-8")).hexdigest()[:16]
    pattern = re.compile(r'(<script[^>]+src="/res/app/shunt-v2\.js\?v=)[^"]+("></script>)')
    page, count = pattern.subn(lambda m: m.group(1) + "mod-" + revision + m.group(2), page, count=1)
    if count != 1:
        raise SystemExit("ERROR: shunt-v2.js script reference not found or duplicated; refusing stale UI bundle")
    write(asp, page)
    print("    Vue bundle cache revision: mod-" + revision)
