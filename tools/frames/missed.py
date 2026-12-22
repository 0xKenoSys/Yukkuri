#!/usr/bin/env python3
"""台词表相邻两行之间的空当里, 原片还有哪些字幕没进表 (OCR 整句漏掉的台词)

用法:
    python3 tools/frames/missed.py 11
        第 11 集: 相邻两行在原片里隔了 0.2 秒以上的地方, 回原片一帧一帧看字幕框上有没有字,
        有字、表里和 OCR 表里又都没有这一段的, 一处一行列出来, 连同补它的那条 add_row.py 命令 (字要自己照图填).
    python3 tools/frames/missed.py 11 --sheet
        另外把列出来的各处的字幕带拼成图, 存到 raw/ocr/_sheets/, 一处一条, 右上角标着编号、插在第几行后面、时间.
    python3 tools/frames/missed.py 11 --least 0.5
        半秒以上的空当才看 (默认 0.2 秒).

给谁用: OCR 是每秒采四次样认的字, 一两个字、一闪而过的短句, 只有省略号的句子, 常常整句漏掉;
band_sheets.py 的拼图只照出表里已有的行, 漏掉的看不到. gaps.py 找的是空当里没有字的画面, 这里找的是有字的, 两样合起来才把空当看全.

怎么认"框上有字":
    先要有字幕框 (band.py). 字幕都带着黑色的描边; 框是半透明的, 框后面再黑的东西透出来也被染亮了
    (量过各话: 框身最暗的地方, 三个颜色里最亮的那个也有 64 以上), 所以字幕带里比 INK 还暗的点只能是画在框上面的 —— 字的描边.
    这样的点在字幕带上半截里占到 WORDS, 算有字. 量过前十一集: 空的框是 0; 最短的句子 (“诶”、“……”) 也有它的两倍以上.
    字幕带最下面那一条 (字到不了的地方) 也有这样的黑点的不算: 那是整条框都暗着 (场景正从黑里淡入),
    或者有黑东西从上到下压在框上 (第十一集那团黑影), 都不是字. 只伸进框的上半截的黑东西仍会被当成字: 列出来看一眼.
哪些不列:
    OCR 表里有的时间    表里没有、OCR 表里有的句子是作者删掉的, 不是漏的. 前后各让出 PAD 秒 (OCR 记的起止本来就差着这么多).
    和前后行的字一样的  前一句的字幕多留了几帧, 后一句的早出了几帧.
    太短的              连着不到 SHORT 帧.
只列不改. 列出来的照图认字, 用 add_row.py --text 补; 从下往上补, 或者写成清单交给 add_rows.py.
没有字幕框、字直接压在画面上的句子 (黑底上跳出来的字) 这里认不到, 那种在 gaps.py 的拼图里看.
"""
import argparse
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import band
import common
import cuts
import gaps
import grab_frames

LEAST = 0.2       # 两行之间隔了这么多秒以上才回原片看 (--least 的默认值)
INK = 45          # 字幕带里的一个点, 三个颜色里最亮的那个也不到这个数, 算描边的黑
WORDS = 0.003     # 这样的点在字幕带上半截里占到这么多, 算框上有字
FLOOR = 0.7       # 字幕带从上往下这么多以下, 是字到不了的地方 (三行字也只到六成半)
DARK = 0.02       # 那一条里描边那么黑的点占到这么多, 是整条框暗着或者有黑东西压着, 不当成字
SAME = 0.7        # 两帧描边的黑点重合到这么多 (重合的 / 合起来的), 算同一行字
SHORT = 3         # 连着不到这么几帧的不列
PAD = 0.25        # OCR 表里记的起止是每秒采四次样记下的, 前后各让出这么多秒


def ink(frame, band_top=common.BAND_TOP):
    """字幕带上半截里描边的黑点, 一张真假图 (True = 黑点). 只看上半截 (字都在那里), 四边让开框的描边."""
    top = int(frame.shape[0] * band_top)
    part = frame[top + band.EDGE:top + int((frame.shape[0] - top) * cuts.BAND_KEEP), band.EDGE:frame.shape[1] - band.EDGE]
    return part.max(axis=2) < INK


def has_words(frame, band_top=common.BAND_TOP):
    """这一帧的字幕框上有没有字: 有框, 上半截有描边的黑点, 最下面那一条没有."""
    top = int(frame.shape[0] * band_top)
    foot = frame[top + int((frame.shape[0] - top) * FLOOR):frame.shape[0] - band.EDGE, band.EDGE:frame.shape[1] - band.EDGE]
    return (band.has_box(frame, band_top) and float(ink(frame, band_top).mean()) >= WORDS
            and float((foot.max(axis=2) < INK).mean()) < DARK)


def same_words(a, b):
    """两张描边的真假图 (ink 给的) 是不是同一行字. 不比底色: 同一句话说着的时候框后面的画面可以换."""
    both, either = int((a & b).sum()), int((a | b).sum())
    return either > 0 and both / either >= SAME


def runs(frames, skip=()):
    """一串帧里框上有字的几段 -> [(头一帧, 末一帧), ...], 序号从 0 数. 字换了另起一段.
    skip: 这些序号的帧不看 (OCR 表里已经有的时间), 碰上了一段就到此为止."""
    found, first, last = [], None, None
    for k, frame in enumerate(frames):
        now = ink(frame) if k not in skip and has_words(frame) else None
        if first is not None and (now is None or not same_words(now, last)):
            found.append((first, k - 1))
            first = None
        if now is not None:
            first, last = (k if first is None else first), now
    if first is not None:
        found.append((first, len(frames) - 1))
    return found


def pick(frames, neighbours, skip=()):
    """一个空当里的帧 -> 值得补的字幕 [(头一帧, 末一帧), ...].
    neighbours: 前一行和后一行各自用的那一帧 (读不到的不给); 字和它们一样的不列. 太短的不列."""
    theirs = [ink(n) for n in neighbours if has_words(n)]
    found = []
    for first, last in runs(frames, skip):
        mine = ink(frames[(first + last) // 2])
        if last - first + 1 >= SHORT and not any(same_words(mine, t) for t in theirs):
            found.append((first, last))
    return found


def known(part):
    """这一话的 OCR 表里各句的起止 -> [(起, 止), ...] (秒). 没有 OCR 表就是空的."""
    table = common.ocr_path(part)
    if not os.path.exists(table):
        return []
    return [(common.parse_ts(r["起"]), common.parse_ts(r["止"])) for r in common.read_table(table)[1] if r.get("起") and r.get("止")]


def covered(spans, first, count, fps, pad=PAD):
    """从原片第 first 帧起的 count 帧里, 落在 spans (前后各让出 pad 秒) 里的是哪几帧 -> 序号的集合, 从 0 数."""
    return {k for k in range(count) if any(a - pad <= (first + k) / fps <= b + pad for a, b in spans)}


def look(ep, least=LEAST):
    """一集里各个空当没进表的字幕 -> [(前一行的行号, 话, 起, 止), ...], 起止是秒; 另给打开着的各话原片."""
    _, rows = common.read_table(common.script_path(ep))
    rows = common.number_lines(rows)
    by_line = {int(r["行"]): r for r in rows}
    placed = [r for r in rows if r.get("原话") and r.get("起") and r.get("止")]
    following = {int(a["行"]): b for a, b in zip(placed, placed[1:])}
    caps, spans, found = {}, {}, []
    for line, part, start, end in gaps.gaps(rows, least):
        cap = caps.setdefault(part, grab_frames.open_video(part))
        fps = cap.get(cv2.CAP_PROP_FPS)
        first, last = round(start * fps) + 1, round(end * fps) - 1
        frames = list(cuts.read(cap, first, last - first + 1))
        around = [grab_frames.read_frame(cap, common.midpoint(r)) for r in (by_line[line], following[line])]
        skip = covered(spans.setdefault(part, known(part)), first, len(frames), fps)
        for a, b in pick(frames, [f for f in around if f is not None], skip):
            found.append((line, part, (first + a) / fps, (first + b + 1) / fps))
    return found, caps


def main():
    p = argparse.ArgumentParser(description="台词表相邻两行之间的空当里, 原片还有哪些字幕没进表. 见文件开头.")
    p.add_argument("ep", help="第几集, 如 11")
    p.add_argument("--least", type=float, default=LEAST, help="隔了多少秒以上的空当才看")
    p.add_argument("--sheet", action="store_true", help="把列出来的各处的字幕带拼成图")
    args = p.parse_args()

    ep = common.ep_name(args.ep)
    found, caps = look(ep, args.least)
    print(f"{ep}: 空当里有 {len(found)} 处字幕没进表")
    for n, (line, part, start, end) in enumerate(found, 1):
        print(f"  #{n}  第 {line} 行后  {part} {common.fmt_ts(start)} - {common.fmt_ts(end)}")
        print(f"      python3 tools/frames/add_row.py {int(ep[2:])} --after {line} --from {common.fmt_ts(start)} "
              f'--to {common.fmt_ts(end)} --text "照图填"')
    if found:
        print("字照拼图认 (加 --sheet). 要哪几处就跑哪几条, 从下往上跑; 多的写成清单交给 add_rows.py.")
    if args.sheet and found:
        files = []
        for part, cap in caps.items():
            fps = cap.get(cv2.CAP_PROP_FPS)
            moments = [(round((start + end) / 2 * fps), f"#{n} L{line} {common.fmt_ts(start)[3:10]}")
                       for n, (line, where, start, end) in enumerate(found, 1) if where == part]
            file = common.path("raw", "ocr", "_sheets", f"missed_{ep}_{part}.jpg")
            if moments and cuts.band_sheet(cap, moments, file):
                files.append(os.path.relpath(file, common.ROOT))
        print("拼图 (每条右上角: 编号 第几行后 时间): " + "、".join(files))


if __name__ == "__main__":
    main()
