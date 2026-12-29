#!/usr/bin/env python3
"""Remove the home-toolbar changelog/help buttons in legacy ASP and shunt-v2 Vue."""
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")

# Legacy ASP toolbar: retain compatibility for older upstream UI generations.
asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"
if asp.exists():
    text = asp.read_text(encoding="utf-8", errors="surrogateescape")
    if '<div class="ss-switch-toolbar">' not in text:
        print("    legacy home toolbar: absent on shunt-v2")
    else:
        toolbar_css = """.ss-switch-toolbar #update_button{display:inline-flex!important;flex:0 0 auto!important;width:auto!important;min-width:0!important;align-items:center!important;}
.ss-switch-toolbar #update_button #updateBtn{display:inline-flex!important;flex:0 0 auto!important;width:auto!important;min-width:0!important;max-width:none!important;box-sizing:border-box!important;align-items:center!important;justify-content:center!important;padding:5px 12px!important;white-space:nowrap!important;}"""
        if toolbar_css not in text:
            style_anchor = ".ss-switch-toolbar #ss_version_show{white-space:nowrap;}"
            if text.count(style_anchor) != 1:
                raise SystemExit("ERROR: toolbar CSS anchor not found or duplicated")
            text = text.replace(style_anchor, style_anchor + "\n" + toolbar_css, 1)
        toolbar_start = text.find('<div class="ss-switch-toolbar">')
        toolbar_end = text.find("</td>", toolbar_start)
        if toolbar_end < 0:
            raise SystemExit("ERROR: home toolbar boundary not found")
        for label in ("更新日志", "插件帮助"):
            pos = text.find(label, toolbar_start, toolbar_end)
            if pos < 0:
                print("    legacy home toolbar: already absent " + label)
                continue
            start = text.rfind("<div", toolbar_start, pos)
            end = text.find("</div>", pos, toolbar_end)
            if start < 0 or end < 0:
                raise SystemExit("ERROR: cannot locate toolbar wrapper for " + label)
            text = text[:start] + text[end + len("</div>"):]
            toolbar_end -= end + len("</div>") - start
            print("    legacy home toolbar: removed " + label)
        asp.write_text(text, encoding="utf-8", errors="surrogateescape")
        print("    legacy home toolbar: update button sizing injected")

# Vue 3 home header: keep the version pill (which still opens changelog/update),
# remove the duplicate standalone changelog and help buttons.
app = ROOT / "webs/src/components/AppShell.vue"
if app.exists():
    text = app.read_text(encoding="utf-8", errors="surrogateescape")
    blocks = [
        """        <button type="button" class="fss-btn fss-btn--xs fss-btn--ghost" @click="openChangelog">
          更新日志
        </button>
""",
        """        <button type="button" class="fss-btn fss-btn--xs fss-btn--ghost" @click="fssUi.openHelp()">
          <FssIcon name="info" :size="13" />
          帮助
        </button>
""",
    ]
    for block, label in zip(blocks, ("changelog", "help")):
        if block in text:
            text = text.replace(block, "", 1)
            print("    Vue home toolbar: removed " + label + " button")
        else:
            print("    Vue home toolbar: " + label + " button already absent")
    app.write_text(text, encoding="utf-8", errors="surrogateescape")
else:
    print("    WARNING: AppShell.vue not found; Vue toolbar patch skipped")
