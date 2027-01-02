#!/usr/bin/env python3
"""Prevent build-custom.sh from overwriting the mod-patched upstream updater."""
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = ROOT / "build-custom.sh"
if not target.exists():
    raise SystemExit("ERROR: build-custom.sh not found")

s = target.read_text(encoding="utf-8", errors="surrogateescape")
old = '    cp -f "${CURR_PATH}/ss_update.sh" "${CURR_PATH}/fancyss/scripts/ss_update.sh" || exit 1\n'
new = """    # fss_keep_upstream_update: mod now patches fancyss/scripts/ss_update.sh directly.
    # Keep the legacy root override optional so it cannot replace the Vue RPC backend.
    if [ -f "${CURR_PATH}/ss_update.sh" ]; then
        cp -f "${CURR_PATH}/ss_update.sh" "${CURR_PATH}/fancyss/scripts/ss_update.sh" || exit 1
    else
        echo ">>> keep mod-patched upstream ss_update.sh"
    fi
"""
if "fss_keep_upstream_update" not in s:
    if s.count(old) != 1:
        raise SystemExit("ERROR: build-custom.sh updater copy anchor not found")
    s = s.replace(old, new, 1)
else:
    print("    build-custom.sh: updater preservation already patched")
old_node = """\tlocal NODETOOL_VER="v0.1.1"
\tcp -rf ${CURR_PATH}/binaries/node-tool/node-tool-${NODETOOL_VER}-linux-aarch64 ${CURR_PATH}/fancyss/bin-mtk/node-tool
\tcp -rf ${CURR_PATH}/binaries/node-tool/node-tool-${NODETOOL_VER}-linux-aarch64 ${CURR_PATH}/fancyss/bin-hnd_v8/node-tool
\tcp -rf ${CURR_PATH}/binaries/node-tool/node-tool-${NODETOOL_VER}-linux-aarch64 ${CURR_PATH}/fancyss/bin-ipq64/node-tool
\tcp -rf ${CURR_PATH}/binaries/node-tool/node-tool-${NODETOOL_VER}-linux-armv7a ${CURR_PATH}/fancyss/bin-ipq32/node-tool
\tcp -rf ${CURR_PATH}/binaries/node-tool/node-tool-${NODETOOL_VER}-linux-armv7hf ${CURR_PATH}/fancyss/bin-hnd/node-tool
\tcp -rf ${CURR_PATH}/binaries/node-tool/node-tool-${NODETOOL_VER}-linux-armv7a ${CURR_PATH}/fancyss/bin-qca/node-tool
\tcp -rf ${CURR_PATH}/binaries/node-tool/node-tool-${NODETOOL_VER}-linux-armv5te ${CURR_PATH}/fancyss/bin-arm/node-tool
"""
new_node = """\t# Always package the newest pinned node-tool release, never the legacy v0.1.1.
\tlocal NODETOOL_DIR="${CURR_PATH}/binaries/node-tool"
\tlocal NODETOOL_FILE NODETOOL_VER NODETOOL_HOST NODETOOL_HELP
\tNODETOOL_FILE=$(find "$NODETOOL_DIR" -maxdepth 1 -type f -name "node-tool-v*-linux-aarch64" -printf "%f\\n" | sort -V | tail -n 1)
\t[ -n "$NODETOOL_FILE" ] || { echo "ERROR: no node-tool aarch64 release found"; return 1; }
\tNODETOOL_VER="${NODETOOL_FILE#node-tool-v}"
\tNODETOOL_VER="${NODETOOL_VER%-linux-aarch64}"
\t[ -s "$NODETOOL_DIR/SHA256SUMS-v$NODETOOL_VER" ] || { echo "ERROR: node-tool checksum manifest missing for $NODETOOL_VER"; return 1; }
\t(cd "$NODETOOL_DIR" && sha256sum -c "SHA256SUMS-v$NODETOOL_VER") || { echo "ERROR: node-tool checksum verification failed"; return 1; }
\tNODETOOL_HOST="$NODETOOL_DIR/node-tool-v$NODETOOL_VER-linux-x86_64"
\t[ -x "$NODETOOL_HOST" ] || { echo "ERROR: node-tool host verifier missing"; return 1; }
\t"$NODETOOL_HOST" version | grep -F "$NODETOOL_VER" >/dev/null || { echo "ERROR: node-tool version mismatch"; return 1; }
\tNODETOOL_HELP=$("$NODETOOL_HOST" 2>&1 || true)
\tprintf "%s\\n" "$NODETOOL_HELP" | grep -q "shunt-journal" || { echo "ERROR: node-tool $NODETOOL_VER lacks shunt-journal; refusing to package"; return 1; }
\techo ">>> verified node-tool $NODETOOL_VER with shunt-journal"
\tcp -f "$NODETOOL_DIR/node-tool-v$NODETOOL_VER-linux-aarch64" "${CURR_PATH}/fancyss/bin-mtk/node-tool"
\tcp -f "$NODETOOL_DIR/node-tool-v$NODETOOL_VER-linux-aarch64" "${CURR_PATH}/fancyss/bin-hnd_v8/node-tool"
\tcp -f "$NODETOOL_DIR/node-tool-v$NODETOOL_VER-linux-aarch64" "${CURR_PATH}/fancyss/bin-ipq64/node-tool"
\tcp -f "$NODETOOL_DIR/node-tool-v$NODETOOL_VER-linux-armv7a" "${CURR_PATH}/fancyss/bin-ipq32/node-tool"
\tcp -f "$NODETOOL_DIR/node-tool-v$NODETOOL_VER-linux-armv7hf" "${CURR_PATH}/fancyss/bin-hnd/node-tool"
\tcp -f "$NODETOOL_DIR/node-tool-v$NODETOOL_VER-linux-armv7a" "${CURR_PATH}/fancyss/bin-qca/node-tool"
\tcp -f "$NODETOOL_DIR/node-tool-v$NODETOOL_VER-linux-armv5te" "${CURR_PATH}/fancyss/bin-arm/node-tool"
\tfor pair in "aarch64:bin-mtk" "aarch64:bin-hnd_v8" "aarch64:bin-ipq64" "armv7a:bin-ipq32" "armv7hf:bin-hnd" "armv7a:bin-qca" "armv5te:bin-arm"; do
\t\tIFS=: read -r abi dir <<< "$pair"
\t\tcmp -s "$NODETOOL_DIR/node-tool-v$NODETOOL_VER-linux-$abi" "${CURR_PATH}/fancyss/$dir/node-tool" || { echo "ERROR: packaged node-tool mismatch: $dir"; return 1; }
\tdone
"""
if old_node not in s:
    if "verified node-tool" not in s:
        raise SystemExit("ERROR: build-custom.sh node-tool block anchor not found")
else:
    s = s.replace(old_node, new_node, 1)
    print("    build-custom.sh: node-tool now uses verified latest release")

# Keep the patched SmartDNS build out of the upstream release refresh path.
# The custom binary carries the joint-cache and on-demand ipset extensions.
smartdns_start = "# Refresh SmartDNS from the official stable release before packaging."
smartdns_end = "\t# Confirm each packaged Xray copy matches its verified source binary."
start = s.find(smartdns_start)
end = s.find(smartdns_end, start)
if start < 0 or end < 0 or s.count(smartdns_start) != 1:
    raise SystemExit("ERROR: SmartDNS packaging block anchor not found or duplicated")
smartdns_block = """\\t# Rebuild SmartDNS from pinned source and patches for every release build.
\\t# Do not trust cached binaries: they may predate SMARTDNS_VER_STR.
\\tlocal ZIG_DIR="${HOME}/.local/zig/zig-x86_64-linux-0.15.2"
\\tlocal ZIG_BIN="${ZIG_DIR}/zig"
\\tlocal UPX5="${HOME}/.local/bin/upx-5.0.2"
\\tlocal UPX4="${HOME}/.local/bin/upx-4.2.4"
\\tif [ ! -x "${ZIG_BIN}" ]; then
\\t\\tlocal ZIG_TAR="/tmp/zig-x86_64-linux-0.15.2.tar.xz"
\\t\\tmkdir -p "${HOME}/.local/zig"
\\t\\tcurl -fL --retry 3 --retry-delay 2 "https://ziglang.org/download/0.15.2/zig-x86_64-linux-0.15.2.tar.xz" -o "${ZIG_TAR}" || return 1
\\t\\ttar -xJf "${ZIG_TAR}" -C "${HOME}/.local/zig" || return 1
\\tfi
\\t[ -x "${ZIG_BIN}" ] && [ -x "${UPX5}" ] && [ -x "${UPX4}" ] || { echo "ERROR: SmartDNS build toolchain is incomplete"; return 1; }
\\t"${ZIG_BIN}" version | grep -Fx "0.15.2" >/dev/null || { echo "ERROR: unexpected Zig version"; return 1; }
\\tZIG_BIN="${ZIG_BIN}" UPX5="${UPX5}" UPX4="${UPX4}" bash "${CURR_PATH}/binaries/smartdns/make_latest_minimal.sh" || return 1
\\t# Package the freshly rebuilt fork SmartDNS; do not run the upstream downloader.
\tlocal SMARTDNS_DIR="${CURR_PATH}/binaries/smartdns"
\tlocal SMARTDNS_VERSION="v48.5-minimal"
\tlocal SMARTDNS_RELEASE_DIR="${SMARTDNS_DIR}/${SMARTDNS_VERSION}"
\t# Pin the custom release marker after any upstream refresh attempt.
\tprintf '%s\n' "${SMARTDNS_VERSION}" > "${SMARTDNS_DIR}/latest.txt"
\t[ "$(tr -d '\r\n' < "${SMARTDNS_DIR}/latest.txt")" = "${SMARTDNS_VERSION}" ] || {
\t\techo "ERROR: failed to pin SmartDNS latest.txt to ${SMARTDNS_VERSION}"
\t\treturn 1
\t}
\tfor file in smartdns_arm64 smartdns_armv5te smartdns_armv7a smartdns_armv7hf; do
\t\t[ -s "${SMARTDNS_RELEASE_DIR}/${file}" ] || { echo "ERROR: custom SmartDNS binary missing: ${file}"; return 1; }
\tdone
\t(cd "${SMARTDNS_RELEASE_DIR}" && md5sum -c md5sum.txt) || {
\t\techo "ERROR: custom SmartDNS checksum verification failed"
\t\treturn 1
\t}
\t# md5sum.txt is generated alongside the pinned binaries and is the single
	# checksum source of truth. Avoid a second hard-coded hash table drifting
	# away from that manifest.
\tcp -f "${SMARTDNS_RELEASE_DIR}/smartdns_arm64" "${CURR_PATH}/fancyss/bin-mtk/smartdns"
\tcp -f "${SMARTDNS_RELEASE_DIR}/smartdns_arm64" "${CURR_PATH}/fancyss/bin-hnd_v8/smartdns"
\tcp -f "${SMARTDNS_RELEASE_DIR}/smartdns_arm64" "${CURR_PATH}/fancyss/bin-ipq64/smartdns"
\tcp -f "${SMARTDNS_RELEASE_DIR}/smartdns_armv7a" "${CURR_PATH}/fancyss/bin-ipq32/smartdns"
\tcp -f "${SMARTDNS_RELEASE_DIR}/smartdns_armv7hf" "${CURR_PATH}/fancyss/bin-hnd/smartdns"
\tcp -f "${SMARTDNS_RELEASE_DIR}/smartdns_armv7a" "${CURR_PATH}/fancyss/bin-qca/smartdns"
\tcp -f "${SMARTDNS_RELEASE_DIR}/smartdns_armv5te" "${CURR_PATH}/fancyss/bin-arm/smartdns"
\tfor pair in "arm64:bin-mtk" "arm64:bin-hnd_v8" "arm64:bin-ipq64" "armv7a:bin-ipq32" "armv7hf:bin-hnd" "armv7a:bin-qca" "armv5te:bin-arm"; do
\t\tIFS=: read -r abi dir <<< "$pair"
\t\tcmp -s "${SMARTDNS_RELEASE_DIR}/smartdns_${abi}" "${CURR_PATH}/fancyss/${dir}/smartdns" || {
\t\t\techo "ERROR: packaged SmartDNS mismatch: ${dir}/smartdns"
\t\t\treturn 1
\t\t}
\tdone
\techo ">>> verified patched SmartDNS ${SMARTDNS_VERSION} for all package architectures"
"""

s = s[:start] + smartdns_block + s[end:]

target.write_text(s, encoding="utf-8", errors="surrogateescape")
print("    build-custom.sh: no longer overwrites the Vue update RPC backend")
