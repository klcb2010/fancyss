#!/usr/bin/env python3
"""ss_webtest.sh 两处修补：

1) 残留锁自愈
   一次测速异常中断会留下 /tmp/webtest.lock，wt_has_active_test_runner 只要看到
   该文件就认为"已有测速在跑"，之后每次定时测速都空跑且不会恢复。
   补丁：锁存在时先校验 pid 文件里的进程是否存活且是 ss_webtest.sh；
   无 pid 文件时以 30 分钟为界；都不满足则判定残留并清理。

2) 1GB 档并发收敛
   aarch64_3plus_1g（GT-AX6000 等）原本 AnyTLS 测速并发 2、缓存构建并发 4，
   同时拉起多个 anytls-zig / webtest-tool，内存紧张时容易被固件监控 SIGKILL
   （表现为 "Killed"、dmesg 无 OOM 记录）。统一改为 1。

幂等：已打过补丁则跳过对应项。
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = ROOT / "fancyss/scripts/ss_webtest.sh"

if not target.exists():
    print("    WARNING: fancyss/scripts/ss_webtest.sh not found")
    sys.exit(0)

text = target.read_text(encoding="utf-8", errors="surrogateescape")
changed = False

# ---------------------------------------------------------------- 1) 锁自愈
MARK = "fss_webtest_lock_selfheal"
if MARK in text:
    print("    ss_webtest.sh: lock selfheal already patched")
else:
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
\t\topen=0; ps w 2>/dev/null | awk -v p="${_lock_pid}" '$1 == p && /ss_webtest\\.sh/ {found=1} END {exit(found ? 0 : 1)}'; then
\t\t\treturn 0
\t\tfi
\t\tif [ -z "${_lock_pid}" ] && [ "${_lock_age}" -lt 1800 ]; then
\t\t\treturn 0
\t\tfi
\t\techo "$(date "+%Y-%m-%d %H:%M:%S") 清理残留测速锁（pid=${_lock_pid:-无}，age=${_lock_age}s）" >> /tmp/upload/ss_log.txt 2>/dev/null
\t\trm -f /tmp/webtest.lock "${WT_WEBTEST_PID_FILE}" >/dev/null 2>&1
\tfi
'''
    # 上面 new 里多写了 "open=0; " 前缀，这里去掉，保持语法干净
    new = new.replace('\t\topen=0; ps w', '\t\tps w')

    if text.count(old) == 1:
        text = text.replace(old, new)
        changed = True
        print("    ss_webtest.sh: lock selfheal patched")
    else:
        print("    WARNING: wt_has_active_test_runner anchor not found (%d)" % text.count(old))

# ---------------------------------------------------------------- 2) 并发收敛
old_thr = ('\taarch64_3plus_1g)\n'
           '\t\tWT_LOW_END=0\n'
           '\t\tWT_XRAY_THREADS=12\n'
           '\t\tWT_SSR_THREADS=4\n'
           '\t\tWT_TUIC_THREADS=2\n'
           '\t\tWT_NAIVE_THREADS=2\n'
           '\t\tWT_ANYTLS_THREADS=2\n'
           '\t\tWT_CACHE_BUILD_THREADS=4\n')
new_thr = ('\taarch64_3plus_1g)\n'
           '\t\tWT_LOW_END=0\n'
           '\t\tWT_XRAY_THREADS=12\n'
           '\t\tWT_SSR_THREADS=4\n'
           '\t\tWT_TUIC_THREADS=2\n'
           '\t\tWT_NAIVE_THREADS=2\n'
           '\t\t# fss_low_mem: 1GB 机型收敛并发，避免峰值被固件监控 SIGKILL\n'
           '\t\tWT_ANYTLS_THREADS=1\n'
           '\t\tWT_CACHE_BUILD_THREADS=1\n')

if text.count(old_thr) == 1:
    text = text.replace(old_thr, new_thr)
    changed = True
    print("    ss_webtest.sh: anytls/cache threads -> 1")
elif new_thr in text:
    print("    ss_webtest.sh: threads already adjusted")
else:
    print("    WARNING: thread profile anchor not found")

if changed:
    target.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    ss_webtest.sh: done")
