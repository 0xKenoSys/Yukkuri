#!/usr/bin/env python3
"""截图: 往 frames/ 里写图的三种用法

    python3 tools/frames/grab_frames.py p04-1 75-131,137-217
        按 OCR 表截: 第 4 话 P1, 表里这几段序号. 文件名写回 OCR 表的"图片"列.
    python3 tools/frames/grab_frames.py p03 --at 00:09:11 --name p03_0166a
        不按表, 只在这个时间点截一张. 给原片里没有字幕的画面用 (OCR 认不到字, 表里就没有这一行).
    python3 tools/frames/grab_frames.py --fill 2
        第 2 集的台词表里用到、frames/ 里却没有的图, 照表补截回来.
拿现有的图和表里记的出处比的那几样 (--check、--where、--unshare) 在 check_frames.py.
比两帧是不是同一画面的尺 (picture、most_changed、LIMIT) 和取帧的几个小函数也在这里, 别的脚本从这里借.

按 OCR 表截: 每句取字幕显示区间的中点截一帧; 与上一张相比, 字幕带以上的画面没变, 就共用上一张.
"没变"要过两关: 整幅平均差得少 (--threshold), 差得最大的那一小块也差得少 (--block). 只过头一关的话,
人物只动了眼和嘴的会被当成没变 (check_frames.py --unshare 就是回头找这种的).
图片存到 frames/<话>/<话>_<序号>.webp (序号 = 用到这张图的第一句).

--at: 截出来之后, 在台词表里插一行, "图片"填这个文件名, "原话"填这一话, "起""止"填这个画面在原片里的
起止时间 (没有台词的画面, "类型"填"画面"). 文件名的惯例: 前一句的图片名后面加一个字母, 如 p03_0166a.
只取一个时间点的一帧 (动作当中的一瞬) 时, "起""止"都填 --at 用的那个时间.

--fill: frames/ 不进版本控制, 丢了或者换了电脑, 靠它从台词表重建. 每张图回到它的出处去截:
    文件名里的序号在 OCR 表里查得到 (p04-1_0075)   -> 那一句的中点, 和当初按表截的是同一帧
    查不到 (手工补的, 如 p04-1_0122a)              -> 台词表里第一个用它的那一行的"原话"和"起""止"的中点
所以手工补的行, "原话""起""止"三格不能空, 它们就是这张图的出处.

动图 (名字末尾带 _loop, 如 p06_0023_loop.webp): 画面里有一处一直在抖的镜头用. 不用另外截: 在台词表里把
"图片"改成带 _loop 的名字, 跑 --fill, 它从这张图的出处那一帧起连着取几帧, 存成一张自己循环的图.
出处的规矩同上; check_frames.py --check 也照着比. 细节见同一个文件夹里的 loop.py.

连续帧 (台词表里填了"帧"的行): 一行管着一个动作的几十帧. --fill 和 check_frames.py --check 都先把它展开 (common.unfold),
每一帧的文件名是第一帧的名字后面编号 (p06_0126a.webp, p06_0126a_02.webp, ...), 时间从"起"按"帧"里写的间隔往后推.
各话帧率不一样 (p01-p06 每秒 20 帧, p07 起 24 帧), 间隔要合整数帧: 20 帧的填 50 的倍数, 24 帧的填 42、83、125、167、208 ...
合整数帧的, 各帧按帧号取, 不会越推越偏; 合不成的 (24 帧的片子里填了 200), check_frames.py --check 会报.
"""
import argparse
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common
import loop


BLOCK = 16        # 比两幅画面时切成这么大的方块 (像素)
LIMIT = 18.0      # 差得最大的那一块比这个少, 才当作同一画面 (--block 的默认值). 是量出来的: 前五集里共用着图的 175 句,
                  # 各自那一帧和共用的图比 —— 画面没变的 14 以下 (压缩的噪点; 背景花的高一些); 旁白头像张嘴闭嘴 10 到 27;
                  # 人物多了一滴汗、张开了嘴、淡入还没完 20 到 24; 换了表情、多了少了一个人 40 以上.
                  # 定在 18: 小的表情变化不漏. 代价是头像张嘴闭嘴偶尔也算成"变了", 那几句各用各的图, 不碍事.
_fps = {}         # 原片的路径 -> 每秒几帧; 问过一次就记着


def fps_of(part):
    """这一话每秒几帧. 原片不在这台机器上, 返回 None."""
    file = common.video_path(part)
    if file not in _fps:
        fps = None
        if os.path.exists(file):
            cap = cv2.VideoCapture(file)
            fps = cap.get(cv2.CAP_PROP_FPS) or None
            cap.release()
        _fps[file] = fps
    return _fps[file]


def picture(frame, band_top=common.BAND_TOP):
    """一帧里字幕带以上的那一块, 转成灰度. 比两帧是不是同一画面, 只比这一块."""
    return cv2.cvtColor(frame[: int(frame.shape[0] * band_top)], cv2.COLOR_BGR2GRAY).astype(np.int16)


def most_changed(a, b):
    """两幅画面 (picture 给的) 里差得最大的那一小块差多少 (那一块里平均每个像素).
    整幅平均看不出小处的变化: 人物只动了眼和嘴, 摊到整幅上不到 1, 最大的那一块却差出几十. 多少算"变了"见 LIMIT."""
    diff = np.abs(a - b).astype(np.float32)
    rows, cols = diff.shape[0] // BLOCK, diff.shape[1] // BLOCK
    if not rows or not cols:
        return float(diff.mean())
    return float(diff[: rows * BLOCK, : cols * BLOCK].reshape(rows, BLOCK, cols, BLOCK).mean(axis=(1, 3)).max())


def recompress(frame, quality):
    """照存图的压法压一遍再解开. 刚从原片取出来的帧要和 frames/ 里现成的图比, 先过这一道, 免得把压缩的噪点算成差别."""
    _, data = cv2.imencode(".webp", frame, [cv2.IMWRITE_WEBP_QUALITY, quality])
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def parse_ranges(text):
    """"41-43,54" -> {41, 42, 43, 54}"""
    wanted = set()
    for piece in text.split(","):
        first, _, last = piece.strip().partition("-")
        wanted.update(range(int(first), int(last or first) + 1))
    return wanted


def open_video(part):
    cap = cv2.VideoCapture(common.video_path(part))
    if not cap.isOpened():
        sys.exit(f"打不开 {os.path.relpath(common.video_path(part), common.ROOT)}")
    return cap


def read_frame(cap, seconds):
    """取这个时间点的一帧; 读不到返回 None."""
    cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
    ok, frame = cap.read()
    return frame if ok else None


def take_one(cap):
    """从 cap 现在停的位置取一帧; 读不到返回 None. (动图那边对应的是 loop.take, 连着取几帧)"""
    ok, frame = cap.read()
    return frame if ok else None


def save(frame, name, quality):
    file = common.frame_path(name)
    os.makedirs(os.path.dirname(file), exist_ok=True)
    cv2.imwrite(file, frame, [cv2.IMWRITE_WEBP_QUALITY, quality])
    return file


def grab_one(part, at, name, quality):
    """--at: 在一个时间点截一张."""
    frame = read_frame(open_video(part), common.parse_ts(at))
    if frame is None:
        sys.exit(f"读不到帧: {at}")
    file = save(frame, name + ".webp", quality)
    print(f"已截: {os.path.relpath(file, common.ROOT)}")


def grab_by_table(part, ranges, band_top, threshold, block, quality, dry):
    """按 OCR 表截选中的这几段, 画面没变的相邻几句共用一张.
    没变 = 整幅平均差得少 (threshold), 而且差得最大的那一小块也差得少 (block)."""
    table = common.ocr_path(part)
    fields, rows = common.read_table(table)
    wanted = parse_ranges(ranges)
    cap = open_video(part)

    last_gray, last_name, last_number = None, None, None
    made = reused = 0
    for row in rows:
        number = int(row["序号"])
        if number not in wanted:
            continue
        frame = read_frame(cap, common.midpoint(row))
        if frame is None:
            print(f"  序号 {number}: 读不到帧", file=sys.stderr)
            continue
        gray = picture(frame, band_top)
        same = (
            last_gray is not None
            and last_number == number - 1
            and float(np.abs(gray - last_gray).mean()) < threshold
            and most_changed(gray, last_gray) < block
        )
        if same:
            reused += 1
        else:
            last_name = common.frame_name(part, number)
            save(frame, last_name, quality)
            last_gray = gray
            made += 1
        last_number = number
        row["图片"] = last_name

    cap.release()
    print(f"{part}: 选中 {made + reused} 句, 新截 {made} 张, 共用 {reused} 句")
    if not dry:
        common.write_table(table, fields, rows)
        print(f"已写回 {os.path.relpath(table, common.ROOT)}")


def origins(ep):
    """这一集用到的每张图 -> (话, 秒, 止, 凭什么): 该回哪一话的哪个时间点去截, 这个时间是照哪一条规矩得出来的.
    "止"是出处那一句 (OCR 表里的那一句, 或者台词表里的那一行) 到哪一秒为止. 出处不全的图对应 None.
    只读表; 对视频只问一句帧率 (连续帧的时间要落在整帧上, 见 common.unfold), 原片不在也照样算."""
    _, rows = common.read_table(common.script_path(ep))
    rows = common.unfold(rows, fps_of)           # 填了"帧"的行展开成一帧一行: 每一帧各有各的文件名和时间
    ocr = {}                                     # 话 -> {序号: OCR 表里的那一行}, 用到哪一话才读哪一话
    found = {}
    for row in rows:
        name = row.get("图片", "")
        if not name or name in found:
            continue
        m = common.FRAME.fullmatch(name)
        if m and not m.group(3):                 # 文件名不带字母: 按 OCR 表截出来的
            part, number = m.group(1), int(m.group(2))
            if part not in ocr:
                table = common.ocr_path(part)
                ocr[part] = {int(r["序号"]): r for r in common.read_table(table)[1]} if os.path.exists(table) else {}
            if number in ocr[part]:
                found[name] = (part, common.midpoint(ocr[part][number]), common.parse_ts(ocr[part][number]["止"]),
                               f"OCR 表第 {number} 句的中点")
                continue
        if row.get("原话") and row.get("起") and row.get("止"):
            found[name] = (row["原话"], common.midpoint(row), common.parse_ts(row["止"]),
                           "台词表里头一个用它的那一行, 起止的中点" if row["起"] != row["止"] else
                           "台词表里头一个用它的那一行, 起止填的就是这一帧")
        else:
            found[name] = None
    return found


def sources(ep):
    """这一集用到的每张图 -> (话, 秒); 出处不全的图对应 None. --fill 和 check_frames.py --check 用的就是它 (origins 的前两样)."""
    return {name: origin and origin[:2] for name, origin in origins(ep).items()}


def fill(ep, quality):
    """--fill: 把台词表里用到、frames/ 里没有的图补回来."""
    caps = {}
    made = have = 0
    for name, source in sources(ep).items():
        if not common.FRAME.fullmatch(name):
            print(f"  ! {name}: 文件名不合规矩, 没法补")
            continue
        if os.path.exists(common.frame_path(name)):
            have += 1
            continue
        if source is None:
            print(f"  ! {name}: 表里这一行的 原话 / 起 / 止 没填全, 不知道去哪截")
            continue
        part, seconds = source
        if part not in caps:
            caps[part] = open_video(part)
        cap = caps[part]
        cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
        got = loop.take(cap, loop.count(name)) if common.is_loop(name) else take_one(cap)
        if got is None:
            print(f"  ! {name}: 读不到帧 ({part} {common.fmt_ts(seconds)})")
            continue
        os.makedirs(os.path.dirname(common.frame_path(name)), exist_ok=True)
        if common.is_loop(name):
            loop.save(got, name, cap.get(cv2.CAP_PROP_FPS), quality)
        else:
            save(got, name, quality)
        made += 1
    print(f"{ep}: 已有 {have} 张, 补截 {made} 张")


MOVED = ("--check", "--where", "--unshare")     # 2026-12 挪到 check_frames.py 的几样; 照老写法敲的, 说一声去哪了


def main():
    if any(a.split("=")[0] in MOVED for a in sys.argv[1:]):
        sys.exit("--check、--where、--unshare 挪到了 tools/frames/check_frames.py, 用法不变")
    p = argparse.ArgumentParser(description="截图. 三种用法见文件开头.")
    p.add_argument("part", nargs="?", help="哪一话, 如 p04-1")
    p.add_argument("ranges", nargs="?", help="OCR 表里的序号范围, 如 41-43,54-59,68-237")
    p.add_argument("--at", help="只在这个时间点截一张, 写成 时:分:秒, 如 00:09:11")
    p.add_argument("--name", help="配合 --at: 存成的文件名, 不带扩展名, 如 p03_0166a")
    p.add_argument("--fill", metavar="集", help="按这一集的台词表, 把 frames/ 里缺的图补回来, 如 --fill 2")
    p.add_argument("--band-top", type=float, default=common.BAND_TOP, help="字幕带上沿; 比较画面时只看它以上的部分")
    p.add_argument("--threshold", type=float, default=4.0, help="整幅平均每个像素差得比这个少, 而且 ...")
    p.add_argument("--block", type=float, default=LIMIT, help="... 差得最大的那一小块也比这个少, 才当作同一画面")
    p.add_argument("--quality", type=int, default=80)
    p.add_argument("--dry", action="store_true", help="按表截时只截图, 不写回表")
    args = p.parse_args()

    if args.fill:
        fill(common.ep_name(args.fill), args.quality)
    elif not args.part:
        sys.exit(__doc__)
    elif args.at:
        if not args.name:
            sys.exit("--at 要和 --name 一起用")
        grab_one(common.part_name(args.part), args.at, args.name, args.quality)
    elif args.ranges:
        grab_by_table(common.part_name(args.part), args.ranges, args.band_top, args.threshold, args.block,
                      args.quality, args.dry)
    else:
        sys.exit("要么给序号范围, 要么用 --at")


if __name__ == "__main__":
    main()
