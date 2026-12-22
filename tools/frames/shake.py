#!/usr/bin/env python3
"""台词表里哪几句的画面在原片里一直在抖 (该用动图的候选)

用法:
    python3 tools/frames/shake.py 11
        第 11 集: 每一句回原片把它那一段的帧一帧一帧比过去, 画面一直在原地抖的列出来, 连同建议改成的动图名字.
        另列一直在动、却不回原位的 (镜头在摇、东西在掉): 那是连续帧的事.
    python3 tools/frames/shake.py 11 --rows 250-300
        只看第 250 到 300 行 (行号 = 文件里第几行, 表头是第 1 行).

给谁用: 动图 (docs/开发手册.md「画面里有一处一直在抖」) 要先知道哪几句在抖. 一句句对着原片看太慢, 这里先量一遍.
只列不改: 抖不抖是量出来的, 要不要做成动图由作者定 (同一个画面, 有的句子要抖, 有的不要). 要的, 把那一行的"图片"改成
打印出来的名字, 跑 grab_frames.py --fill. 作者说了不要的, 在那一行的"备注"里记一句: 下回它仍会列出来, 备注跟在后面.

怎么量 (数是 2026-12 在第四、五、七、十一集的 30 张动图和它们前后的句子上量的):
    取哪些帧    只取这一句自己的"起"到"止"之间的, 两头各再让开 EDGE 帧 (表里的起止是隔几帧采一次样记下的, 两头的一两帧
                可能还是上一个镜头). 一句话太长的只看正中前后的 LONGEST 帧 (动图是从正中那一帧起取的).
    换了镜头    相邻两帧整幅平均差出 CUT 的地方是换了镜头. 在那里断开, 一段一段各量各的, 不把换镜头的那一下算成抖.
    在抖        一段里相邻两帧"差得最大的那一小块" (grab_frames.most_changed) 过了 MOVE 的占 OFTEN 以上 (几乎每一帧都在动),
                这个差的中位数过了 HARD (动得不小), 而且没有越动越远 (下一条). 量到的动图: 每一帧都在动, 中位数 27 到 150.
    不回原位    各帧和头一帧的差 (整幅平均) 的中位数, 是相邻两帧的差的 DRIFT 倍以上: 画面在往一个方向走 (摇镜头、东西在掉),
                不是原地抖. 量到的: 原地抖的 0.2 到 1.7 倍, 往一个方向走的 7 倍以上.
    建议取几帧  动图从这一行"起""止"的正中那一帧起连着取 (loop.py). 从那一帧到这一段抖完还有 8 帧以上的, 建议默认的 8 帧
                (名字加 _loop); 不够的建议够得着的最大的双数 (_loop4、_loop6). 正中不在抖的那一段里的, 说一声: 要先把这一行拆开.
认不出的: 晃得很慢很轻的整个场景 (第七集三嶋那间房, 相邻两帧只差 5 上下), 这里量不出来, 要看原片.
"""
import argparse
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common
import cuts
import gaps
import grab_frames
import loop

EDGE = 2          # 一句的两头各让开这么几帧
LONGEST = 72      # 一句最多看这么多帧 (每秒 24 帧的片子是 3 秒)
SHORTEST = 6      # 一段不到这么几帧的不量
CUT = 40.0        # 相邻两帧整幅平均差出这个数, 是换了镜头 (和 check_frames.CUT 是同一个数, 出处见那边)
MOVE = gaps.MOVE  # 相邻两帧差得最大的那一小块过了这个数, 算这一帧动了
OFTEN = 0.8       # 动了的帧占到这么多 ...
HARD = 20.0       # ... 而且差的中位数过了这个数, 才算一直在动
DRIFT = 2.5       # 和头一帧的差是相邻两帧的差的这么多倍以上, 是往一个方向走, 不是原地抖

SHAKES, MOVES = "在抖", "在动, 不回原位"


def pieces(pictures, cut=CUT):
    """一串画面 (grab_frames.picture 给的) 在换镜头的地方断开 -> [(头一帧, 末一帧), ...], 序号从 0 数."""
    starts = [0] + [k for k in range(1, len(pictures)) if float(np.abs(pictures[k] - pictures[k - 1]).mean()) >= cut]
    return [(a, b - 1) for a, b in zip(starts, starts[1:] + [len(pictures)])]


def judge(pictures):
    """同一个镜头里的一串画面 -> (是哪一种, 动了的帧占多少, 差的中位数). 哪一种: SHAKES / MOVES / None (没在动).
    不到 SHORTEST 帧的不量, 算没在动."""
    if len(pictures) < SHORTEST:
        return None, 0.0, 0.0
    steps = [grab_frames.most_changed(b, a) for a, b in zip(pictures, pictures[1:])]
    often, hard = float(np.mean([s >= MOVE for s in steps])), float(np.median(steps))
    if often < OFTEN or hard < HARD:
        return None, often, hard
    step = float(np.median([np.abs(b - a).mean() for a, b in zip(pictures, pictures[1:])]))
    away = float(np.median([np.abs(p - pictures[0]).mean() for p in pictures[1:]]))
    return (MOVES if away >= DRIFT * step else SHAKES), often, hard


def frames_to_take(room):
    """从取帧的起点到抖完还有 room 帧 -> 建议取几帧: 够 8 帧就取默认的 8 帧, 不够取够得着的最大的双数; 两帧都不够是 0."""
    return loop.FRAMES if room >= loop.FRAMES else room - room % 2


def loop_name(name, count):
    """一张图改成取 count 帧的动图该叫什么: p11_0197a.webp, 8 -> p11_0197a_loop.webp;  6 -> p11_0197a_loop6.webp"""
    return f"{name[:-len('.webp')]}_loop{'' if count == loop.FRAMES else count}.webp"


def span(row, fps):
    """这一行在原片里取哪几帧来量 -> (头一帧, 帧数): "起"到"止", 两头各让开 EDGE 帧; 太长的只取正中前后的 LONGEST 帧."""
    first = round(common.parse_ts(row["起"]) * fps) + EDGE
    last = round(common.parse_ts(row["止"]) * fps) - EDGE
    if last - first + 1 > LONGEST:
        first = max(first, round(common.midpoint(row) * fps) - LONGEST // 2)
        last = first + LONGEST - 1
    return first, max(0, last - first + 1)


def look(ep, wanted=None):
    """一集里各句抖不抖 -> [(行, 是哪一种, 动了的占多少, 差的中位数, 建议的名字或者一句话), ...], 只列在抖、在动的; 另给已是动图的有几行.
    wanted: 只看这些行号, None 是不限. 不看的: 不演的 (台词留空)、没填出处的、"起""止"一样的 (只记了一帧)、连续帧、字卡."""
    _, rows = common.read_table(common.script_path(ep))
    caps, found, already = {}, [], 0
    for row in common.number_lines(rows):
        if wanted is not None and int(row["行"]) not in wanted:
            continue
        if common.is_loop(row.get("图片") or ""):
            already += 1
            continue
        if (row.get("类型") or "") in ("", "续") and not (row.get("中文") or "").strip():
            continue
        if not (row.get("图片") and row.get("原话") and row.get("起")) or row["起"] == row.get("止") or (row.get("帧") or "").strip():
            continue
        cap = caps.setdefault(row["原话"], grab_frames.open_video(row["原话"]))
        fps = cap.get(cv2.CAP_PROP_FPS)
        first, count = span(row, fps)
        pictures = [grab_frames.picture(f) for f in cuts.read(cap, first, count)]
        middle = round(common.midpoint(row) * fps) - first          # 动图从这一帧起取
        for a, b in pieces(pictures):
            kind, often, hard = judge(pictures[a:b + 1])
            if kind == MOVES:
                found.append((row, kind, often, hard, "做连续帧, 或者不管"))
            elif kind == SHAKES:
                take = frames_to_take(b - middle + 1) if a <= middle <= b else 0
                found.append((row, kind, often, hard, loop_name(row["图片"], take) if take else
                              f"抖的是 {common.fmt_ts((first + a) / fps)} - {common.fmt_ts((first + b + 1) / fps)}, "
                              f"这一行起止的正中不在里面 (或者离抖完不到两帧): 先把这一行拆开"))
    return found, already


def main():
    p = argparse.ArgumentParser(description="台词表里哪几句的画面在原片里一直在抖. 见文件开头.")
    p.add_argument("ep", help="第几集, 如 11")
    p.add_argument("--rows", help="只看这几行, 如 250-300 或 12,40-44")
    args = p.parse_args()
    ep = common.ep_name(args.ep)
    found, already = look(ep, grab_frames.parse_ranges(args.rows) if args.rows else None)
    shaking = [f for f in found if f[1] == SHAKES]
    print(f"{ep}: 已是动图的 {already} 行; 另有 {len(shaking)} 行在抖, {len(found) - len(shaking)} 行在动却不回原位")
    for row, kind, often, hard, advice in found:
        print(f'  第 {row["行"]} 行  {kind} (动了的帧 {often:.0%}, 每帧差 {hard:.0f})  {row["图片"]} -> {advice}')
        print(f'      {row.get("中文") or "(" + (row.get("类型") or "") + ")"}'
              + (f'    备注: {row["备注"]}' if (row.get("备注") or "").strip() else ""))


if __name__ == "__main__":
    main()
