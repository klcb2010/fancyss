#!/usr/bin/env python3
"""让 NaiveProxy 下载压缩包跨 Actions 构建复用；仅由 mod 注入。"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
target = root / "binaries/scripts/update_include.sh"
if not target.exists():
    raise SystemExit("ERROR: binaries/scripts/update_include.sh not found")

text = target.read_text(encoding="utf-8", errors="surrogateescape")
marker = "naive_archive_cache_v1"
if marker in text:
    print("    update_include.sh: NaiveProxy archive cache already patched")
    raise SystemExit(0)

old = '''  rm -f "$FILE_NAME"

  wget -O "$FILE_NAME" "$URL" >/dev/null 2>&1

  if [ $? = !0 ];then
	echo "download failed!"
  fi
'''
new = '''  # naive_archive_cache_v1: keep the release archive in binaries/naive/
  # so actions/cache can reuse it on the next build.
  if [ -s "$FILE_NAME" ]; then
    echo "cache hit: $FILE_NAME"
  else
    rm -f "$FILE_NAME.part"
    if ! wget -O "$FILE_NAME.part" "$URL"; then
      rm -f "$FILE_NAME.part"
      echo "download failed: $URL" >&2
      return 1
    fi
    mv -f "$FILE_NAME.part" "$FILE_NAME"
  fi
'''
if text.count(old) != 1:
    raise SystemExit("ERROR: expected exactly one release download block in update_include.sh")
text = text.replace(old, new, 1)

old_rm = '  rm "$FILE_NAME"\n  if [ "$3" = "best" ];then'
new_rm = '  # Keep FILE_NAME for the Actions archive cache.\n  if [ "$3" = "best" ];then'
if text.count(old_rm) != 1:
    raise SystemExit("ERROR: expected exactly one archive cleanup block in update_include.sh")
text = text.replace(old_rm, new_rm, 1)

target.write_text(text, encoding="utf-8", errors="surrogateescape")
print("    update_include.sh: NaiveProxy release archive cache injected")
