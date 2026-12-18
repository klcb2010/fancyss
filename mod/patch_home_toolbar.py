#!/usr/bin/env python3
"""通过 mod 注入移除首页「更新日志」和「插件帮助」按钮。

不直接修改上游 Module_shadowsocks.asp；每次构建时由 mod/apply.sh 注入。
保留「检查并更新」及「当前版本」区域。幂等且对锚点做严格校验。
"""
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = root / "fancyss/webs/Module_shadowsocks.asp"
if not target.exists():
    raise SystemExit("ERROR: Module_shadowsocks.asp not found")

text = target.read_text(encoding="utf-8", errors="surrogateescape")
if 'onclick="pop_help()">插件帮助</a>' not in text and ">更新日志</a>" not in text:
    print("    home toolbar: already patched")
    raise SystemExit(0)

pattern = re.compile(
    r'(?P<version><div id="ss_version_show">.*?</div>)'
    r'\s*<div>\s*<a type="button" class="ss_btn" target="_blank" '
    r'href="https://github\.com/hq450/fancyss/blob/3\.0/Changelog\.txt">更新日志</a>\s*</div>'
    r'\s*<div>\s*<a type="button" class="ss_btn" href="javascript:void\(0\);" '
    r'onclick="pop_help\(\)">插件帮助</a>\s*</div>',
    re.S,
)
updated, count = pattern.subn(r"\g<version>", text, count=1)
if count != 1:
    raise SystemExit("ERROR: expected exactly one home toolbar block; refusing unsafe patch")
target.write_text(updated, encoding="utf-8", errors="surrogateescape")
print("    home toolbar: removed changelog/help buttons")
