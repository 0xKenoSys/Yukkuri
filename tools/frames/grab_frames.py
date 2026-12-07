#!/usr/bin/env python3
"""按台词表的时间点截图, 并把文件名写回"图片"列

用法:
    python3 tools/frames/grab_frames.py 2 41-43,54-59,68-237      # 第 2 话, OCR 表里这几段序号
    python3 tools/frames/grab_frames.py 3 29-194 --dry             # 只截图, 不写回表
    python3 tools/frames/grab_frames.py 3 --at 00:09:11 --name ep03_0166a
                                                                    # 不按表, 只在这个时间点截一张

按表截: 读 raw/ocr/epXX_ocr.csv, 每句取字幕显示区间的中点截一帧; 与上一张相比, 字幕带以上的
画面没变, 就共用上一张. 图片存到 frames/epXX/epXX_序号.webp (序号 = 用到这张图的第一句),
文件名写回 OCR 表的"图片"列.

--at: 给原片里没有字幕的画面用 (OCR 认不到字, 表里就没有这一行). 截出来之后, 在台词表里
插一行, "类型"填"画面", "图片"填这个文件名.
"""
import argparse
import csv
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def ep_name(x):
    """话的编号 -> 文件名前缀: 3 -> ep03, 4.1 -> ep04.1 (一话分成几个 P 时用 话.P)"""
    a, _, b = str(x).partition(".")
    return f"ep{int(a):02d}" + (f".{b}" if b else "")


def parse_ts(text):
    h, m, s = text.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def parse_ranges(text):
    wanted = set()
    for part in text.split(","):
        a, _, b = part.strip().partition("-")
        wanted.update(range(int(a), int(b or a) + 1))
    return wanted


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ep", help="第几话; 一话分成几个 P 的写 话.P, 如 4.1")
    p.add_argument("ranges", nargs="?", help="序号范围, 如 41-43,54-59,68-237")
    p.add_argument("--at", help="只在这个时间点截一张, 写成 时:分:秒, 如 00:09:11")
    p.add_argument("--name", help="配合 --at: 存成的文件名, 不带扩展名, 如 ep03_0166a")
    p.add_argument("--band-top", type=float, default=0.74, help="字幕带上沿; 比较画面时只看它以上的部分")
    p.add_argument("--threshold", type=float, default=4.0, help="平均像素差低于此值视为同一画面")
    p.add_argument("--quality", type=int, default=80)
    p.add_argument("--dry", action="store_true", help="只截图, 不写回表")
    args = p.parse_args()

    ep = ep_name(args.ep)
    table = os.path.join(ROOT, "raw", "ocr", f"{ep}_ocr.csv")
    video = os.path.join(ROOT, "raw", "video", f"{ep}.mp4")
    outdir = os.path.join(ROOT, "frames", ep)
    os.makedirs(outdir, exist_ok=True)

    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        sys.exit(f"打不开 {video}")

    if args.at:
        if not args.name:
            sys.exit("--at 要和 --name 一起用")
        cap.set(cv2.CAP_PROP_POS_MSEC, parse_ts(args.at) * 1000)
        ok, frame = cap.read()
        if not ok:
            sys.exit(f"读不到帧: {args.at}")
        out = os.path.join(outdir, args.name + ".webp")
        cv2.imwrite(out, frame, [cv2.IMWRITE_WEBP_QUALITY, args.quality])
        print(f"已截: {os.path.relpath(out, ROOT)}")
        return
    if not args.ranges:
        sys.exit("要么给序号范围, 要么用 --at")

    with open(table, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)
    wanted = parse_ranges(args.ranges)

    last_gray, last_name, last_no = None, None, None
    made = reused = 0
    for row in rows:
        no = int(row["序号"])
        if no not in wanted:
            continue
        mid = (parse_ts(row["起"]) + parse_ts(row["止"])) / 2
        cap.set(cv2.CAP_PROP_POS_MSEC, mid * 1000)
        ok, frame = cap.read()
        if not ok:
            print(f"  序号 {no}: 读不到帧 ({mid:.2f}s)", file=sys.stderr)
            continue
        h = frame.shape[0]
        gray = cv2.cvtColor(frame[: int(h * args.band_top)], cv2.COLOR_BGR2GRAY).astype(np.int16)
        same = (
            last_gray is not None
            and last_no == no - 1
            and float(np.abs(gray - last_gray).mean()) < args.threshold
        )
        if same:
            reused += 1
        else:
            last_name = f"{ep}_{no:04d}.webp"
            cv2.imwrite(os.path.join(outdir, last_name), frame, [cv2.IMWRITE_WEBP_QUALITY, args.quality])
            last_gray = gray
            made += 1
        last_no = no
        row["图片"] = last_name

    cap.release()
    print(f"{ep}: 选中 {made + reused} 句, 新截 {made} 张, 共用 {reused} 句")

    if not args.dry:
        with open(table, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(f"已写回 {os.path.relpath(table, ROOT)}")


if __name__ == "__main__":
    main()
