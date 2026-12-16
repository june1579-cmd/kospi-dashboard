#!/usr/bin/env bash
# docs/ → web-gate/_site/kospi-dashboard/ (관문 Worker 가 함께 올릴 웹판 파일). 옛 github.io 와 같은 경로가 되게 한 겹 안에 둔다.
# 빼는 것: 점(.)·밑줄(_)로 시작하는 이름(GitHub Pages 도 안 내보내던 것 — _config.yml 등), 옛 주소용 안내 쪽(404.html).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/.." && pwd)
out="$here/_site"
rm -rf "$out"
mkdir -p "$out/kospi-dashboard"
cp -a "$root/docs/." "$out/kospi-dashboard/"
find "$out/kospi-dashboard" -mindepth 1 -depth \( -name '.*' -o -name '_*' \) -exec rm -rf {} +
rm -f "$out/kospi-dashboard/404.html"
n=$(find "$out" -type f | wc -l)
big=$(find "$out" -type f -size +24M | head -1)
echo "웹판 파일 $n개 · $(du -sh "$out" | cut -f1)"
if [ "$n" -gt 19000 ]; then echo "::error::파일이 너무 많음($n개) — 무료 한도 20,000"; exit 1; fi
if [ -n "$big" ]; then echo "::error::25MB 넘는 파일: $big"; exit 1; fi
if [ ! -f "$out/kospi-dashboard/index.html" ] || [ ! -f "$out/kospi-dashboard/webnav.js" ]; then echo "::error::웹판 기본 파일이 없음"; exit 1; fi
