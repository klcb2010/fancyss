# mod —— fancyss 本地定制层

本目录集中保存 fork 的定制逻辑，避免上游同步时覆盖本地改动。除构建工作流本身外，定制优先放在 `mod/`，由 CI 在打包前注入。

## 注入入口

`.github/workflows/build.yml` 的构建步骤调用：

```bash
bash mod/apply.sh
```

注入流程：

1. 将 `mod/files/<仓库相对路径>` 整文件覆盖到工作区对应位置。
2. 执行 `mod/patch_*.py`，把需要跟随上游源码结构的改动注入到构建工作区。
3. 执行 shell、JavaScript 语法检查，以及 WAN-start 回归测试。

新版管理界面是 `shunt-v2` / Vue。更新源、更新管理和规则计划由 Vue 与后端补丁接管；不再依赖旧 ASP 页面的版本地址文本替换。旧 ASP 兼容补丁仅在检测到旧界面时执行。

## 文件覆盖层

| mod/files 路径 | 注入目标 | 用途 |
| --- | --- | --- |
| `binaries/naive/get_latest.sh` | 同名路径 | NaiveProxy 刷新脚本，自包含，不依赖上游 include 脚本 |
| `binaries/smartdns/get_smartdns.sh` | 同名路径 | SmartDNS 刷新：UPX 可选、API 失败回退现有快照、写入版本标记 |
| `binaries/smartdns/latest.txt` | 同名路径 | 为 `build-custom.sh` 提供 SmartDNS 版本目录标记 |
| `fancyss/scripts/ss_wan_start_guard.sh` | 同名路径 | WAN-start 防重复全量重启的运行时健康检查 |

`mod/files` 下新增文件会由 `apply.sh` 自动注入，无需逐项登记。

## shunt-v2 / Vue 管理界面

| 补丁 | 作用 |
| --- | --- |
| `patch_update_repository.py` | 更新索引及旧版版本文件指向本仓库正式 Release；下载地址使用本仓库 Release；支持四段版本号；升级成功后排队一次延迟测速 |
| `patch_v2_update_manager.py` | Vue 更新管理页增加插件自动更新计划；DBus 状态读取与保存桥接；更新后刷新 Vue bundle 缓存版本 |
| `patch_v2_rule_schedule.py` | 规则自动更新只保留禁用、每天、每周、每月四种计划 |
| `patch_upgrade_channel.py` | 插件升级操作统一走经过管理策略校验的 RPC 通道 |
| `patch_version_scheme.py` | Vue 运行时支持上游三段版本号加 fork 本地第四段版本号比较 |
| `patch_home_toolbar.py` | 首页移除独立的「更新日志」和「帮助」按钮，保留版本入口 |

### 插件自动更新

- Vue 页面提供禁用、每天、每周、每月计划，以及小时、分钟、星期和日期设置。
- 默认计划为每天 **04:30**；字段缺省时按开启处理。
- 设置保存通过 `ss_rule_update.sh` 的专用 action `3`，只更新 `ssautoupdate` cron，不重启代理服务。
- 自动更新任务在系统启动时注册，不依赖代理服务是否启用。
- 任务调用 `ss_update.sh 0 scheduled`，更新源只指向本仓库正式 Release。

### 规则自动更新

Vue 页面仅保留四种计划：禁用、每天、每周、每月。周、日及时刻控件按计划动态显示；旧数据库中已废弃的间隔/自定义小时模式按禁用处理。规则设置仍使用原有规则更新保存 action，不与插件自动更新的专用 action 混用。

## 后端与运行时补丁

| 补丁 | 作用 |
| --- | --- |
| `patch_auto_update.py` | 注册插件自动更新 cron；将自动更新配置纳入局部应用变更检测；增加仅更新 cron 的专用 action |
| `patch_admin_hint.py` | 管理会话失效提示节流从 10 秒调整为 120 秒，并更新脚本缓存版本 |
| `patch_webtest.py` | 清理失效测速锁，避免异常中断后定时测速永久跳过 |
| `patch_anytls_bin.py` | 阻止旧 anytls-go 单节点程序覆盖支持批量测速的上游 `anytls-zig` |
| `patch_anytls_runtime.py` | AnyTLS 主代理优先以 `anytls-zig` 原名启动，保证进程状态识别一致 |
| `patch_naive_cache.py` | 缓存 NaiveProxy 原始 release 压缩包，供 Actions 复用 |
| `patch_build_custom.py` | 调整自定义构建流程中的 fork 兼容项 |
| `patch_detect_running_status.py` | 修复运行状态检测覆盖原始第二参数的问题 |
| `patch_config_fix.py` | 兼容配置保存路径中的历史参数问题 |
| `patch_wan_start_guard.py` | 注入 WAN-start 防重复重启保护，并执行对应回归测试 |

### WAN-start 防重复全量重启

只有 WAN/配置签名未变化且代理服务健康时，WAN-start 才只刷新防火墙；签名变化、基线缺失或健康检查失败时，回退原有完整启动流程。成功且健康检查通过后才写入运行时状态文件。状态文件位于运行时目录，重启后自然失效，首次启动仍执行完整流程。

回归脚本 `scripts/tests/wan-start-guard.sh` 覆盖基线缺失、WAN 变化、配置变化、服务异常和健康状态等路径。

### AnyTLS

保留上游原生 `anytls-zig`，不再用仅支持单节点参数的旧构建产物覆盖它。主代理也使用该二进制的原名启动，避免 `/proc/<pid>/comm` 与监听检测白名单不匹配。

## 维护约定

- 修改已有定制：优先编辑 `mod/files/` 中的覆盖副本或对应 `mod/patch_*.py`，不要直接修改上游同名源文件。
- 新增整文件覆盖：放入 `mod/files/<仓库相对路径>`，由脚本自动注入。
- 构建工作流决定是否执行注入，不能通过 `mod/apply.sh` 自我注入；工作流本身直接维护。
- 补丁必须可重复执行。新增补丁应包含明确锚点检查，锚点不匹配时应失败退出，避免静默生成不完整包。
- 本地验证：在仓库根目录执行 `bash mod/apply.sh`，随后检查目标文件和脚本输出。

## 版本号规则

本地版本格式为 `<上游版本>.<本地序号>`：

| 情况 | 本地版本 |
| --- | --- |
| 上游发布 3.6.1，首次同步 | `3.6.1.1` |
| 同一上游版本继续修改 | `3.6.1.2`、`3.6.1.3` |
| 上游发布 3.6.2 | `3.6.2.1` |

版本号由 `.github/workflows/build.yml` 的版本更新步骤维护：同步上游新正式版本时本地序号重置为 1；同一上游版本下继续修改时末位递增。Vue 和后端更新比较均支持第四段本地序号。
