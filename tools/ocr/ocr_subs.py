#!/usr/bin/env python3
"""硬字幕 -> 台词表 CSV

用法:
    python ocr_subs.py ep01.mp4
    python ocr_subs.py ep01.mp4 --top 0.70 --bottom 1.0 --ep 1 --out ep01_ocr.csv
    python ocr_subs.py ep01.mp4 --peek 00:03:00      # 只导出一帧带识别框的预览图, 用来定 --top/--bottom

流程: 抽帧 -> 裁出字幕带 -> OCR -> 相邻重复合并 -> 写 CSV
"""
import argparse
import csv
import difflib
import re
import sys
from collections import Counter

import cv2
import numpy as np
from rapidocr_onnxruntime import RapidOCR

COLUMNS = ["话数", "序号", "层", "说话人", "中文", "英文", "图片", "音频", "起", "止", "字色"]


def ts(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def parse_ts(text: str) -> float:
    parts = [float(p) for p in text.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def crop_band(frame, top, bottom, scale):
    h = frame.shape[0]
    band = frame[int(h * top):int(h * bottom)]
    if scale != 1:
        band = cv2.resize(band, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return band


def read_text(engine, band, min_score):
    result, _ = engine(band)
    if not result:
        return "", []
    kept = [r for r in result if float(r[2]) >= min_score and r[1].strip()]
    # 先按行(上->下), 行内按左->右
    kept.sort(key=lambda r: (round(min(p[1] for p in r[0]) / 20), min(p[0] for p in r[0])))
    return " ".join(r[1].strip() for r in kept), kept


def text_color(band, kept, scale) -> str:
    """字幕文字的颜色名. 本片不同说话人用不同字色, 可据此批量填"说话人"."""
    if not kept:
        return ""
    small = cv2.resize(band, None, fx=1 / scale, fy=1 / scale, interpolation=cv2.INTER_AREA) if scale != 1 else band
    mask = np.zeros(small.shape[:2], np.uint8)
    for box, _, _ in kept:
        cv2.fillPoly(mask, [np.array([[p[0] / scale, p[1] / scale] for p in box], np.int32)], 1)
    px = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[mask == 1].astype(int)
    if len(px) == 0:
        return ""
    H, S, V = px[:, 0], px[:, 1], px[:, 2]
    colored = (S > 110) & (V > 150) & ~((H >= 80) & (H <= 118))   # 80-118 是对话框底色(青), 排除
    if colored.sum() < 12:
        return "白"
    h = int(np.median(H[colored]))
    for limit, name in ((10, "红"), (20, "橙"), (40, "黄"), (80, "绿"), (130, "蓝"), (160, "紫"), (181, "粉")):
        if h < limit:
            return name
    return ""


JUNK = re.compile(r"^[0OoQ.,·。]{3,}$")


def clean(text: str) -> str:
    """去掉对话框里原文打码残影被认成的 0000 之类, 以及句尾多出来的括号."""
    parts = [p for p in text.split(" ") if not (JUNK.match(p) and re.search(r"[0OoQ]", p))]
    return " ".join(parts).rstrip("}】]～~ ").strip()


def similar(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def peek(args, engine):
    cap = cv2.VideoCapture(args.video)
    cap.set(cv2.CAP_PROP_POS_MSEC, parse_ts(args.peek) * 1000)
    ok, frame = cap.read()
    if not ok:
        sys.exit("读不到这一帧, 换个时间点试试")
    h, w = frame.shape[:2]
    y0, y1 = int(h * args.top), int(h * args.bottom)
    band = crop_band(frame, args.top, args.bottom, args.scale)
    text, kept = read_text(engine, band, args.min_score)
    cv2.rectangle(frame, (0, y0), (w - 1, y1 - 1), (0, 255, 0), 2)
    for box, _, _ in kept:
        pts = np.array([[p[0] / args.scale, p[1] / args.scale + y0] for p in box], dtype=np.int32)
        cv2.polylines(frame, [pts], True, (0, 0, 255), 1)
    out = "peek.png"
    cv2.imwrite(out, frame)
    print(f"已存 {out}  (绿框=字幕带, 红框=认出的字)")
    print(f"认出的文字: {text!r}")


def run(args, engine):
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        sys.exit(f"打不开视频: {args.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step = max(1, round(fps / args.rate))

    segments = []          # [起, 止, Counter(文本), 采样数, Counter(字色)]
    cur = None
    prev_small, prev_text, prev_color = None, "", ""
    idx = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if idx % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            t = idx / fps
            band = crop_band(frame, args.top, args.bottom, args.scale)
            small = cv2.cvtColor(cv2.resize(band, (160, 48)), cv2.COLOR_BGR2GRAY).astype(np.int16)
            if prev_small is not None and np.abs(small - prev_small).mean() < args.same:
                text, color = prev_text, prev_color   # 画面没变, 不重复识别
            else:
                text, kept = read_text(engine, band, args.min_score)
                color = text_color(band, kept, args.scale)
            prev_small, prev_text, prev_color = small, text, color

            if text and cur and similar(text, cur[2].most_common(1)[0][0]) >= args.merge:
                cur[1] = t
                cur[2][text] += 1
                cur[3] += 1
                cur[4][color] += 1
            else:
                if cur:
                    segments.append(cur)
                cur = [t, t, Counter({text: 1}), 1, Counter({color: 1})] if text else None
            if idx % (step * 40) == 0:
                print(f"\r{ts(t)} / {ts(total / fps)}  已得 {len(segments)} 句", end="", file=sys.stderr)
        idx += 1
    if cur:
        segments.append(cur)
    print(file=sys.stderr)

    hold = 1.0 / args.rate
    rows = []
    for start, end, texts, n, colors in segments:
        if n < args.min_samples:
            continue                                  # 只闪过一下的, 多半是转场噪声
        text = clean(texts.most_common(1)[0][0])
        if not text:
            continue
        color = colors.most_common(1)[0][0]
        if rows and (text.startswith(rows[-1][4]) or rows[-1][4].startswith(text)):
            # 同一句逐步显示完整: 并成一行, 留长的那版
            rows[-1][4] = max(text, rows[-1][4], key=len)
            rows[-1][9] = ts(end + hold)
            continue
        rows.append([args.ep, len(rows) + 1, "", "", text, "", "", "",
                     ts(start), ts(end + hold), color])

    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLUMNS)
        w.writerows(rows)
    print(f"完成: {len(rows)} 句 -> {args.out}")


def main():
    p = argparse.ArgumentParser(description="硬字幕 OCR -> 台词表 CSV")
    p.add_argument("video")
    p.add_argument("--out", default=None, help="输出 CSV, 默认 <视频名>_ocr.csv")
    p.add_argument("--ep", default="1", help="话数这一列填什么")
    p.add_argument("--top", type=float, default=0.74, help="字幕带上沿, 占画面高度的比例")
    p.add_argument("--bottom", type=float, default=1.0, help="字幕带下沿")
    p.add_argument("--rate", type=float, default=4.0, help="每秒看几帧")
    p.add_argument("--scale", type=float, default=2.0, help="识别前放大倍数, 低清片源放大后更好认")
    p.add_argument("--min-score", type=float, default=0.5, help="低于这个置信度的字不要")
    p.add_argument("--merge", type=float, default=0.7, help="相邻两次结果相似度高于它就并成一句")
    p.add_argument("--same", type=float, default=2.0, help="字幕带像素平均差低于它视为画面没变")
    p.add_argument("--min-samples", type=int, default=2, help="至少连续出现几次才算一句")
    p.add_argument("--peek", default=None, help="只看某个时间点, 如 00:03:00")
    args = p.parse_args()
    if args.out is None:
        args.out = args.video.rsplit(".", 1)[0] + "_ocr.csv"

    engine = RapidOCR()
    if args.peek:
        peek(args, engine)
    else:
        run(args, engine)


if __name__ == "__main__":
    main()
