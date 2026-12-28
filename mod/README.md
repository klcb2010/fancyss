# mod —— fancyss 本地定制层

上游同步（`git merge upstream/3.0 -X theirs`）会覆盖同名文件。因此本仓库遵循一条规则：

> **仓库里的文件保持与上游一致，所有本地改动只写在 `mod/` 下，由 CI 在打包前注入。**

## 注入方式

`.github/workflows/build.yml` 的 `Build packages` 步骤第一行执行：

```bash
bash mod/apply.sh
```

`mod/apply.sh` 做两件事：

1. `mod/files/<仓库相对路径>` 整文件覆盖到仓库同路径（文件不存在则新建）；
2. 把 `fancyss/webs/Module_shadowsocks.asp` 里「检查并更新」使用的版本地址替换成
   `https://raw.githubusercontent.com/klcb2010/fancyss/security/xray-mptcp-2026/packages/version.json.js`。

## 注入清单

| mod/files 下路径 | 注入到 | 作用 |
| --- | --- | --- |
| `binaries/naive/get_latest.sh` | 同名路径 | NaiveProxy 刷新，自包含（不依赖 `binaries/scripts/update_include.sh`） |
| `binaries/smartdns/get_smartdns.sh` | 同名路径 | SmartDNS 刷新：upx 可选、API 失败回退现有快照、写 `latest.txt` |
| `binaries/smartdns/latest.txt` | 同名路径 | `build-custom.sh` 定位版本目录用的标记 |
| `ss_update.sh` | 根目录 `ss_update.sh` | 插件「检查并更新」的升级脚本，下载本仓库 release 包 |

外加 `mod/apply.sh` 对 `Module_shadowsocks.asp` 的单点文本替换（不改整文件，上游更新 UI 时自动跟随）。

## 插件自动更新（更新管理页）

`mod/patch_auto_update.py` 在构建前给四处打补丁（幂等，重复执行无副作用）：

| 文件 | 补丁内容 |
| --- | --- |
| `fancyss/webs/Module_shadowsocks.asp` | 更新管理页新增「插件自动更新」行：开关（开启/关闭，默认开启）+ 时间下拉（默认 04:00）+ 保存设置 |
| `fancyss/ss/ssconfig.sh` | `write_cron_job`/`kill_cron_job` 中注册或删除 `ssautoupdate` 任务 |
| `fancyss/scripts/ss_cron.sh` | 局部应用时同样处理，并把开关字段纳入 `read_cron_settings` |
| `fancyss/scripts/ss_partial_apply.sh` | 让开关字段参与 cron 变更判定 |

字段与行为：

- `ss_basic_auto_update`：`1` 开启、`0` 关闭，**未设置时按开启处理**（`${ss_basic_auto_update:-1}`）。
- `ss_basic_auto_update_time`：0-23，缺省 4，对应每天 `HH:30` 执行。
- cron 名 `ssautoupdate`，实际命令为 `/koolshare/scripts/ss_update.sh update`，日志写 `/tmp/upload/ss_auto_update.log`。
- `ss_update.sh` 增加 `cron` 子命令，供页面保存时立即生效（`sh ss_update.sh cron`）。

## 检查并更新（升级插件按钮）

`mod/patch_upgrade_channel.py` 让按钮走新版 RPC 通道（直调 `ss_update.sh` 在 12-08 重构后不再被受理）：

| 文件 | 补丁内容 |
| --- | --- |
| `fancyss/scripts/ss_admin_policy.sh` | `fss_admin_control_allowed` 放行 `update-plugin` |
| `fancyss/scripts/ss_admin.sh` | `run` 分支新增 `update-plugin`：清空并写入 `/tmp/upload/ss_log.txt`，执行 `ss_update.sh update`，末尾写 `XU6J03M6` 结束标记 |
| `fancyss/webs/Module_shadowsocks.asp` | `update_ss()` 改为 `push_data("ss_admin.sh", "run,update-plugin", {})`；`get_backend_action_profile` 把 `ss_admin.sh` 纳入实时日志 |

请求链路：页面 → `/ _api/`（method=`ss_admin.sh`，params=`["run,update-plugin"]`）→ `ss_admin.sh` → `ss_update.sh update`。


## WAN-start 防重复全量重启

`mod/patch_wan_start_guard.py` 在构建前给 `fancyss/ss/ssconfig.sh` 注入 WAN-start 保护，
并由 `mod/files/fancyss/scripts/ss_wan_start_guard.sh` 提供运行时判断：

- 复用现有 `ss_partial_apply.sh` 的 `wan_services_ready()`，检查代理 SOCKS 监听、DNS 监听、dnsmasq 和 Shadowsocks TLS 辅助进程。
- 同时比较 WAN 签名（接口、地址、网关、DNS、IPv6 路径）与插件配置签名；任一变化、基线缺失或健康检查失败，都回退到原有完整启动。
- 只有 WAN/配置签名一致且服务健康时，WAN-start 才调用原有 `apply_ss_by_nat` 刷新防火墙，不停止或重启代理/DNS进程。
- 完整启动/手动重启成功且健康检查通过后，才原子写入 `/var/run/fancyss-wan-start.state`。该文件位于运行时目录，路由器重启后自然失效，首次启动仍走完整流程。
- `scripts/tests/wan-start-guard.sh` 覆盖基线缺失、WAN变化、配置变化、服务异常和健康状态等路径；`mod/apply.sh` 注入后自动执行语法及回归检查。

## 改东西的规矩

- 要改上面任何一个文件：改 `mod/files/` 下的副本，**不要**改仓库同名路径。
- 要新增定制文件：直接放进 `mod/files/<相对路径>`，`apply.sh` 会自动遍历注入，无需改脚本。
- `.github/workflows/build.yml` 无法自我注入（它决定是否执行 mod），改动直接写在 workflow 里。
- 本地验证：在仓库根执行 `bash mod/apply.sh`，再核对目标文件；该脚本可重复执行（幂等）。

## 版本号规则

本地版本 = `<上游版本>.<本地序号>`：

| 情况 | 版本 |
| --- | --- |
| 上游发布 3.6.1，首次同步 | `3.6.1.1` |
| 同一上游版本下继续改动 | `3.6.1.2` → `3.6.1.3` |
| 上游发布 3.6.2 | `3.6.2.1`（序号重新从 1 开始） |

- 生成逻辑：`.github/workflows/build.yml` 的 `Bump version and refresh release tag`
  （`needs_sync=true` 时取上游版本 + `.1`，否则末位 +1）
- 页面「升级到 x.y.z.w」的比较：`mod/patch_version_scheme.py` 注入 `fss_version_gt`，
  替换原本依赖外部脚本的 `versionCompare`，保证四段版本能正确比较

## 测速残留锁自愈

`mod/patch_webtest.py` 修改 `fancyss/scripts/ss_webtest.sh` 的 `wt_has_active_test_runner`：

原来的实现只要看到 `/tmp/webtest.lock` 就认为"已有测速在跑"，直接跳过——
一次异常中断（被杀/重启）留下的锁会让之后每一次定时测速都空跑，页面永远没有延迟数字。

补丁后：锁文件存在时先校验 `/tmp/webtest.pid` 里的进程是否还活着且是 `ss_webtest.sh`；
没有 pid 文件时以 30 分钟为界；都不满足则删除残留锁并继续测速，同时在 `ss_log.txt` 留一行记录。

## AnyTLS 测速二进制（3.6.2 全 failed）

`mod/patch_anytls_bin.py` 修改 `build-custom.sh`，删除这段历史逻辑：

```sh
local ANYTLS_GO_BIN="${CURR_PATH}/binaries/anytls-go/anytls-client"
local ANYTLS_ZIG_BIN="${CURR_PATH}/fancyss/bin-hnd_v8/anytls-zig"
install -m 755 "${ANYTLS_GO_BIN}" "${ANYTLS_ZIG_BIN}"
```

它会把自编译的 anytls-go **单节点**客户端覆盖到 `anytls-zig` 上。3.6.2 起上游测速脚本改成
`anytls-zig -c <batch.json>` 批量模式，被覆盖后的二进制只认 `-s/-p/-l`，启动即退出
（`flag provided but not defined: -c`），`wt_wait_anytls_batch_ready` 的 `kill -0` 失败，
全部节点被标 `failed`，且因启动命令是 `>/dev/null 2>&1` 而无任何日志。

补丁后保留仓库自带的 `fancyss/bin-*/anytls-zig`（上游 v0.1.11：aarch64 = 199592 字节，
armv7hf = 230348 字节）。`binaries/anytls-go/build.sh` 仍会在 CI 里编译，但产物不再进入安装包。

验证安装后：`ls -l /koolshare/bin/anytls-zig` 应为 199592/230348 字节级别，
`/koolshare/bin/anytls-zig -h 2>&1 | grep -- -c` 应能看到 `-c string`。

## AnyTLS 主代理进程名（3.6.2.1 状态卡「等待」）

`mod/patch_anytls_runtime.py` 修改 `fancyss/ss/ssconfig.sh` 的 `start_anytls`：

原逻辑在 zig 模式下用 `/koolshare/bin/anytls-zig.bak` 启动主代理。而
`fancyss/scripts/ss_listeners.sh` 的 `fss_socks_listener` 是这样判定的：

```sh
fss_named_listener tcp 23456 'v2ray xray naive tuic-client anytls-zig rss-local' local4
...
IFS= read -r name <"/proc/$pid/comm"
case " $3 " in *" $name "*) ...      # 名字必须精确等于 anytls-zig
```

用 `.bak` 启动时进程 comm 是 `anytls-zig.bak`，匹配不到 → `fss_socks_listener` 失败 →
`ss_status.sh` 的 `prepare()` 第四项失败 → 页面「国外连接 / 国内连接」永远显示「等待...」，
而端口实际在监听、`statusctl probe-once` 也正常。

补丁后 zig 模式优先用 `${anytls_bin}`（即 `/koolshare/bin/anytls-zig`，v0.1.11 同时支持
`-server` 单节点和 `-c` 批量），仅在它不存在时才退回 `.bak`；`detect_running_status3`
的进程名统一为 `anytls-zig`。这样主代理和测速共用同一个二进制，进程名也一致。

验证：重启插件后 `ps w | grep anytls` 应显示 `/koolshare/bin/anytls-zig -server ...`，
页面状态几秒内变成 `✓ xx ms`。
