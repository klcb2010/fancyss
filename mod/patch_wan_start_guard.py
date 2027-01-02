#!/usr/bin/env python3
"""Inject the guarded WAN-start fast path into ssconfig.sh.

The upstream file remains untouched in git; mod/apply.sh applies this patch
only to the build workspace. Anchors are strict so upstream drift fails closed.
"""
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = root / "fancyss" / "ss" / "ssconfig.sh"
marker = "mod-wan-start-guard"

if not target.is_file():
    raise SystemExit("ERROR: ssconfig.sh not found")

text = target.read_text(encoding="utf-8", errors="surrogateescape")
# The new upstream service entrypoint delegates start/start_nat/restart to host_service.
# Its verified runtime ledger and transaction checks replace the legacy ssconfig WAN fast path.
if 'host_service "$@"' in text and "All lifecycle actions are handled uniformly" in text:
    print("    ssconfig.sh: upstream host_service lifecycle detected; legacy WAN patch skipped")
    raise SystemExit(0)

if marker in text:
    required = (
        "/koolshare/scripts/ss_wan_start_guard.sh",
        "fss_wan_guard_can_reuse",
        "fss_wan_guard_save",
    )
    missing = [item for item in required if item not in text]
    if missing:
        raise SystemExit("ERROR: incomplete WAN-start guard patch: " + ", ".join(missing))
    print("    ssconfig.sh: WAN-start guard already injected")
    sys.exit(0)

source_anchor = "source /koolshare/scripts/ss_base.sh\n"
if text.count(source_anchor) != 1:
    raise SystemExit("ERROR: ss_base source anchor is missing or ambiguous")
text = text.replace(
    source_anchor,
    source_anchor
    + "# [mod-wan-start-guard] Keep WAN recovery logic in the local injection layer.\n"
    + '[ -r /koolshare/scripts/ss_wan_start_guard.sh ] && . /koolshare/scripts/ss_wan_start_guard.sh\n',
    1,
)

apply_pattern = re.compile(r"(?ms)^apply_ss_by_nat\(\) \{\n.*?^\}\n")
apply_replacement = """apply_ss_by_nat() {
\tlocal trigger="${1:-nat}"
\t# WAN-start may use this path only after the proxy/DNS health and signature checks pass.
\techo_date ======================= 梅林固件 - 【科学上网】 ========================
\techo_date
\techo_date "refresh firewall by ${trigger}!"
\tflush_iptables
\tload_iptables
\techo_date
\techo_date ------------------------ 【科学上网】 启动完毕 ------------------------
}
"""
text, count = apply_pattern.subn(lambda _: apply_replacement, text, count=1)
if count != 1:
    raise SystemExit("ERROR: apply_ss_by_nat function anchor is missing or ambiguous")

start_pattern = re.compile(r"(?ms)^start\)\n.*?(?=^stop\)\n)")
start_replacement = """start)
\t# start on wan-start
\tset_lock
\tif [ "$ss_basic_enable" == "1" ]; then
\t\tlogger "[软件中心]: wan-start启动科学上网插件！"
\t\tstart_ws
\t\tif fss_wan_guard_can_reuse; then
\t\t\tapply_ss_by_nat wan 2>&1 | tee -a "$LOG_FILE" | tee -a "/tmp/upload/ss_wan_log.txt"
\t\telse
\t\t\tapply_ss 2>&1 | tee -a "$LOG_FILE" | tee -a "/tmp/upload/ss_wan_log.txt"
\t\t\tfss_wan_guard_save || echo_date "[wan-guard] 完整启动后健康检查未通过，不保存运行基线。"
\t\tfi
\t\techo XU6J03M6 | tee -a "$LOG_FILE"
\telse
\t\tlogger "[软件中心]: 科学上网插件未开启，不启动！"
\tfi
\tunset_lock
\t;;
"""
text, count = start_pattern.subn(lambda _: start_replacement, text, count=1)
if count != 1:
    raise SystemExit("ERROR: WAN-start case anchor is missing or ambiguous")

restart_pattern = re.compile(r"(?ms)^restart\)\n.*?(?=^flush_nat\)\n)")
restart_replacement = """restart)
\t# start/restart by web or user
\tset_lock
\tstart_ws
\tapply_ss
\tfss_wan_guard_save || echo_date "[wan-guard] 手动重启后健康检查未通过，不保存运行基线。"
\techo_date
\techo_date "Across the Great Wall we can reach every corner in the world!"
\techo_date
\techo_date ======================= 梅林固件 - 【科学上网】 ========================
\tunset_lock
\t;;
"""
text, count = restart_pattern.subn(lambda _: restart_replacement, text, count=1)
if count != 1:
    raise SystemExit("ERROR: manual restart case anchor is missing or ambiguous")

target.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    ssconfig.sh: guarded WAN-start fast path injected")
