#!/usr/bin/env python3
"""Prevent build-custom.sh from overwriting the mod-patched upstream updater."""
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = ROOT / "build-custom.sh"
if not target.exists():
    raise SystemExit("ERROR: build-custom.sh not found")

s = target.read_text(encoding="utf-8", errors="surrogateescape")
if "fss_keep_upstream_update" in s:
    print("    build-custom.sh: upstream update backend preservation already patched")
    sys.exit(0)

old = '    cp -f "${CURR_PATH}/ss_update.sh" "${CURR_PATH}/fancyss/scripts/ss_update.sh" || exit 1\n'
new = """    # fss_keep_upstream_update: mod now patches fancyss/scripts/ss_update.sh directly.
    # Keep the legacy root override optional so it cannot replace the Vue RPC backend.
    if [ -f "${CURR_PATH}/ss_update.sh" ]; then
        cp -f "${CURR_PATH}/ss_update.sh" "${CURR_PATH}/fancyss/scripts/ss_update.sh" || exit 1
    else
        echo ">>> keep mod-patched upstream ss_update.sh"
    fi
"""
if s.count(old) != 1:
    raise SystemExit("ERROR: build-custom.sh updater copy anchor not found")
s = s.replace(old, new, 1)
target.write_text(s, encoding="utf-8", errors="surrogateescape")
print("    build-custom.sh: no longer overwrites the Vue update RPC backend")
