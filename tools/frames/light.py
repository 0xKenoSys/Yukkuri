#!/usr/bin/env python3
"""原片的一段里, 画面一帧一帧有多亮、在哪慢慢变、哪一帧最亮

用法:
    python3 tools/frames/light.py p11 12:52 12:57
        第 11 话这五秒: 在哪换了镜头; 每个镜头里最亮的一帧、变得最多的一帧、最后一帧各在什么时间;
        慢慢在变的几段 (淡入、淡出、人影浮出来) 各从哪到哪, 连同照它做连续帧时"帧"一格可以怎么填.
    python3 tools/frames/light.py p11 12:52 12:57 --list
        另外一帧一行列出来: 时间, 亮度, 离这个镜头头一帧多远.

给谁用: 补"画面"行要挑时间 —— 淡入的场景要截在淡入完了之后 (《字幕校对标准》第十节第 18 条), 暗处浮出来的人影要截最清楚的那一帧,
切黑之前的动作要截最后一帧亮的; 做连续帧要知道淡入从哪到哪. cuts.py 说的是"在哪变了", 这里说的是"变成了多亮".

几个词:
    亮度          字幕带以上的画面, 整幅的平均 (0 黑, 255 白).
    离头一帧多远  这一帧和它这个镜头头一帧的差, 整幅平均. 从黑里淡入的, 它就是亮度; 人影在不变的场景上浮出来又隐去的,
                  亮度几乎不变, 它却先升后降, 最高的那一帧就是人影最清楚的时候.
    换镜头        相邻两帧整幅平均差出 CUT. 只在给的这一段里量, 两头不往外看; 一个镜头各算各的, 不拿前一个镜头的帧来比
                  (切黑的那一下不是"变暗").
    慢慢在变      连着 RAMP 帧以上, "离头一帧多远"一直往一个方向走 (中间可以停一两帧: 有的动画不是每一帧都更新), 前后差出 CHANGE.
建议的"帧": 一段最多取 30 帧上下, 所以隔几帧取一帧; 间隔和每帧停的时间都按原片的帧率凑整 (每秒 24 帧: 42、83、125 ...), 照原速放.
只是个起点, 停多久、取不取这么多帧照样由人定, 定了把理由写进表的"备注".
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
import shake

RAMP = 4          # 连着这么多帧以上一直往一个方向变, 才算一段"慢慢在变"
PAUSE = 2         # 当中停着不变的帧不超过这么几帧, 不算断了
TINY = 0.15       # 相邻两帧"离头一帧多远"差不到这个数, 算没变 (压缩的噪点)
CHANGE = 3.0      # 一段的头尾差出这么多才列
ABOUT = 30        # 建议的连续帧一段取多少帧上下


def levels(pictures):
    """各帧的亮度."""
    return [float(p.mean()) for p in pictures]


def away(pictures):
    """各帧离头一帧多远."""
    return [float(np.abs(p - pictures[0]).mean()) for p in pictures]


def ramps(far):
    """"离头一帧多远"的一串数里, 一直往一个方向走的几段 -> [(头一帧, 末一帧), ...], 序号从 0 数."""
    found, first, last, sign, still = [], None, None, 0, 0
    for k in range(1, len(far)):
        step = far[k] - far[k - 1]
        now = 0 if abs(step) < TINY else (1 if step > 0 else -1)
        if first is not None and (now == -sign or (now == 0 and still >= PAUSE)):
            found.append((first, last))
            first = None
        if now and first is None:
            first, sign = k - 1, now
        if now:
            last, still = k, 0
        else:
            still += 1
    if first is not None:
        found.append((first, last))
    return [(a, b) for a, b in found if b - a + 1 >= RAMP and abs(far[b] - far[a]) >= CHANGE]


def run_cell(count, fps):
    """一段 count 帧的变化做成连续帧, "帧"一格可以怎么填: 隔几帧取一帧, 一共取 ABOUT 帧上下, 照原速放."""
    jump = max(1, round(count / ABOUT))
    ms = round(jump * 1000 / fps)
    return f"{(count - 1) // jump + 1}/{ms}/{ms}"


def main():
    p = argparse.ArgumentParser(description="原片的一段里, 画面一帧一帧有多亮、在哪慢慢变. 见文件开头.")
    p.add_argument("part", help="哪一话, 如 p11")
    p.add_argument("start", help="从哪, 写成 时:分:秒, 如 00:12:52")
    p.add_argument("end", help="到哪")
    p.add_argument("--list", action="store_true", help="一帧一行列出来")
    args = p.parse_args()

    part = common.part_name(args.part)
    cap = grab_frames.open_video(part)
    fps = cap.get(cv2.CAP_PROP_FPS)
    first, last = round(common.parse_ts(args.start) * fps), round(common.parse_ts(args.end) * fps)
    if last <= first:
        sys.exit("止要晚于起")
    pictures = [grab_frames.picture(f) for f in cuts.read(cap, first, last - first + 1)]
    at = lambda k: common.fmt_ts((first + k) / fps)
    shots = shake.pieces(pictures)
    print(f"{part} {args.start} - {args.end} (每秒 {fps:g} 帧, 共 {len(pictures)} 帧): {len(shots)} 个镜头")
    for a, b in shots:
        shot = pictures[a:b + 1]
        light, far = levels(shot), away(shot)
        print(f"  镜头 {at(a)} - {at(b)}  {b - a + 1} 帧  亮度 {light[0]:.0f} -> {light[-1]:.0f}")
        print(f"      最亮的一帧 {at(a + int(np.argmax(light)))} (亮度 {max(light):.0f});  "
              f"变得最多的一帧 {at(a + int(np.argmax(far)))} (离头一帧 {max(far):.1f});  最后一帧 {at(b)}")
        for c, d in ramps(far):
            print(f"      慢慢在变 {at(a + c)} - {at(a + d)}  {d - c + 1} 帧  亮度 {light[c]:.0f} -> {light[d]:.0f}, "
                  f"离头一帧 {far[c]:.1f} -> {far[d]:.1f};  做连续帧可填 {run_cell(d - c + 1, fps)}")
        if args.list:
            for k in range(len(shot)):
                print(f"        {at(a + k)}  亮度 {light[k]:6.1f}  离头一帧 {far[k]:6.1f}")


if __name__ == "__main__":
    main()
