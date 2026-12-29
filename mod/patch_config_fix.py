#!/usr/bin/env python3
"""ss_config.sh 的节点保存标记修复。

pre_start() 第二段使用了未定义的变量 ${SCHEMA2_POSTSAVE_IDS_KEY}，
展开后变成 `dbus get` / `dbus remove` 无参数调用，dbus 会打印用法帮助
（"dbus set key=value ..."），还可能把帮助文本当成节点 id 传给
ss_node_postsave.sh。

补丁：统一使用第一段已经在用的 fss_node_postsave_ids，并过滤非"数字+逗号"的内容。
幂等。
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = ROOT / "fancyss/scripts/ss_config.sh"
MARK = "fss_fix_postsave_ids"

if not target.exists():
    print("    WARNING: fancyss/scripts/ss_config.sh not found")
    sys.exit(0)

text = target.read_text(encoding="utf-8", errors="surrogateescape")
if MARK in text:
    print("    ss_config.sh: already patched")
    sys.exit(0)

old = '''\tlocal postsave_ids=""
\tpostsave_ids="$(dbus get ${SCHEMA2_POSTSAVE_IDS_KEY})"
'''

new = '''\t# fss_fix_postsave_ids: 原代码使用了未定义的 SCHEMA2_POSTSAVE_IDS_KEY，
\t# 展开后 dbus get 缺少参数会打印用法帮助，还可能把帮助文本当成节点 id。
\tlocal postsave_ids=""
\tpostsave_ids="$(dbus get fss_node_postsave_ids)"
\tcase "${postsave_ids}" in *[!0-9,]*|'') postsave_ids="" ;; esac
'''

if text.count(old) == 1:
    text = text.replace(old, new)
else:
    print("    ss_config.sh: postsave key bug already fixed upstream (or anchor changed)")

old2 = "\t\tdbus remove ${SCHEMA2_POSTSAVE_IDS_KEY}\n"
new2 = "\t\tdbus remove fss_node_postsave_ids\n"
if text.count(old2) == 1:
    text = text.replace(old2, new2)

# ---------------------------------------------------------------
# 第二处：RPC 模式调用的 ssconfig.sh apply 分支并不存在，
# 导致保存&应用直接返回 0、结果文件仍是 checking，页面报"配置操作未执行"。
# ---------------------------------------------------------------
old_rpc = '\t\tif fss_admin_uint "$1"; then /bin/sh /koolshare/ss/ssconfig.sh apply; else start_fancyss; fi ;;\n'
new_rpc = ('\t\t# fss_fix_apply: ssconfig.sh 没有 apply 分支，RPC 模式改走完整应用（与手动 start 一致）\n'
           '\t\tstart_fancyss ;;\n')

if text.count(old_rpc) == 1:
    text = text.replace(old_rpc, new_rpc)
    print("    ss_config.sh: rpc start branch fixed")
elif "fss_fix_apply" in text:
    print("    ss_config.sh: rpc start branch already fixed")
else:
    print("    WARNING: rpc start branch anchor not found")

target.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    ss_config.sh: patched")
