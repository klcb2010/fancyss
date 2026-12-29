#!/usr/bin/env python3
"""Point shunt-v2 update checks/downloads at this fork and support four-part versions."""
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")

def read(path):
    return path.read_text(encoding="utf-8", errors="surrogateescape")

def write(path, value):
    path.write_text(value, encoding="utf-8", errors="surrogateescape")

# ss_update.sh owns the new Vue update-check and download pipeline.
update = ROOT / "fancyss/scripts/ss_update.sh"
if not update.exists():
    raise SystemExit("ERROR: ss_update.sh not found")
s = read(update)
if "fss_fork_update_repo" not in s:
    s = s.replace(
        'INDEX_RAW_URL="https://raw.githubusercontent.com/hq450/fancyss/3.0/packages/release-index.json"',
        '# [fss_fork_update_repo] use the latest formal Release asset from this fork.\nINDEX_RAW_URL="https://github.com/klcb2010/fancyss/releases/latest/download/release-index.json"',
        1,
    )
    s = s.replace(
        'LEGACY_VERSION_RAW_URL="https://raw.githubusercontent.com/hq450/fancyss/3.0/packages/version.json.js"',
        'LEGACY_VERSION_RAW_URL="https://github.com/klcb2010/fancyss/releases/latest/download/version.json.js"',
        1,
    )
    s = s.replace(
        'RELEASE_BASE_URL="https://github.com/hq450/fancyss/releases/download"',
        'RELEASE_BASE_URL="https://github.com/klcb2010/fancyss/releases/download"',
        1,
    )
    old_ver = r"^[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$"
    new_ver = r"^[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}(\.[0-9]{1,9})?(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$"
    if old_ver not in s:
        raise SystemExit("ERROR: ss_update.sh version validation anchor not found")
    s = s.replace(old_ver, new_ver, 1)
    if 'repo: "hq450/fancyss",' in s:
        s = s.replace('repo: "hq450/fancyss",', 'repo: "klcb2010/fancyss",', 1)
    elif 'repo: "klcb2010/fancyss",' not in s:
        raise SystemExit("ERROR: ss_update.sh fallback repository anchor not found")
    s = s.replace("tag: $root.version,", 'tag: ("v" + $root.version),', 1)
    # Preserve the previous mod behavior: run one delayed batch latency test
    # after a successful package install so the node list is populated immediately.
    if "fss_post_update_webtest" not in s:
        install_anchor = 'install_verified_package "$work/package.tar.gz" "$online" "$arch" "$edition" || return 1\n'
        webtest = install_anchor + """\t# fss_post_update_webtest: repopulate latency values after package installation.
\tif [ -x /koolshare/scripts/ss_webtest.sh ]; then
\t\t( sleep 20; /bin/sh /koolshare/scripts/ss_webtest.sh 2 >/dev/null 2>&1 ) >/dev/null 2>&1 &
\t\tupdate_log "升级后已排队一次延迟测速。"
\tfi
"""
        if install_anchor not in s:
            raise SystemExit("ERROR: ss_update.sh post-install webtest anchor not found")
        s = s.replace(install_anchor, webtest, 1)
    write(update, s)
    print("    ss_update.sh: fork release URLs, four-part versions and post-update test patched")
else:
    print("    ss_update.sh: fork update source already patched")

# The comparator is shared by the update API and scheduled update worker.
common = ROOT / "fancyss/scripts/ss_update_common.sh"
if not common.exists():
    raise SystemExit("ERROR: ss_update_common.sh not found")
c = read(common)
if "fss_four_part_update_compare" not in c:
    old_re = r"[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?"
    new_re = r"[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}(\.[0-9]{1,9})?(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?"
    if c.count(old_re) != 2:
        raise SystemExit("ERROR: ss_update_common.sh version regex anchors expected twice, found %d" % c.count(old_re))
    c = c.replace(old_re, new_re)
    loop = "for (k = 1; k <= 3; k++) {"
    if c.count(loop) != 1:
        raise SystemExit("ERROR: ss_update_common.sh version comparison loop anchor not found")
    c = c.replace(loop, "# fss_four_part_update_compare: compare upstream version plus fork build sequence.\n\t\tfor (k = 1; k <= 4; k++) {", 1)
    write(common, c)
    print("    ss_update_common.sh: four-part backend version comparison patched")
else:
    print("    ss_update_common.sh: four-part backend version comparison already patched")
