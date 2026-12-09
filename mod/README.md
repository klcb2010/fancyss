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

## 改东西的规矩

- 要改上面任何一个文件：改 `mod/files/` 下的副本，**不要**改仓库同名路径。
- 要新增定制文件：直接放进 `mod/files/<相对路径>`，`apply.sh` 会自动遍历注入，无需改脚本。
- `.github/workflows/build.yml` 无法自我注入（它决定是否执行 mod），改动直接写在 workflow 里。
- 本地验证：在仓库根执行 `bash mod/apply.sh`，再核对目标文件；该脚本可重复执行（幂等）。
