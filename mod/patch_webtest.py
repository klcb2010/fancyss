#!/usr/bin/env python3
"""Repair stale webtest locks and cap AnyTLS/cache concurrency on 1GB routers."""
import pathlib
import re
import sys
ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = ROOT / "fancyss/scripts/ss_webtest.sh"
if not target.exists():
    print("    WARNING: fancyss/scripts/ss_webtest.sh not found")
    sys.exit(0)
text = target.read_text(encoding="utf-8", errors="surrogateescape")
changed = False

MARK = "fss_webtest_lock_selfheal"
if MARK in text:
    print("    ss_webtest.sh: lock selfheal already patched")
else:
    old = '''wt_has_active_test_runner() {
\tlocal self_pid="\${1:-$$}"

\t[ -f "/tmp/webtest.lock" ] && return 0
'''
    new = '''wt_has_active_test_runner() {
\tlocal self_pid="\${1:-$$}"

\tif [ -f "/tmp/webtest.lock" ]; then
\t\t# fss_webtest_lock_selfheal: clear stale lock after a killed test worker.
\t\tlocal _lock_pid="" _lock_age=0 _now=0 _mtime=0
\t\t[ -f "\${WT_WEBTEST_PID_FILE}" ] && _lock_pid="$(cat "\${WT_WEBTEST_PID_FILE}" 2>/dev/null)"
\t\t_now=$(date +%s 2>/dev/null || echo 0)
\t\t_mtime=$(date -r /tmp/webtest.lock +%s 2>/dev/null || echo 0)
\t\tcase "\${_now}" in ''|*[!0-9]*) _now=0 ;; esac
\t\tcase "\${_mtime}" in ''|*[!0-9]*) _mtime=0 ;; esac
\t\tif [ "\${_now}" -gt 0 ] && [ "\${_mtime}" -gt 0 ] && [ "\${_now}" -ge "\${_mtime}" ]; then
\t\t\t_lock_age=$((_now - _mtime))
\t\tfi
\t\tif [ -n "\${_lock_pid}" ] && ps w 2>/dev/null | awk -v p="\${_lock_pid}" '$1 == p && /ss_webtest\\.sh/ {found=1} END {exit(found ? 0 : 1)}'; then
\t\t\treturn 0
\t\tfi
\t\tif [ -z "\${_lock_pid}" ] && [ "\${_lock_age}" -lt 1800 ]; then
\t\t\treturn 0
\t\tfi
\t\techo "$(date "+%Y-%m-%d %H:%M:%S") 清理残留测速锁（pid=\${_lock_pid:-无}，age=\${_lock_age}s）" >> /tmp/upload/ss_log.txt 2>/dev/null
\t\trm -f /tmp/webtest.lock "\${WT_WEBTEST_PID_FILE}" >/dev/null 2>&1
\tfi
'''
    if text.count(old) == 1:
        text = text.replace(old, new, 1); changed = True
        print("    ss_webtest.sh: lock selfheal patched")
    else:
        print("    WARNING: wt_has_active_test_runner anchor not found (%d)" % text.count(old))

profile_re = re.compile(r"(?ms)^\taarch64_3plus_1g\)\n(.*?)^\t\t;;")
match = profile_re.search(text)
if not match:
    print("    WARNING: aarch64 1GB profile anchor not found")
else:
    body = match.group(1)
    body2, n_any = re.subn(r"(?m)^\t\tWT_ANYTLS_THREADS=\d+\s*$", "\t\tWT_ANYTLS_THREADS=1", body, count=1)
    body3, n_cache = re.subn(r"(?m)^\t\tWT_CACHE_BUILD_THREADS=\d+\s*$", "\t\tWT_CACHE_BUILD_THREADS=1", body2, count=1)
    if n_any != 1 or n_cache != 1:
        print("    WARNING: 1GB profile concurrency fields not found")
    elif body3 != body:
        text = text[:match.start(1)] + body3 + text[match.end(1):]
        changed = True
        print("    ss_webtest.sh: aarch64 1GB AnyTLS/cache threads -> 1")
    else:
        print("    ss_webtest.sh: 1GB concurrency already adjusted")

if changed:
    target.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    ss_webtest.sh: done")
