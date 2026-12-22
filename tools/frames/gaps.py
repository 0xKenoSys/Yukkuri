#!/usr/bin/env python3
"""台词表相邻两行之间的空当里, 原片还有哪些画面没进表

用法:
    python3 tools/frames/gaps.py 8
        第 8 集: 相邻两行在原片里隔了一秒以上的地方, 回原片看那一段, 把里头稳住的画面一处一行列出来,
        连同补它的那条 add_row.py 命令.
    python3 tools/frames/gaps.py 8 --sheet
        另外把列出来的画面拼成图, 存到 raw/ocr/_sheets/, 每格上面标着编号、插在第几行后面、时间.
    python3 tools/frames/gaps.py 8 --least 0.5
        半秒以上的空当都看 (默认 1 秒).

给谁用: 按 OCR 表起的台词表只有带字幕的句子. 骰子板、对决画面、没有台词的镜头, OCR 认不到字, 表里就没有,
要手工补 (docs/开发手册.md「手工补一行」). 这里把它们一次找出来, 免得一段一段对着原片翻.

怎么找:
    空当      相邻两行, 同一话, 后一行的"起"比前一行结束的时间晚 --least 秒以上. 连续帧那一行结束在它最后一帧.
    稳住      空当里连着 STEADY 帧画面没动 (前后两帧差得最大的那一小块不到 MOVE), 而且头尾没有慢慢变亮变暗.
              淡入淡出、镜头在摇、人在走的那些帧不算; 它们要做成连续帧, 用 cuts.py 看.
    不列的    近乎全黑的; 带着字幕框、画面又和前一行或后一行一样的 (那是台词前后空着的字幕框, 表里已经有这张图了);
              和刚列出的上一处一样的.
    哪种类型  画面上没有字幕框的 (骰子板这类整幅的) 建议"整帧", 有字幕框的建议"画面".
    停多久    照它在原片里稳住的时间, 最短 400 毫秒, 最长 2 秒, 凑到 50 毫秒.

只列不改: 列出来的不一定都要. 要哪几处, 照打印出来的命令用 add_row.py 补, 从下往上补 (插了一行, 它下面各行的行号都加一).
找的只是"稳住的画面". 一句话当中换了表情、OCR 整句漏掉的台词, 这里看不出来 —— 前一种用 check_frames.py --unshare,
后一种看拼图里字幕框上有没有字 (有字的会被当成"画面"列出来, 补的时候改成带 --text 的台词).
"""
import argparse
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common
import cuts
import grab_frames

LEAST = 1.0       # 两行之间隔了这么多秒以上才回原片看 (--least 的默认值)
STEADY = 10       # 连着这么多帧没动才算稳住
MOVE = 8.0        # 前后两帧差得最大的那一小块不到这个数, 算没动 (压缩的噪点在 3 以下, 慢慢淡入的每一步在 10 上下)
FADE = 12.0       # 一段的头一帧和末一帧整幅平均差出这个数, 是在慢慢变亮变暗, 不算稳住
DARK = 10.0       # 整幅平均比这个暗、最亮的地方也不到 DARK_PEAK, 当作全黑
DARK_PEAK = 60
SHOW = (400, 2000)  # 建议的"时长", 最短和最长 (毫秒)

# 字幕框是一条半透明的紫色: 蓝和红都比绿高出一截. 数是在 p09 上量的 —— 有框的帧里这样的像素占七成半以上
# (框后面是黑底、红底、白底都一样), 没框的 (骰子板、对决画面、空场景) 不到一成; 只有墙是紫的那几处到四成.
BAND_BLUE, BAND_RED = 15, 8       # 蓝、红各比绿高出多少才算紫
BAND_SHARE = 0.6                  # 字幕带里这样的像素占到这么多, 算有字幕框
BAND_EDGE = 6                     # 量的时候四边各让开几个像素 (框的描边、画面的黑边)


def has_band(frame, band_top=common.BAND_TOP):
    """这一帧上有没有字幕框."""
    top = int(frame.shape[0] * band_top) + BAND_EDGE
    band = frame[top:frame.shape[0] - BAND_EDGE, BAND_EDGE:frame.shape[1] - BAND_EDGE].astype(np.int16)
    blue, green, red = band[..., 0], band[..., 1], band[..., 2]
    return float(((blue > green + BAND_BLUE) & (red > green + BAND_RED)).mean()) > BAND_SHARE


def is_dark(frame):
    return float(frame.mean()) < DARK and int(frame.max()) < DARK_PEAK


def row_end(row):
    """这一行在原片里到哪结束 (秒). 平常是"止"; 填了三个数的连续帧, "起""止"都是第一帧, 结束在它最后一帧."""
    m = common.RUN.fullmatch((row.get("帧") or "").strip())
    if m:
        return common.parse_ts(row["起"]) + (int(m.group(1)) - 1) * int(m.group(2)) / 1000
    return common.parse_ts(row["止"])


def gaps(rows, least=LEAST):
    """相邻两行之间的空当 -> [(前一行的行号, 话, 从哪秒, 到哪秒), ...].
    rows 要先过 common.number_lines. 只看挨着的、同一话的、时间往后走的两行; 没填出处的行 (字卡) 跳过, 不拿它当邻居."""
    placed = [r for r in rows if r.get("原话") and r.get("起") and r.get("止")]
    found = []
    for before, after in zip(placed, placed[1:]):
        start, end = row_end(before), common.parse_ts(after["起"])
        if before["原话"] == after["原话"] and end - start > least:
            found.append((int(before["行"]), before["原话"], start, end))
    return found


def steady(frames, least=STEADY, move=MOVE, fade=FADE):
    """一串帧里稳住的几段 -> [(头一帧, 末一帧), ...], 序号从 0 数.
    稳住 = 连着 least 帧以上, 前后两帧画面都没动; 头尾整幅差得多的 (在慢慢变亮变暗, 每一步都小) 不算."""
    pictures = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.int16) for f in frames]
    cut = [0] + [k for k in range(1, len(pictures))
                 if grab_frames.most_changed(pictures[k], pictures[k - 1]) >= move] + [len(pictures)]
    found = []
    for first, after in zip(cut, cut[1:]):
        last = after - 1
        if after - first >= least and float(np.abs(pictures[first] - pictures[last]).mean()) <= fade:
            found.append((first, last))
    return found


def same(a, b, band_top=common.BAND_TOP):
    """两帧是不是同一画面 (只比字幕带以上), 和按表截图时用的是同一把尺."""
    return grab_frames.most_changed(grab_frames.picture(a, band_top), grab_frames.picture(b, band_top)) < grab_frames.LIMIT


def show_for(seconds):
    """在原片里稳住了这么久 -> 建议停多少毫秒."""
    return int(round(min(max(seconds * 1000, SHOW[0]), SHOW[1]) / 50) * 50)


def pick(frames, fps, neighbours):
    """一个空当里的帧 -> 值得补的画面 [(头一帧, 末一帧, 类型, 停多少毫秒), ...].
    neighbours: 前一行和后一行各自用的那一帧 (读不到的不给); 带字幕框、画面又和它们一样的不列."""
    found, last = [], None
    for first, end in steady(frames):
        frame = frames[(first + end) // 2]
        if is_dark(frame):
            continue
        band = has_band(frame)
        if band and any(same(frame, n) for n in neighbours):
            last = frame
            continue
        if last is not None and grab_frames.most_changed(*(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.int16)
                                                           for f in (frame, last))) < grab_frames.LIMIT:
            continue
        last = frame
        found.append((first, end, "画面" if band else "整帧", show_for((end - first + 1) / fps)))
    return found


def look(ep, least=LEAST):
    """一集里各个空当值得补的画面 -> [(前一行的行号, 话, 起, 止, 类型, 停多少毫秒), ...], 起止是秒."""
    _, rows = common.read_table(common.script_path(ep))
    rows = common.number_lines(rows)
    by_line = {int(r["行"]): r for r in rows}
    placed = [r for r in rows if r.get("原话") and r.get("起") and r.get("止")]
    following = {int(a["行"]): b for a, b in zip(placed, placed[1:])}
    caps, found = {}, []
    for line, part, start, end in gaps(rows, least):
        cap = caps.setdefault(part, grab_frames.open_video(part))
        fps = cap.get(cv2.CAP_PROP_FPS)
        first, last = round(start * fps) + 1, round(end * fps) - 1
        frames = list(cuts.read(cap, first, last - first + 1))
        around = [grab_frames.read_frame(cap, common.midpoint(r)) for r in (by_line[line], following[line])]
        for a, b, kind, ms in pick(frames, fps, [f for f in around if f is not None]):
            found.append((line, part, (first + a) / fps, (first + b + 1) / fps, kind, ms))
    return found, caps


def main():
    p = argparse.ArgumentParser(description="台词表相邻两行之间的空当里, 原片还有哪些画面没进表. 见文件开头.")
    p.add_argument("ep", help="第几集, 如 8")
    p.add_argument("--least", type=float, default=LEAST, help="隔了多少秒以上的空当才看")
    p.add_argument("--sheet", action="store_true", help="把列出来的画面拼成图")
    args = p.parse_args()

    ep = common.ep_name(args.ep)
    found, caps = look(ep, args.least)
    print(f"{ep}: 空当里有 {len(found)} 处画面没进表")
    for n, (line, part, start, end, kind, ms) in enumerate(found, 1):
        print(f"  #{n}  第 {line} 行后  {part} {common.fmt_ts(start)} - {common.fmt_ts(end)}  {kind}  停 {ms}")
        print(f"      python3 tools/frames/add_row.py {int(ep[2:])} --after {line} --from {common.fmt_ts(start)} "
              f"--to {common.fmt_ts(end)} --kind {kind} --ms {ms}")
    if found:
        print("要哪几处就跑哪几条, 从下往上跑 (插了一行, 它下面各行的行号都加一).")
    if args.sheet and found:
        files = []
        for part, cap in caps.items():
            fps = cap.get(cv2.CAP_PROP_FPS)
            moments = [(round((start + end) / 2 * fps), f"#{n} L{line} {common.fmt_ts(start)[3:10]} {'F' if kind == '整帧' else 'P'}")
                       for n, (line, where, start, end, kind, _) in enumerate(found, 1) if where == part]
            file = common.path("raw", "ocr", "_sheets", f"gaps_{ep}_{part}.jpg")
            if moments and cuts.sheet(cap, moments, file):
                files.append(os.path.relpath(file, common.ROOT))
        print("拼图 (每格: 编号 第几行后 时间, F 整帧 / P 画面): " + "、".join(files))


if __name__ == "__main__":
    main()
