#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

UPX5="${UPX5:-upx-5.0.2}"
UPX4="${UPX4:-upx-4.2.4}"

require_cmd() {
	if ! command -v "$1" >/dev/null 2>&1; then
		echo "error: missing command: $1" >&2
		exit 127
	fi
}

require_cmd curl
require_cmd md5sum
require_cmd awk
require_cmd sed

# UPX 在部分构建环境可能不可用：缺失或压缩失败时保留未压缩二进制，
# 避免整条发布流水线因为压缩工具缺失而中断。
have_cmd() { command -v "$1" >/dev/null 2>&1; }

compress_binary() {
	local upx_bin="$1"
	local target="$2"
	local backup="${target}.uncompressed"

	if ! have_cmd "${upx_bin}"; then
		echo "WARNING: ${upx_bin} unavailable; keeping uncompressed ${target}"
		return 0
	fi

	cp -f "${target}" "${backup}"
	if "${upx_bin}" --lzma --ultra-brute "${target}"; then
		rm -f "${backup}"
	else
		echo "WARNING: ${upx_bin} failed for ${target}; restoring the original binary."
		mv -f "${backup}" "${target}"
	fi
}

API_URL="${API_URL:-https://api.github.com/repos/pymumu/smartdns/releases/latest}"

TMP_DIR="$(mktemp -d)"
cleanup() { rm -rf "${TMP_DIR}"; }
trap cleanup EXIT
JSON_FILE="${TMP_DIR}/release.json"

# 共享 runner 的出口 IP 很容易触发 GitHub API 未认证限流（HTTP 403）。
# 优先使用 GITHUB_TOKEN 认证，未提供时退回匿名请求。
api_curl() {
	if [ -n "${GITHUB_TOKEN:-}" ]; then
		curl -fsSL --retry 4 --retry-delay 2 -H "Authorization: Bearer ${GITHUB_TOKEN}" "$@"
	else
		curl -fsSL --retry 4 --retry-delay 2 "$@"
	fi
}

echo "fetching latest smartdns release info ..."
if ! api_curl "${API_URL}" -o "${JSON_FILE}"; then
	# API 不可用时保留仓库中已有的快照，避免整条发布流水线中断。
	echo "WARNING: failed to query smartdns release API; keeping existing snapshot." >&2
	EXISTING="$(tr -d '\r\n' < latest.txt 2>/dev/null || true)"
	if [ -z "${EXISTING}" ]; then
		EXISTING="$(ls -d v* 2>/dev/null | sort -V | tail -n 1 || true)"
	fi
	if [ -n "${EXISTING}" ] && [ -s "${EXISTING}/md5sum.txt" ]; then
		printf '%s' "${EXISTING}" > latest.txt
		echo "using existing snapshot: ${EXISTING}" >&2
		exit 0
	fi
	echo "error: no existing smartdns snapshot available" >&2
	exit 1
fi

# 直接读文件解析，避免大 JSON 通过管道喂给 head 时触发 SIGPIPE（pipefail 会让整步失败）。
TAG="$(sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "${JSON_FILE}" | sed -n '1p')"
if [ -z "${TAG}" ]; then
	echo "error: failed to parse tag_name from GitHub API response" >&2
	exit 1
fi

VER="${TAG}"
VER="${VER#Release}"
VER="${VER#v}"
if [ -z "${VER}" ]; then
	VER="${TAG}"
fi

OUT_DIR="v${VER}"
if [ -d "${OUT_DIR}" ]; then
	echo "already exists: ${SCRIPT_DIR}/${OUT_DIR}"
	printf '%s' "${OUT_DIR}" > latest.txt
	exit 0
fi

get_asset_url() {
	local asset_name="$1"
	awk -v name="${asset_name}" '
		$0 ~ ("\"name\":[[:space:]]*\"" name "\"") { found=1; next }
		found && /"browser_download_url":/ {
			sub(/.*"browser_download_url":[[:space:]]*"/, "");
			sub(/".*/, "");
			print;
			exit
		}
	' "${JSON_FILE}"
}

URL_AARCH64="$(get_asset_url "smartdns-aarch64")"
URL_ARM="$(get_asset_url "smartdns-arm")"

if [ -z "${URL_AARCH64}" ] || [ -z "${URL_ARM}" ]; then
	echo "error: failed to locate asset download urls (smartdns-aarch64 / smartdns-arm)" >&2
	exit 1
fi

echo "downloading smartdns-aarch64 ..."
curl -fL --retry 3 --retry-delay 1 --progress-bar -o "${TMP_DIR}/smartdns-aarch64" "${URL_AARCH64}"
echo "downloading smartdns-arm ..."
curl -fL --retry 3 --retry-delay 1 --progress-bar -o "${TMP_DIR}/smartdns-arm" "${URL_ARM}"

mkdir -p "${OUT_DIR}"
cp -f "${TMP_DIR}/smartdns-aarch64" "${OUT_DIR}/smartdns_arm64"
cp -f "${TMP_DIR}/smartdns-aarch64" "${OUT_DIR}/smartdns_armv7"
cp -f "${TMP_DIR}/smartdns-arm" "${OUT_DIR}/smartdns_armv5"

chmod +x "${OUT_DIR}/smartdns_arm64" "${OUT_DIR}/smartdns_armv7" "${OUT_DIR}/smartdns_armv5"

compress_binary "${UPX5}" "${OUT_DIR}/smartdns_arm64"
compress_binary "${UPX5}" "${OUT_DIR}/smartdns_armv7"
compress_binary "${UPX4}" "${OUT_DIR}/smartdns_armv5"

(cd "${OUT_DIR}" && md5sum smartdns_arm64 smartdns_armv7 smartdns_armv5 > md5sum.txt)

printf '%s' "${OUT_DIR}" > latest.txt

echo "done: ${SCRIPT_DIR}/${OUT_DIR}"
