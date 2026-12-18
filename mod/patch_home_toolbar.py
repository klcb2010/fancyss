#!/usr/bin/env python3
"""通过 mod 注入移除首页「更新日志」和「插件帮助」按钮，并修复更新按钮尺寸。"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = root / "fancyss/webs/Module_shadowsocks.asp"
if not target.exists():
    raise SystemExit("ERROR: Module_shadowsocks.asp not found")

text = target.read_text(encoding="utf-8", errors="surrogateescape")

toolbar_css = """.ss-switch-toolbar #update_button{display:inline-flex!important;flex:0 0 auto!important;width:auto!important;min-width:0!important;align-items:center!important;}
.ss-switch-toolbar #update_button #updateBtn{display:inline-flex!important;flex:0 0 auto!important;width:auto!important;min-width:0!important;max-width:none!important;box-sizing:border-box!important;align-items:center!important;justify-content:center!important;padding:5px 12px!important;white-space:nowrap!important;}"""
if toolbar_css not in text:
    style_anchor = ".ss-switch-toolbar #ss_version_show{white-space:nowrap;}"
    if text.count(style_anchor) != 1:
        raise SystemExit("ERROR: toolbar CSS anchor not found or duplicated")
    text = text.replace(style_anchor, style_anchor + chr(10) + toolbar_css, 1)

# 只在首页工具栏内部查找，避免误删订阅日志等其他模块的 DOM。
toolbar_start = text.find('<div class="ss-switch-toolbar">')
if toolbar_start < 0:
    raise SystemExit("ERROR: home toolbar not found")
toolbar_end = text.find("</td>", toolbar_start)
if toolbar_end < 0:
    raise SystemExit("ERROR: home toolbar boundary not found")

for label in ("更新日志", "插件帮助"):
    pos = text.find(label, toolbar_start, toolbar_end)
    if pos < 0:
        print("    home toolbar: already absent " + label)
        continue
    start = text.rfind("<div", toolbar_start, pos)
    end = text.find("</div>", pos, toolbar_end)
    if start < 0 or end < 0:
        raise SystemExit("ERROR: cannot locate toolbar wrapper for " + label)
    text = text[:start] + text[end + len("</div>"):]
    toolbar_end -= end + len("</div>") - start
    print("    home toolbar: removed " + label)

target.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    home toolbar: update button sizing injected")
