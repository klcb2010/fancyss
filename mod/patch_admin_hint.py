#!/usr/bin/env python3
"""Throttle transient unauthorised-session hints during plugin restarts."""
import pathlib
import re
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = ROOT / "fancyss/res/ss-admin.js"
MARK = "fss_hint_throttle"

if not target.exists():
    raise SystemExit("ERROR: fancyss/res/ss-admin.js not found")

text = target.read_text(encoding="utf-8", errors="surrogateescape")
if MARK not in text:
    pattern = re.compile(
        r"(function\\s+fssAdminSessionHint\\s*\\(\\s*\\)\\s*\\{\\s*)"
        r"if\\s*\\(\\s*Date\\.now\\(\\)\\s*-\\s*fssAdminLastHint\\s*<\\s*10000\\s*\\)\\s*return\\s*;",
        re.M,
    )
    replacement = (
        r"\\1// fss_hint_throttle: websocketd restarts can briefly invalidate the page session.\n"
        r"\\tif (Date.now() - fssAdminLastHint < 120000) return;"
    )
    text, count = pattern.subn(replacement, text, count=1)
    if count != 1:
        if re.search(r"function\\s+fssAdminSessionHint\\s*\\(\\s*\\)\\s*\\{[\\s\\S]{0,240}Date\\.now\\(\\)\\s*-\\s*fssAdminLastHint\\s*<\\s*120000", text):
            print("    ss-admin.js: 120-second hint throttle already present")
        else:
            raise SystemExit("ERROR: fssAdminSessionHint 10-second throttle anchor not found")
    else:
        target.write_text(text, encoding="utf-8", errors="surrogateescape")
        print("    ss-admin.js: session hint throttle changed to 120 seconds")
else:
    print("    ss-admin.js: already patched")

# Bust the browser cache whenever this patch is present.
asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"
if asp.exists():
    page = asp.read_text(encoding="utf-8", errors="surrogateescape")
    pattern = re.compile(r'(<script[^>]+src="/res/ss-admin\\.js\\?v=)([^"]+)("></script>)')
    match = pattern.search(page)
    if not match:
        raise SystemExit("ERROR: ss-admin.js script reference not found; refusing stale cache")
    current = match.group(2)
    if not current.endswith("-modhint"):
        page = page[:match.start(2)] + current + "-modhint" + page[match.end(2):]
        asp.write_text(page, encoding="utf-8", errors="surrogateescape")
        print("    ss-admin.js cache version: bumped for mod hint")
    else:
        print("    ss-admin.js cache version: already bumped")
