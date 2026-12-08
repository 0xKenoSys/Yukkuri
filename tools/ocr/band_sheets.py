#!/usr/bin/env python3
"""校对用: 把台词表每一句在原片里的字幕带截下来, 拼成图

用法:
    python3 tools/ocr/band_sheets.py 1        # script/ep01.csv -> raw/ocr/_sheets/ep01_s01.jpg, s02 ...

八句一张, 每条左边标着这一句在表里的行号 (表头是第 1 行). 校对时拿图里的字和表里的"中文"一句句对
(标准见 docs/字幕校对标准.md). 拼图只是临时的, 不进版本控制, 对完可以删.
"""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common

BAND = common.BAND_TOP - 0.02      # 比字幕带上沿再往上多露一点, 免得切掉字的顶
PER_SHEET = 8


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    ep = common.ep_name(sys.argv[1])
    outdir = common.path("raw", "ocr", "_sheets")
    os.makedirs(outdir, exist_ok=True)
    _, rows = common.read_table(common.script_path(ep))
    common.number_lines(rows)                    # 拼图左边标的数是这一行在表里的行号 (表头是第 1 行)
    rows = [r for r in rows if r["原话"] and r["起"] and r["类型"] != "画面"]

    videos, strips = {}, []
    for r in rows:
        part = r["原话"]
        if part not in videos:
            videos[part] = cv2.VideoCapture(common.video_path(part))
        start, end = common.parse_ts(r["起"]), common.parse_ts(r["止"])
        videos[part].set(cv2.CAP_PROP_POS_MSEC, (start + (end - start) * 0.6) * 1000)   # 取靠后一点, 避开淡入
        ok, frame = videos[part].read()
        if not ok:
            print(f"第 {r['行']} 行: 读不到帧", file=sys.stderr)
            continue
        band = frame[int(frame.shape[0] * BAND):]
        band = cv2.resize(band, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC)
        label = np.full((band.shape[0], 60, 3), 255, np.uint8)
        cv2.putText(label, r["行"], (4, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 200), 2)
        strips.append(np.hstack([label, band]))

    width = max(s.shape[1] for s in strips)
    strips = [cv2.copyMakeBorder(s, 0, 2, 0, width - s.shape[1], cv2.BORDER_CONSTANT, value=(0, 0, 255)) for s in strips]
    sheets = 0
    for k in range(0, len(strips), PER_SHEET):
        sheets += 1
        cv2.imwrite(os.path.join(outdir, f"{ep}_s{sheets:02d}.jpg"), np.vstack(strips[k:k + PER_SHEET]),
                    [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(f"{ep}: {len(strips)} 句 -> {sheets} 张, 在 {os.path.relpath(outdir, common.ROOT)}/")


if __name__ == "__main__":
    main()
