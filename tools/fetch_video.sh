#!/usr/bin/env bash
# 从 B 站取一话原片, 存成 raw/video/<话>.mp4
#
# 用法:
#   tools/fetch_video.sh p04-2 BV15x411H7bg 2       话的名字   BV 号 (或整条链接)   第几 P (不写就是 1)
#
# 要在自己电脑的终端里跑. 前置: yt-dlp, ffmpeg (brew install yt-dlp ffmpeg).
#
# 做法是 2026-12 取前四话时一步步试出来的, B 站那边一变就可能要跟着改:
#   - 每个请求都带 Range 头, 不带会报 567.
#   - 视频、音频分开取, 最后用 ffmpeg 原样封装到一起 (不重新编码).
#   - 视频指定 H.264 的格式号. 让 yt-dlp 自己挑, 会挑到取不动的那种 (403).
#       30032 = 480p   30016 = 360p   30064 = 720p (要登录)
#   - 带不带浏览器里的登录信息, 哪种能通没有定数, 所以先不带、再带, 挨个试, 通了就停.
#   - 一定要写明第几 P. 不写的话, 一个投稿里的几个 P 会存成同一个文件名, 后面的被跳过.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BROWSER="${BROWSER:-chrome}"          # 登录着 B 站的那个浏览器. 换一个: BROWSER=safari tools/fetch_video.sh ...

[ $# -ge 2 ] || { sed -n '2,5p' "$0"; exit 1; }
NAME="$1"; SRC="$2"; P="${3:-1}"

if ! printf '%s' "$NAME" | grep -Eq '^p[0-9][0-9](-[0-9]+)?$'; then
  echo "!! 话的名字要写成 p03 或 p04-1 这样, 写的是: $NAME"; exit 1
fi
case "$SRC" in
  http*) URL="${SRC%%\?*}" ;;         # 链接里 ? 后面那一串是来源追踪, 不要
  *)     URL="https://www.bilibili.com/video/$SRC" ;;
esac
for tool in yt-dlp ffmpeg; do
  command -v "$tool" >/dev/null || { echo "!! 没找到 $tool, 先装: brew install yt-dlp ffmpeg"; exit 1; }
done

mkdir -p "$ROOT/raw/video"
cd "$ROOT/raw/video"
if [ -e "$NAME.mp4" ]; then echo "raw/video/$NAME.mp4 已经有了, 不重取。"; exit 0; fi

# try 说明 输出文件 yt-dlp的参数...   取成了返回 0. 文件已经在了就不再取.
try() {
  local what="$1" out="$2"; shift 2
  if [ -s "$out" ]; then return 0; fi
  rm -f "$out.part"                   # 上一种取法留下的半截文件, 格式不同, 不能接着下
  echo "==> 试: $what"
  yt-dlp --add-headers "Range:bytes=0-" --playlist-items "$P" -o "$out" "$@" "$URL" || true
  [ -s "$out" ]
}

V="$NAME.v.mp4"; A="$NAME.a.m4a"

try "视频 480p, 不带登录" "$V" -f 30032 \
|| try "视频 360p, 不带登录" "$V" -f 30016 \
|| try "视频 480p, 带登录" "$V" --cookies-from-browser "$BROWSER" -f 30032 \
|| try "视频 360p, 带登录" "$V" --cookies-from-browser "$BROWSER" -f 30016 \
|| try "视频 720p, 带登录" "$V" --cookies-from-browser "$BROWSER" -f 30064 \
|| try "视频 让 yt-dlp 挑一个 H.264 的, 带登录" "$V" --cookies-from-browser "$BROWSER" -S "vcodec:h264" -f bv \
|| {
  echo "!! 视频几种取法都不通。可以看看:"
  echo "   - 本机开着代理的话, 关掉再试"
  echo "   - yt-dlp -U 升到最新"
  echo "   - yt-dlp --cookies-from-browser $BROWSER -F \"$URL?p=$P\"  看这一 P 有哪些格式号"
  exit 1
}

try "音频, 不带登录" "$A" -f ba \
|| try "音频, 带登录" "$A" --cookies-from-browser "$BROWSER" -f ba \
|| { echo "!! 音频取不下来。视频已经在 raw/video/$V, 再跑一次本命令只会补音频。"; exit 1; }

echo "==> 合并"
ffmpeg -loglevel error -i "$V" -i "$A" -c copy "$NAME.mp4"
rm -f "$V" "$A"                       # 合并成了, 两个中间文件就用不上了
echo ""
echo "好了: raw/video/$NAME.mp4"
echo "下一步: python3 tools/ocr/ocr_subs.py $NAME"
