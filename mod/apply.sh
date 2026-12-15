#!/usr/bin/env bash
# fancyss 构建前的本地覆盖层。
#
# 用法：bash mod/apply.sh
# 作用：由 CI 在打包之前执行，把 mod/ 下的定制内容注入仓库工作区。
#       所有本地改动都应该写在这里，而不是直接改仓库原文件，
#       这样上游同步（git merge upstream/3.0 -X theirs）不会把改动覆盖掉。
#
# 1) mod/files/<仓库相对路径>：整文件覆盖到同路径
# 2) Module_shadowsocks.asp：把 Web UI「检查并更新」的版本地址指向本仓库

set -euo pipefail

MOD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${MOD_DIR}/.." && pwd)"

echo ">>> mod/apply.sh: ${REPO_ROOT}"

# ---------------------------------------------------------------
# 1) 整文件覆盖
# ---------------------------------------------------------------
if [ -d "${MOD_DIR}/files" ]; then
  while IFS= read -r -d '' src; do
    rel="${src#"${MOD_DIR}/files/"}"
    dst="${REPO_ROOT}/${rel}"
    mkdir -p "$(dirname "${dst}")"
    cp -f "${src}" "${dst}"
    case "${rel}" in
      *.sh|*/websocket) chmod 755 "${dst}" ;;
      *) chmod 644 "${dst}" ;;
    esac
    echo "    inject ${rel}"
  done < <(find "${MOD_DIR}/files" -type f -print0 | sort -z)
fi

# ---------------------------------------------------------------
# 2) Web UI 升级地址 -> 本仓库
# ---------------------------------------------------------------
WEB_ASP="fancyss/webs/Module_shadowsocks.asp"
if [ -f "${REPO_ROOT}/${WEB_ASP}" ]; then
  python3 - "${REPO_ROOT}/${WEB_ASP}" <<'PY'
import pathlib
import sys

FORK_URL = "https://raw.githubusercontent.com/klcb2010/fancyss/security/xray-mptcp-2026/packages/version.json.js"
UPSTREAM_MARKERS = (
    "https://raw.githubusercontent.com/hq450/fancyss/3.0/packages/version.json.js",
    "https://raw.githubusercontent.com/hq450/fancyss/master/packages/version.json.js",
    "https://raw.githubusercontent.com/hq450/fancyss/main/packages/version.json.js",
)

path = pathlib.Path(sys.argv[1])
# 保持字节级原样：ASP 里可能混有非 UTF-8 内容
text = path.read_text(encoding="utf-8", errors="surrogateescape")

patched = text
for marker in UPSTREAM_MARKERS:
    patched = patched.replace(marker, FORK_URL)

if patched == text:
    if FORK_URL in text:
        print("    upgrade url already points to fork")
    else:
        print("    WARNING: version.json.js url not found, skipped")
    sys.exit(0)

path.write_text(patched, encoding="utf-8", errors="surrogateescape")
print("    upgrade url -> klcb2010/fancyss")
PY
fi

# ---------------------------------------------------------------
# 3) 更新管理页：插件自动更新开关（默认开启）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_auto_update.py" "${REPO_ROOT}"


# ---------------------------------------------------------------
# 3a) 规则定时更新：移除冗余的 cron 计划预览行
# ---------------------------------------------------------------
python3 - "${REPO_ROOT}/${WEB_ASP}" <<'PY'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
s = path.read_text(encoding="utf-8", errors="surrogateescape")

# 删除规则定时更新行下方的「计划：...（cron: ...）」展示容器。
lines = s.splitlines(keepends=True)
preview_rows = [line for line in lines if 'id="rule_schedule_preview"' in line]
if len(preview_rows) == 1:
    s = s.replace(preview_rows[0], "", 1)
elif len(preview_rows) > 1:
    raise SystemExit("ERROR: duplicate rule schedule preview rows")
elif 'id="rule_schedule_preview"' not in s:
    print("    rule schedule preview row already absent")

# 同时移除仅用于生成该预览文字的 JS，保留前面的控件显隐逻辑。
start_token = 'var previewEl = E("rule_schedule_preview");'
if start_token in s:
    start = s.index(start_token)
    end_token = "\\n}\\nfunction update_visibility()"
    end = s.find(end_token, start)
    if end < 0:
        raise SystemExit("ERROR: cannot locate end of rule schedule preview block")
    s = s[:start] + s[end:]
elif "rule_schedule_preview" in s:
    raise SystemExit("ERROR: preview element reference remains without expected block")

path.write_text(s, encoding="utf-8", errors="surrogateescape")
print("    rule schedule preview: removed")
PY

# ---------------------------------------------------------------
# 4) 「检查并更新」按钮改走 ss_admin.sh 的 update-plugin 动作
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_upgrade_channel.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 5) 四段版本号（上游版本 + 本地序号）的前端比较
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_version_scheme.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 6) 测速残留锁自愈（/tmp/webtest.lock 卡住会让定时测速永久跳过）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_webtest.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 7) ss_config.sh：未定义的 SCHEMA2_POSTSAVE_IDS_KEY 导致 dbus 打印用法
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_config_fix.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 8) 管理会话失效提示节流（升级重启 websocketd 时会反复弹）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_admin_hint.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 9) build-custom.sh：不要再把旧 anytls-go 单节点客户端覆盖成 anytls-zig
#    （3.6.2 起测速改用 anytls-zig -c 批量模式，覆盖后全部节点 failed）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_anytls_bin.py" "${REPO_ROOT}"

# ---------------------------------------------------------------
# 10) ssconfig.sh：AnyTLS 主代理以 anytls-zig 原名启动
#     （用 .bak 启动会让 /proc/<pid>/comm = anytls-zig.bak，
#       fss_socks_listener 按 comm 名匹配不到，页面状态卡在「等待」）
# ---------------------------------------------------------------
python3 "${MOD_DIR}/patch_anytls_runtime.py" "${REPO_ROOT}"

echo ">>> mod/apply.sh: done"
