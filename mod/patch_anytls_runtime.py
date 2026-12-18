#!/usr/bin/env python3
"""让 AnyTLS 主代理以 anytls-zig 原名运行。

背景：3.6.2.1 起 /koolshare/bin/anytls-zig 是 anytls-zig v0.1.11（同时支持
`-c batch.json` 批量测速和 `-server/--password-file` 单节点主代理）。但
ssconfig.sh 的 start_anytls 在 zig 模式下用 fallback_bin（/koolshare/bin/anytls-zig.bak）
启动，进程 comm 变成 "anytls-zig.bak"。

而 ss_listeners.sh 的 fss_socks_listener 是按 /proc/<pid>/comm 匹配名字
（列表里只有 "anytls-zig"），匹配不到 → prepare() 判定 socks 未就绪 →
页面「国外/国内连接」永远停在「等待...」。

本补丁让 zig 模式优先用 ${anytls_bin}（实际不存在时才退回 .bak），
并把监听检测的进程名统一成 anytls-zig。
"""
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = root / "fancyss" / "ss" / "ssconfig.sh"

MARK = "mod-anytls-runtime"

if not target.is_file():
    print("    WARNING: ssconfig.sh not found")
    sys.exit(0)

text = target.read_text(encoding="utf-8")
if MARK in text:
    print("    ssconfig.sh: anytls runtime already patched")
    sys.exit(0)

start_tok = '\tif [ "${anytls_mode}" = "zig" ]; then\n'
new_block = (
    '\tif [ "${anytls_mode}" = "zig" ]; then\n'
    '\t\t# [mod-anytls-runtime] anytls-zig v0.1.11 同时支持 -c 批量（测速）与\n'
    '\t\t# -server 单节点（主代理），直接用原名启动以保证 /proc/<pid>/comm 为\n'
    '\t\t# anytls-zig；否则 fss_socks_listener 按 comm 名匹配不到监听者，\n'
    '\t\t# 页面状态会永远停留在「等待...」。\n'
    '\t\tlocal zig_bin="${anytls_bin}"\n'
    '\t\t[ -s "${zig_bin}" ] || zig_bin="${fallback_bin}"\n'
    '\t\tif [ -n "${ss_basic_anytls_sni}" ]; then\n'
    '\t\t\trun_bg "${zig_bin}" -server "${server_addr}" --password-file "${pass_file}" -l 127.0.0.1:23456 -sni "${ss_basic_anytls_sni}" "${verify_arg}"\n'
    '\t\telse\n'
    '\t\t\trun_bg "${zig_bin}" -server "${server_addr}" --password-file "${pass_file}" -l 127.0.0.1:23456 "${verify_arg}"\n'
    '\t\tfi\n'
    '\t\tdetect_running_status3 anytls-zig 23456 1 force\n'
    '\telse\n'
    '\t\tdetect_running_status3 anytls-zig 23456 1 force\n'
    '\tfi\n'
)

if text.count(start_tok) != 1:
    print("    WARNING: anytls zig block anchor not unique (%d)" % text.count(start_tok))
    sys.exit(0)

idx = text.index(start_tok)
# 原块从 start_tok 开始，到下一条顶格 "\tfi\n}" 为止（函数结尾）
end_marker = "\n\tfi\n}\n"
end = text.find(end_marker, idx)
if end < 0:
    print("    WARNING: anytls zig block end not found")
    sys.exit(0)

tail = text[end + 5:]  # 保留 "\nfi\n}" 之前的部分被替换
text = text[:idx] + new_block + tail
target.write_text(text, encoding="utf-8")
print("    ssconfig.sh: anytls runtime patched (comm = anytls-zig)")
