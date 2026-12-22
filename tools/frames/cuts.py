#!/usr/bin/env python3
"""原片的一段里, 画面在哪变了、字幕带在哪变了

用法:
    python3 tools/frames/cuts.py p07 00:11:00 00:11:30
        第 7 话这半分钟里, 画面 (字幕带以上) 和字幕带各在哪一帧变了, 一处一行, 带时间.
    python3 tools/frames/cuts.py p07 00:11:00 00:11:30 --sheet
        另外把每一处变完之后的那一帧拼成图, 存到 raw/ocr/_sheets/, 每格上面标着时间.
    python3 tools/frames/cuts.py p07 --at 11:07.3 11:08 11:09.5
        不找变化, 只把这几个时间点的帧拼成图. 列出来的变化要亲眼看一看、挑哪一帧来截的时候用.
    python3 tools/frames/cuts.py p07 --at 11:07.3 11:08 --band
        同上, 但只拼字幕带那一条, 一行一个时间点, 放大了看. 认 OCR 漏掉的字用.

给手工补行用 (docs/开发手册.md「手工补一行」): 补一行要填"起""止", 截图要挑时间. 这里把一段里的变化一次列全:
    画面变了          镜头切了、人物换了表情. 补"画面"行、给台词配图, 时间取在它之后
    字幕带变了        出了新的一句、话多出一截、字幕收了. 补漏掉的台词, "起""止"就是前后两处
    两样都变了        多半是换了镜头 (字幕是叠在画面上的, 镜头一换字幕带跟着变), 字幕换没换要看图
    一直在变, N 帧    淡入淡出、人在走、镜头在推. 要截稳住之后的画面, 取这一段末尾之后; 要做连续帧, 这就是那一段
"变了"的量法和按表截图时一样 (grab_frames.most_changed): 差得最大的那一小块超过 --block.
比的是"上一处变化之后的那一帧", 不是前一帧, 所以慢慢淡入的也认得出 (一帧一帧比, 每一步都太小).
一直在抖的镜头会报成很长的一段"一直在变".
"""
import argparse
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common
import grab_frames

GAP = 3           # 两处变化之间隔着不到这么几帧没变的, 算同一段"一直在变"
ACROSS = 4        # 拼图一排几格
WIDTH = 400       # 拼图里每格多宽 (像素)
BAND_WIDTH = 1100 # --band 拼图里每条字幕带多宽 (像素)
BAND_KEEP = 0.6   # --band 只留字幕带上面这么多 (字都在上半截, 下面是空的)


def scan(frames, band_top=common.BAND_TOP, block=grab_frames.LIMIT):
    """一帧一帧看过去 -> (画面变了的帧, 字幕带变了的帧): 两串序号, 从 0 数. 第 0 帧是起点, 不算变."""
    changed, last = ([], []), [None, None]
    for k, frame in enumerate(frames):
        cut = int(frame.shape[0] * band_top)
        band = cv2.cvtColor(frame[cut:], cv2.COLOR_BGR2GRAY).astype(np.int16)
        for which, now in enumerate((grab_frames.picture(frame, band_top), band)):
            if last[which] is None:
                last[which] = now
            elif grab_frames.most_changed(now, last[which]) >= block:
                changed[which].append(k)
                last[which] = now
    return changed


def spans(numbers, gap=GAP):
    """隔得近的并成一段: [3, 40, 41, 43, 90] -> [(3, 3), (40, 43), (90, 90)]"""
    out = []
    for n in numbers:
        if out and n - out[-1][1] <= gap:
            out[-1] = (out[-1][0], n)
        else:
            out.append((n, n))
    return out


def events(picture, band):
    """两串变了的帧 -> [(头一帧, 末一帧, 是什么), ...], 按先后排. 同一帧起头的画面和字幕带并成一条."""
    found = {}
    for what, numbers in (("画面", picture), ("字幕带", band)):
        for first, last in spans(numbers):
            if first in found:
                found[first] = (max(last, found[first][0]), "画面和字幕带都")
            else:
                found[first] = (last, what)
    return [(first, last, what) for first, (last, what) in sorted(found.items())]


def read(cap, first, count):
    """从原片第 first 帧起连着读 count 帧, 读到头就停."""
    cap.set(cv2.CAP_PROP_POS_FRAMES, first)
    for _ in range(count):
        ok, frame = cap.read()
        if not ok:
            return
        yield frame


def sheet(cap, moments, file):
    """moments: [(原片第几帧, 标什么字), ...] -> 拼成一张图存到 file."""
    cells = []
    for number, label in moments:
        frame = next(read(cap, number, 1), None)
        if frame is None:
            continue
        small = cv2.resize(frame, (WIDTH, round(frame.shape[0] * WIDTH / frame.shape[1])), interpolation=cv2.INTER_AREA)
        strip = np.full((24, WIDTH, 3), 255, np.uint8)
        cv2.putText(strip, label, (4, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 200), 1, cv2.LINE_AA)
        cells.append(np.vstack([strip, small]))
    if not cells:
        return False
    blank = np.full_like(cells[0], 255)
    cells += [blank] * (-len(cells) % ACROSS)
    os.makedirs(os.path.dirname(file), exist_ok=True)
    cv2.imwrite(file, np.vstack([np.hstack(cells[k:k + ACROSS]) for k in range(0, len(cells), ACROSS)]),
                [cv2.IMWRITE_JPEG_QUALITY, 88])
    return True


def band_sheet(cap, moments, file, band_top=common.BAND_TOP):
    """moments 同 sheet. 只拼字幕带: 每个时间点一条, 从上往下排, 时间标在右上角."""
    strips = []
    for number, label in moments:
        frame = next(read(cap, number, 1), None)
        if frame is None:
            continue
        top = int(frame.shape[0] * band_top)
        band = frame[top:top + int((frame.shape[0] - top) * BAND_KEEP)]
        band = cv2.resize(band, (BAND_WIDTH, round(band.shape[0] * BAND_WIDTH / band.shape[1])), interpolation=cv2.INTER_CUBIC)
        cv2.putText(band, label, (BAND_WIDTH - 200, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA)
        strips.append(band)
    if not strips:
        return False
    os.makedirs(os.path.dirname(file), exist_ok=True)
    cv2.imwrite(file, np.vstack(strips), [cv2.IMWRITE_JPEG_QUALITY, 88])
    return True


def moment_name(part, times, band):
    """--at 拼出来的图叫什么: 话、头一个和末一个时间 (到十分之一秒), 只拼字幕带的多一个 band."""
    stamp = lambda t: common.fmt_ts(common.parse_ts(t))[:10].replace(":", "").replace(".", "")
    return f"at_{part}_{stamp(times[0])}-{stamp(times[-1])}{'_band' if band else ''}.jpg"


def main():
    p = argparse.ArgumentParser(description="原片的一段里, 画面和字幕带在哪变了. 见文件开头.")
    p.add_argument("part", help="哪一话, 如 p07")
    p.add_argument("start", nargs="?", help="从哪, 写成 时:分:秒, 如 00:11:00")
    p.add_argument("end", nargs="?", help="到哪")
    p.add_argument("--at", nargs="+", metavar="时间", help="不找变化, 只把这几个时间点的帧拼成图")
    p.add_argument("--band", action="store_true", help="和 --at 一起用: 只拼字幕带, 放大了看")
    p.add_argument("--block", type=float, default=grab_frames.LIMIT, help="差得最大的那一小块超过这个数才算变了")
    p.add_argument("--band-top", type=float, default=common.BAND_TOP, help="字幕带上沿")
    p.add_argument("--sheet", action="store_true", help="把每一处变完之后的那一帧拼成图")
    args = p.parse_args()

    part = common.part_name(args.part)
    if bool(args.at) == bool(args.start and args.end):
        sys.exit("给一种: 起和止两个时间, 或者 --at 几个时间点")
    if args.band and not args.at:
        sys.exit("--band 要和 --at 一起用")
    cap = grab_frames.open_video(part)
    fps = cap.get(cv2.CAP_PROP_FPS)
    if args.at:
        moments = [(round(common.parse_ts(t) * fps), common.fmt_ts(common.parse_ts(t))[3:]) for t in args.at]
        file = common.path("raw", "ocr", "_sheets", moment_name(part, args.at, args.band))
        if not (band_sheet if args.band else sheet)(cap, moments, file):
            sys.exit("这几个时间点都读不到帧")
        print(f"拼图: {os.path.relpath(file, common.ROOT)}")
        return
    first, last = round(common.parse_ts(args.start) * fps), round(common.parse_ts(args.end) * fps)
    if last <= first:
        sys.exit("止要晚于起")
    at = lambda number: common.fmt_ts(number / fps)
    found = events(*scan(read(cap, first, last - first + 1), args.band_top, args.block))
    print(f"{part} {args.start} - {args.end} (每秒 {fps:g} 帧, 共 {last - first + 1} 帧): {len(found)} 处")
    for a, b, what in found:
        if a == b:
            print(f"  {at(first + a)}                 {what}变了")
        else:
            print(f"  {at(first + a)} - {at(first + b)}  {what}一直在变, {b - a + 1} 帧")
    if args.sheet and found:
        name = f"cuts_{part}_{at(first)[:8].replace(':', '')}-{at(last)[:8].replace(':', '')}.jpg"
        file = common.path("raw", "ocr", "_sheets", name)
        after = sorted({first + b for _, b, _ in found})            # 每一处变完之后的那一帧, 按先后, 不重复
        if sheet(cap, [(first, at(first) + " start")] + [(n, at(n)) for n in after], file):
            print(f"拼图: {os.path.relpath(file, common.ROOT)}")


if __name__ == "__main__":
    main()
