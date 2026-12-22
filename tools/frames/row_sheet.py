#!/usr/bin/env python3
"""校对用: 把台词表里各行用的图拼成图, 一眼看一片

用法:
    python3 tools/frames/row_sheet.py 5                  第 5 集有图的行, 二十行一张 -> raw/ocr/_sheets/ep05_r01.jpg, r02 ...
    python3 tools/frames/row_sheet.py 5 --rows 150-170   只要第 150 到 170 行 (行号 = 文件里第几行, 表头是第 1 行)
    python3 tools/frames/row_sheet.py 5 --hand           只要手工补的行 (图片名带字母的), 连同各自前后的一行

每格上面一条字: 行号, 图片名 (去掉话的名字和扩展名), 停多少毫秒 (没填的不写), 末了一个记号:
    S 画面    F 整帧    C 续    xN 连续帧 (N 帧, 格子里是第一帧)    L 动图 (格子里是第一帧)
图上写不了中文, 所以用记号. 台词在图里的字幕带上, 是原片的字, 不是表里的"中文": 对字用 band_sheets.py.
图是 frames/ 里现成的, 不回原片取 —— 它和原片对不对得上, 是 check_frames.py --check 的事.
用处: 补完行看一遍顺序和画面对不对; 几句共用一张图的地方看得出来 (挨着的几格一模一样).
拼图只是临时的, 不进版本控制, 看完可以删.
"""
import argparse
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common
import grab_frames

ACROSS, DOWN = 5, 4           # 一张拼图横着几格、竖着几格
WIDTH = 320                   # 每格多宽 (像素)
MARKS = {"画面": "S", "整帧": "F", "续": "C"}


def pick(rows, wanted=None, hand=False):
    """挑出要拼的行 (都记着"行"). wanted: 行号的集合, None 是不限. hand: 只要手工补的, 连同前后各一行."""
    rows = [row for row in common.number_lines(rows) if row.get("图片")]
    if wanted is not None:
        rows = [row for row in rows if int(row["行"]) in wanted]
    if hand:
        mine = [k for k, row in enumerate(rows)
                if (m := common.FRAME.fullmatch(row["图片"])) and m.group(3)]
        keep = {j for k in mine for j in (k - 1, k, k + 1)}
        rows = [row for k, row in enumerate(rows) if k in keep]
    return rows


def label(row):
    """一格上面那条字: 行号, 图片名, 时长, 记号"""
    m = common.FRAME.fullmatch(row["图片"])
    name = row["图片"][len(m.group(1)) + 1:-len(".webp")] if m else row["图片"]
    run = common.RUN.fullmatch((row.get("帧") or "").strip())
    marks = [MARKS.get(row.get("类型") or "", ""), f"x{run.group(1)}" if run else "", "L" if common.is_loop(row["图片"]) else ""]
    return "  ".join(filter(None, [row["行"], name, (row.get("时长") or "").strip(), "".join(marks)]))


def image(name):
    """frames/ 里的一张图; 动图取第一帧. 没有或者读不了返回 None."""
    file = common.frame_path(name)
    if not os.path.exists(file):
        return None
    if common.is_loop(name):
        import loop
        frames = loop.decode(file)
        return frames[0] if frames else None
    return cv2.imread(file)


def cell(row):
    picture = image(row["图片"])
    if picture is None:
        picture = np.full((WIDTH * 9 // 16, WIDTH, 3), 90, np.uint8)
        cv2.putText(picture, "no image", (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    else:
        picture = cv2.resize(picture, (WIDTH, WIDTH * 9 // 16), interpolation=cv2.INTER_AREA)
    strip = np.full((22, WIDTH, 3), 255, np.uint8)
    cv2.putText(strip, label(row), (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 200), 1, cv2.LINE_AA)
    return np.vstack([strip, picture])


def make(ep, wanted=None, hand=False):
    """拼图存进 raw/ocr/_sheets/, 返回存下的文件."""
    _, rows = common.read_table(common.script_path(ep))
    cells = [cell(row) for row in pick(rows, wanted, hand)]
    outdir = common.path("raw", "ocr", "_sheets")
    os.makedirs(outdir, exist_ok=True)
    files = []
    for k in range(0, len(cells), ACROSS * DOWN):
        page = cells[k:k + ACROSS * DOWN]
        page += [np.full_like(page[0], 255)] * (-len(page) % ACROSS)
        file = os.path.join(outdir, f"{ep}_r{len(files) + 1:02d}.jpg")
        cv2.imwrite(file, np.vstack([np.hstack(page[j:j + ACROSS]) for j in range(0, len(page), ACROSS)]),
                    [cv2.IMWRITE_JPEG_QUALITY, 85])
        files.append(file)
    return files


def main():
    p = argparse.ArgumentParser(description="把台词表里各行用的图拼成图. 见文件开头.")
    p.add_argument("ep", help="第几集, 如 5")
    p.add_argument("--rows", help="只要这几行, 如 150-170 或 12,40-44")
    p.add_argument("--hand", action="store_true", help="只要手工补的行, 连同前后各一行")
    args = p.parse_args()
    ep = common.ep_name(args.ep)
    files = make(ep, grab_frames.parse_ranges(args.rows) if args.rows else None, args.hand)
    print(f"{ep}: {len(files)} 张, 在 raw/ocr/_sheets/" if files else f"{ep}: 没有挑中的行")


if __name__ == "__main__":
    main()
