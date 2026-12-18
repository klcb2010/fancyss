#!/usr/bin/env python3
"""四段版本号（<上游版本>.<本地序号>）的前端兼容补丁。

页面判断「升级到 x.y.z.w」是否比当前版本新时用的是外部脚本里的
versionCompare，长度不定的四段比较不可靠，这里在页面内定义一个
自己的比较函数并替换调用点（幂等）。
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
asp = ROOT / "fancyss/webs/Module_shadowsocks.asp"

FN = """function fss_version_gt(a, b) {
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

def read(p):
    return p.read_text(encoding="utf-8", errors="surrogateescape")

def write(p, s):
    p.write_text(s, encoding="utf-8", errors="surrogateescape")

if not asp.exists():
    print("    WARNING: fancyss/webs/Module_shadowsocks.asp not found")
    sys.exit(0)

s = read(asp)
if "fss_version_gt" in s:
    print("    version compare: already patched")
    sys.exit(0)

changed = 0

anchor = "function version_show() {"
if s.count(anchor) == 1:
    s = s.replace(anchor, FN + anchor)
    changed += 1
else:
    print("    WARNING: version_show anchor not found")

call = 'versionCompare(res["version"], db_ss["ss_basic_version_local"])'
if s.count(call) >= 1:
    n = s.count(call)
    s = s.replace(call, 'fss_version_gt(res["version"], db_ss["ss_basic_version_local"])')
    changed += 1
    print("    version compare call sites replaced: %d" % n)
else:
    print("    WARNING: versionCompare call not found")

old_response = """\t\t\tif (typeof(res["version"]) != "undefined" && res["version"].length > 0) {
\t\t\t\tif (fss_version_gt(res["version"], db_ss["ss_basic_version_local"])) {
\t\t\t\t\t$("#updateBtn").html("<i>升级到：" + res.version + "</i>");
\t\t\t\t}
\t\t\t}"""
new_response = """\t\t\tvar releaseVersion = String(res["tag_name"] || "").replace(/^v/, "");
\t\t\tif (releaseVersion.length > 0 && fss_version_gt(releaseVersion, db_ss["ss_basic_version_local"])) {
\t\t\t\t$("#updateBtn").html("<i>升级到：" + releaseVersion + "</i>");
\t\t\t}"""
if old_response in s:
    s = s.replace(old_response, new_response, 1)
    changed += 1
elif new_response in s:
    print("    release version response: already patched")
else:
    raise SystemExit("ERROR: version_show response anchor changed; refusing unsafe patch")

write(asp, s)
print("    version compare: patched" if changed >= 2 else "    version compare: partially patched")
