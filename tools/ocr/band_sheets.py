#!/usr/bin/env python3
"""校对用: 把台词表每一句在原片里的字幕带截下来, 拼成图

用法:
    python3 tools/ocr/band_sheets.py 1        # script/ep01.csv -> raw/ocr/_sheets/ep01_s01.jpg, s02 ...

八句一张, 每条左边标着表里的序号. 校对时拿图里的字和表里的"中文"一句句对
(标准见 docs/字幕校对标准.md). 拼图只是临时的, 不进版本控制, 对完可以删.
"""
import csv
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BAND_TOP = 0.72        # 字幕带上沿, 占画面高度的比例
PER_SHEET = 8


def ep_name(x):
    """话的编号 -> 文件名前缀: 3 -> ep03, 4.1 -> ep04.1"""
    a, _, b = str(x).partition(".")
    return f"ep{int(a):02d}" + (f".{b}" if b else "")


def parse_ts(text):
    h, m, s = text.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    ep = f"ep{int(sys.argv[1]):02d}"
    outdir = os.path.join(ROOT, "raw", "ocr", "_sheets")
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(ROOT, "script", ep + ".csv"), encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["原话"] and r["起"] and r["类型"] != "画面"]

    videos, strips = {}, []
    for r in rows:
        src = r["原话"]
        if src not in videos:
            videos[src] = cv2.VideoCapture(os.path.join(ROOT, "raw", "video", f"{ep_name(src)}.mp4"))
        start, end = parse_ts(r["起"]), parse_ts(r["止"])
        videos[src].set(cv2.CAP_PROP_POS_MSEC, (start + (end - start) * 0.6) * 1000)   # 取靠后一点, 避开淡入
        ok, frame = videos[src].read()
        if not ok:
            print(f"序号 {r['序号']}: 读不到帧", file=sys.stderr)
            continue
        band = frame[int(frame.shape[0] * BAND_TOP):]
        band = cv2.resize(band, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC)
        label = np.full((band.shape[0], 60, 3), 255, np.uint8)
        cv2.putText(label, r["序号"], (4, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 200), 2)
        strips.append(np.hstack([label, band]))

    width = max(s.shape[1] for s in strips)
    strips = [cv2.copyMakeBorder(s, 0, 2, 0, width - s.shape[1], cv2.BORDER_CONSTANT, value=(0, 0, 255)) for s in strips]
    sheets = 0
    for k in range(0, len(strips), PER_SHEET):
        sheets += 1
        cv2.imwrite(os.path.join(outdir, f"{ep}_s{sheets:02d}.jpg"), np.vstack(strips[k:k + PER_SHEET]),
                    [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(f"{ep}: {len(strips)} 句 -> {sheets} 张, 在 {os.path.relpath(outdir, ROOT)}/")


if __name__ == "__main__":
    main()
