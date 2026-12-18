#!/usr/bin/env python3
"""Fix detect_running_status argument handling before mod injection."""

import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
path = root / "fancyss/scripts/ss_base.sh"
if not path.is_file():
    raise SystemExit("ERROR: ss_base.sh not found")

text = path.read_text(encoding="utf-8", errors="surrogateescape")

# Match the whole wrapper rather than depending on whitespace or local declaration layout.
pattern = re.compile(
    r"(?m)^detect_running_status\(\)\s*\{\n.*?^\}",
    re.DOTALL,
)
matches = list(pattern.finditer(text))
if len(matches) != 1:
    raise SystemExit(
        f"ERROR: expected one detect_running_status wrapper, found {len(matches)}"
    )

current = matches[0].group(0)
# Newer upstream already preserves both positional arguments before rebuilding "$@".
# Accept that implementation as fixed instead of failing on an obsolete exact anchor.
already_fixed = (
    re.search(r'local\s+[^\n]*\bbin\s*=\s*["\']?\$1', current) is not None
    and re.search(r'local\s+[^\n]*\bpidfile\s*=\s*["\']?\$\{?2', current) is not None
    and 'set -- --bin "${bin}" --verbose' in current
    and 'fss_wait_service "$@"' in current
)
if already_fixed:
    print("    detect_running_status: upstream implementation already preserves arguments")
    raise SystemExit(0)

legacy = (
    'set -- --bin "$1" --verbose' in current
    and '[ -n "${2:-}" ] && set -- "$@" --pidfile "$2"' in current
)
if not legacy:
    raise SystemExit(
        "ERROR: detect_running_status wrapper changed and is not a recognized safe implementation"
    )

replacement = """detect_running_status() {
\tlocal bin="$1"
\tlocal pidfile="${2:-}"
\tset -- --bin "${bin}" --verbose
\t[ -n "${pidfile}" ] && set -- "$@" --pidfile "${pidfile}"
\tfss_wait_service "$@"
}"""

text = text[:matches[0].start()] + replacement + text[matches[0].end():]
path.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    detect_running_status: fixed argument preservation")
