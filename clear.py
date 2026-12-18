#!/usr/bin/env python3
"""将 fancyss 指定的三个分支分别压缩为单个提交，保留各分支当前文件内容。"""

import subprocess
import sys

BRANCHES = (
    "3.0",
    "fix/anytls-merlinbox-tproxy",
    "security/xray-mptcp-2026",
)


def run(*args, check=True):
    result = subprocess.run(
        args,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    output = result.stdout.strip()
    if output:
        print(output)
    if check and result.returncode:
        raise RuntimeError(
            f"命令执行失败（{result.returncode}）：{' '.join(args)}"
        )
    return output


def main():
    print("开始清理 fancyss 三个分支的提交历史。")

    remote_refs = run("git", "ls-remote", "--heads", "origin")
    remote_branches = {
        line.split("\t", 1)[1].removeprefix("refs/heads/")
        for line in remote_refs.splitlines()
        if "\t" in line
    }

    missing = sorted(set(BRANCHES) - remote_branches)
    if missing:
        raise RuntimeError(f"远端缺少预期分支，停止操作：{', '.join(missing)}")

    for branch in BRANCHES:
        print(f"\n========== 清理分支：{branch} ==========")

        run("git", "fetch", "--no-tags", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
        old_sha = run("git", "rev-parse", f"refs/remotes/origin/{branch}")
        tree_sha = run("git", "rev-parse", f"{old_sha}^{{tree}}")
        old_count = run("git", "rev-list", "--count", old_sha)

        print(f"清理前提交数：{old_count}")
        print(f"保留当前文件树：{tree_sha}")

        new_sha = run(
            "git", "commit-tree", tree_sha,
            "-m", f"压缩提交历史：{branch}",
        )

        # 使用 lease 防止清理期间有新提交被覆盖。
        run(
            "git", "push",
            f"--force-with-lease=refs/heads/{branch}:{old_sha}",
            "origin",
            f"{new_sha}:refs/heads/{branch}",
        )

        new_count = run("git", "rev-list", "--count", new_sha)
        if new_count != "1":
            raise RuntimeError(f"{branch} 清理后提交数异常：{new_count}")

        print(f"清理完成：{branch}，提交数 {old_count} -> {new_count}")

    print("\n三个分支均已完成历史压缩。")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n清理失败：{exc}", file=sys.stderr)
        sys.exit(1)
