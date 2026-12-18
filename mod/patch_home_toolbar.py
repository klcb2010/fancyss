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

# 修复检查更新按钮背景只剩左侧色块、文字溢出按钮的问题。
toolbar_css = """.ss-switch-toolbar #update_button{display:inline-flex!important;flex:0 0 auto!important;width:auto!important;min-width:0!important;align-items:center!important;}
.ss-switch-toolbar #update_button #updateBtn{display:inline-flex!important;flex:0 0 auto!important;width:auto!important;min-width:0!important;max-width:none!important;box-sizing:border-box!important;align-items:center!important;justify-content:center!important;padding:5px 12px!important;white-space:nowrap!important;}"""
if toolbar_css not in text:
    style_anchor = ".ss-switch-toolbar #ss_version_show{white-space:nowrap;}"
    if text.count(style_anchor) != 1:
        raise SystemExit("ERROR: toolbar CSS anchor not found or duplicated")
    text = text.replace(style_anchor, style_anchor + "\n" + toolbar_css, 1)

# 分别按按钮文字定位，兼容上游调整链接属性/换行格式。
for label, pattern in (
    ("更新日志", r'<div\\b[^>]*>\\s*<a\\b[^>]*>\\s*更新日志\\s*</a>\\s*</div>'),
    ("插件帮助", r'<div\\b[^>]*>\\s*<a\\b[^>]*>\\s*插件帮助\\s*</a>\\s*</div>'),
):
    text, count = re.subn(pattern, "", text, count=1, flags=re.S)
    if count == 0:
        print(f"    home toolbar: {label} button already absent")
    else:
        print(f"    home toolbar: removed {label} button")

target.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    home toolbar: update button sizing injected")
