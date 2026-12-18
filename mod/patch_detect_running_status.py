#!/usr/bin/env python3
"""Fix detect_running_status argument handling before mod injection."""

import pathlib
import sys

root = pathlib.Path(sys.argv[1])
path = root / "fancyss/scripts/ss_base.sh"
if not path.is_file():
    raise SystemExit("ERROR: ss_base.sh not found")

text = path.read_text(encoding="utf-8", errors="surrogateescape")

old = """detect_running_status() {
\tset -- --bin "$1" --verbose
\t[ -n "${2:-}" ] && set -- "$@" --pidfile "$2"
\tfss_wait_service "$@"
}"""

new = """detect_running_status() {
\tlocal bin="$1"
\tlocal pidfile="${2:-}"
\tset -- --bin "${bin}" --verbose
\t[ -n "${pidfile}" ] && set -- "$@" --pidfile "${pidfile}"
\tfss_wait_service "$@"
}"""

if old in text:
    if text.count(old) != 1:
        raise SystemExit("ERROR: detect_running_status wrapper is duplicated")
    text = text.replace(old, new, 1)
elif text.count(new) == 1:
    print("    detect_running_status: already fixed")
    raise SystemExit(0)
else:
    raise SystemExit("ERROR: detect_running_status wrapper anchor changed; refusing unsafe patch")

path.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    detect_running_status: fixed argument preservation")
