#!/usr/bin/env python3
"""ss_webtest.sh 残留锁自愈。

一次测速异常中断（被杀/重启）会留下 /tmp/webtest.lock，
之后 wt_has_active_test_runner 只要看到这个文件就认为"已有测速在跑"，
于是每一次定时测速（cron 里的 ss_webtest.sh 2）都直接 return 0，
页面上永远不会有延迟数字，且不会自我恢复。

补丁逻辑：锁文件存在时先确认：
  1. /tmp/webtest.pid 记录的进程仍然存活且是 ss_webtest.sh；或
  2. 锁文件是 30 分钟内创建的（可能正在初始化，pid 文件还没写）
否则判定为残留锁，删除 lock 与 pid 文件，继续正常测速。

幂等：已打过补丁则跳过。
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = ROOT / "fancyss/scripts/ss_webtest.sh"
MARK = "fss_webtest_lock_selfheal"

if not target.exists():
    print("    WARNING: fancyss/scripts/ss_webtest.sh not found")
    sys.exit(0)

text = target.read_text(encoding="utf-8", errors="surrogateescape")
if MARK in text:
    print("    ss_webtest.sh: already patched")
    sys.exit(0)

old = '''wt_has_active_test_runner() {
\tlocal self_pid="${1:-$$}"

\t[ -f "/tmp/webtest.lock" ] && return 0
'''

new = '''wt_has_active_test_runner() {
\tlocal self_pid="${1:-$$}"

\tif [ -f "/tmp/webtest.lock" ]; then
\t\t# fss_webtest_lock_selfheal: 锁存在但没有对应进程时视为残留并清理，
\t\t# 否则一次异常中断会让之后所有定时测速永久跳过。
\t\tlocal _lock_pid="" _lock_age=0 _now=0 _mtime=0
\t\t[ -f "${WT_WEBTEST_PID_FILE}" ] && _lock_pid="$(cat "${WT_WEBTEST_PID_FILE}" 2>/dev/null)"
\t\t_now=$(date +%s 2>/dev/null || echo 0)
\t\t_mtime=$(date -r /tmp/webtest.lock +%s 2>/dev/null || echo 0)
\t\tcase "${_now}" in ''|*[!0-9]*) _now=0 ;; esac
\t\tcase "${_mtime}" in ''|*[!0-9]*) _mtime=0 ;; esac
\t\tif [ "${_now}" -gt 0 ] && [ "${_mtime}" -gt 0 ] && [ "${_now}" -ge "${_mtime}" ]; then
\t\t\t_lock_age=$((_now - _mtime))
\t\tfi
\t\tif [ -n "${_lock_pid}" ] && \\
\t\t\tps w 2>/dev/null | awk -v p="${_lock_pid}" '$1 == p && /ss_webtest\\.sh/ {found=1} END {exit(found ? 0 : 1)}'; then
\t\t\treturn 0
\t\tfi
\t\tif [ -z "${_lock_pid}" ] && [ "${_lock_age}" -lt 1800 ]; then
\t\t\treturn 0
\t\tfi
\t\techo "$(date "+%Y-%m-%d %H:%M:%S") 清理残留测速锁（pid=${_lock_pid:-无}，age=${_lock_age}s）" >> /tmp/upload/ss_log.txt 2>/dev/null
\t\trm -f /tmp/webtest.lock "${WT_WEBTEST_PID_FILE}" >/dev/null 2>&1
\tfi
'''

if text.count(old) != 1:
    print("    WARNING: wt_has_active_test_runner anchor not found (%d)" % text.count(old))
    sys.exit(0)

text = text.replace(old, new)
# ---------------------------------------------------------------
# 第二处：AnyTLS 批量测速并发 2 -> 1
# 1GB 内存的路由器（aarch64_3plus_1g 档）并发 2 时会同时拉起
# 2 个 anytls-zig + 2 份 webtest-tool，峰值内存容易被固件的
# 进程监控 SIGKILL（表现为 "Killed" 且 dmesg 无 OOM 记录）。
# ---------------------------------------------------------------
old_thr = ('\taarch64_3plus_1g)\n'
           '\t\tWT_LOW_END=0\n'
           '\t\tWT_XRAY_THREADS=12\n'
           '\t\tWT_SSR_THREADS=4\n'
           '\t\tWT_TUIC_THREADS=2\n'
           '\t\tWT_NAIVE_THREADS=2\n'
           '\t\tWT_ANYTLS_THREADS=2\n')
new_thr = ('\taarch64_3plus_1g)\n'
           '\t\tWT_LOW_END=0\n'
           '\t\tWT_XRAY_THREADS=12\n'
           '\t\tWT_SSR_THREADS=4\n'
           '\t\tWT_TUIC_THREADS=2\n'
           '\t\tWT_NAIVE_THREADS=2\n'
           '\t\tWT_ANYTLS_THREADS=1\n')

if text.count(old_thr) == 1:
    text = text.replace(old_thr, new_thr)
    print("    ss_webtest.sh: anytls threads 2 -> 1")
elif "WT_ANYTLS_THREADS=1" in text and "fss_webtest_lock_selfheal" in text:
    print("    ss_webtest.sh: threads already adjusted")
else:
    print("    WARNING: anytls thread profile anchor not found")

target.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    ss_webtest.sh: patched")
