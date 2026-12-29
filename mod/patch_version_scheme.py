#!/usr/bin/env python3
"""Compare upstream semantic versions plus the fork's optional fourth segment."""
import pathlib
import sys
ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
def read(path): return path.read_text(encoding="utf-8", errors="surrogateescape")
def write(path, value): path.write_text(value, encoding="utf-8", errors="surrogateescape")

asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"
if asp.exists():
    s = read(asp)
    if "fss_version_gt" not in s:
        fn = """function fss_version_gt(a, b) {
\tvar pa = String(a || '').split('.');
\tvar pb = String(b || '').split('.');
\tfor (var i = 0; i < Math.max(pa.length, pb.length); i++) {
\t\tvar x = parseInt(pa[i] || '0', 10) || 0;
\t\tvar y = parseInt(pb[i] || '0', 10) || 0;
\t\tif (x > y) return true;
\t\tif (x < y) return false;
\t}
\treturn false;
}
"""
        anchor = "function version_show() {"
        if s.count(anchor) == 1:
            s = s.replace(anchor, fn + anchor, 1)
            call = 'versionCompare(res["version"], db_ss["ss_basic_version_local"])'
            s = s.replace(call, 'fss_version_gt(res["version"], db_ss["ss_basic_version_local"])')
            write(asp, s); print("    legacy web UI: four-part version comparator injected")
        else: print("    legacy web UI: version_show anchor not found")
    else: print("    legacy web UI: version comparator already patched")

utils = ROOT / "webs/src/runtime/utils.js"
if utils.exists():
    s = read(utils)
    if "fss_four_part_version" in s: print("    Vue runtime: four-part comparator already patched")
    else:
        old_parse = """function parseSemverParts(v) {
  const s = String(v || '').trim().replace(/^v/i, '');
  const m = s.match(/^(\\d+)\\.(\\d+)\\.(\\d+)(?:-([0-9A-Za-z-]+(?:\\.[0-9A-Za-z-]+)*))?$/);
  if (!m) {
    const nums = s.split('.').map((x) => parseInt(x, 10) || 0);
    return { core: [nums[0] || 0, nums[1] || 0, nums[2] || 0], pre: [] };
  }
  return {
    core: [parseInt(m[1], 10) || 0, parseInt(m[2], 10) || 0, parseInt(m[3], 10) || 0],
    pre: m[4] ? m[4].split('.') : [],
  };
}"""
        new_parse = """// fss_four_part_version: upstream version plus the fork's local fourth segment.
function parseSemverParts(v) {
  const s = String(v || '').trim().replace(/^v/i, '');
  const m = s.match(/^(\\d+)\\.(\\d+)\\.(\\d+)(?:\\.(\\d+))?(?:-([0-9A-Za-z-]+(?:\\.[0-9A-Za-z-]+)*))?$/);
  if (!m) {
    const nums = s.split('.').map((x) => parseInt(x, 10) || 0);
    return { core: [nums[0] || 0, nums[1] || 0, nums[2] || 0, nums[3] || 0], pre: [] };
  }
  return {
    core: [parseInt(m[1], 10) || 0, parseInt(m[2], 10) || 0, parseInt(m[3], 10) || 0, parseInt(m[4] || '0', 10) || 0],
    pre: m[5] ? m[5].split('.') : [],
  };
}"""
        if s.count(old_parse) != 1: raise SystemExit("ERROR: Vue semver parser anchor changed; refusing unsafe patch")
        s = s.replace(old_parse, new_parse, 1)
        old_loop = "  for (let i = 0; i < 3; i++) {"
        if s.count(old_loop) != 1: raise SystemExit("ERROR: Vue semver comparison loop anchor changed")
        s = s.replace(old_loop, "  for (let i = 0; i < 4; i++) {", 1)
        write(utils, s); print("    Vue runtime: four-part version comparator injected")
else: print("    WARNING: Vue runtime utils.js not found")
