#!/usr/bin/env python3
"""完全使用上游 AnyTLS 实现，保留原生 anytls-zig（支持 -server 与 -c）。

背景：build-custom.sh 里有一段历史逻辑，把自编译的 anytls-go 单节点客户端
（binaries/anytls-go/anytls-client）覆盖到 fancyss/bin-hnd_v8/anytls-zig。
3.6.2 起上游测速脚本改用 `anytls-zig -c <batch.json>` 批量模式，被覆盖后的
二进制只认 -s/-p/-l，启动即退出，导致所有 AnyTLS 节点测速显示 failed。

上游已同时提供主代理和批量测速能力；本地 Go 客户端不再参与构建或安装包生成，避免重复维护协议实现。本补丁只阻止历史覆盖逻辑，保留上游 anytls-zig。
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = root / "build-custom.sh"

MARK_START = "# Make AnyTLS Go use the legacy anytls-zig filename"
MARK_NEW = "mod: keep upstream anytls-zig"

if not target.is_file():
    print("    WARNING: build-custom.sh not found")
    sys.exit(0)

text = target.read_text(encoding="utf-8")
if MARK_NEW in text:
    print("    build-custom.sh: anytls-zig override already disabled")
    sys.exit(0)

lines = text.splitlines(keepends=True)
start = None
for idx, line in enumerate(lines):
    if MARK_START in line:
        start = idx
        break

if start is None:
    print("    WARNING: anytls-zig override anchor not found")
    sys.exit(0)

end = None
for idx in range(start, min(start + 30, len(lines))):
    if lines[idx].strip() == "fi":
        end = idx
        break

if end is None:
    print("    WARNING: anytls-zig override block end not found")
    sys.exit(0)

new_block = (
    "\t# [mod] 3.6.2 起上游测速改用 anytls-zig v0.1.11 批量模式（-c batch.json），\n"
    "\t# 旧的 anytls-go 单节点客户端不兼容；此处保留仓库自带的 anytls-zig，\n"
    "\t# " + MARK_NEW + " (batch mode)\n"
    "\techo \">>> mod: keep upstream anytls-zig (batch mode)\"\n"
)

lines[start:end + 1] = [new_block]
target.write_text("".join(lines), encoding="utf-8")
print("    build-custom.sh: use upstream AnyTLS implementation; Go override disabled")
