# mod —— fancyss 本地定制层

上游同步（`git merge upstream/3.0 -X theirs`）会覆盖同名文件，因此**本地改动不要直接写进仓库原文件**，统一放在 `mod/` 下，由 CI 在打包前注入。

## 注入方式

`.github/workflows/build.yml` 的 `Build packages` 步骤第一行执行：

```bash
bash mod/apply.sh
```

`mod/apply.sh` 干两件事：

1. `mod/files/<仓库相对路径>` 整文件覆盖到仓库同路径；
2. 把 `fancyss/webs/Module_shadowsocks.asp` 里「检查并更新」使用的版本地址替换成
   `https://raw.githubusercontent.com/klcb2010/fancyss/security/xray-mptcp-2026/packages/version.json.js`。

## 当前注入清单

| 文件 | 作用 |
| --- | --- |
| `binaries/naive/get_latest.sh` | NaiveProxy 刷新，自包含（不依赖 `binaries/scripts/update_include.sh`） |
| `binaries/smartdns/get_smartdns.sh` | SmartDNS 刷新：upx 可选、API 失败回退现有快照、写 `latest.txt` |
| `binaries/smartdns/latest.txt` | `build-custom.sh` 定位版本目录用的标记 |
| `ss_update.sh` | 插件「检查并更新」的升级脚本，下载本仓库 release 包 |

## 注意

- 改脚本只改 `mod/files/` 下的副本，它是构建的权威源。
- `.github/workflows/build.yml` 不能放进 mod（它决定是否执行 mod），改动直接写在 workflow 里，已由 merge 白名单保护。
- 本地验证：在仓库根执行 `bash mod/apply.sh`，然后核对对应文件内容。
