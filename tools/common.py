"""各脚本共用的东西: 路径、命名、时间、读写表、字幕带位置

两个词分清:
    集  成品里的一段, 读者看到的.  名字 epNN:
            script/ep02.csv, dist/data/ep02.json
    话  原片里的一段, 下载来的.    名字 pNN, 一话分成几个 P 时 pNN-M:
            raw/video/p04-1.mp4, raw/ocr/p04-1_ocr.csv, frames/p04-1/p04-1_0075.webp
一集可以由几话里的若干段拼成, 所以两套名字各管各的.
"""
import csv
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 字幕带上沿, 占画面高度的比例: 它以下是硬字幕, 以上是画面.
#   OCR 只认它以下; 截图比较两帧是否同一画面时只看它以上; 播放器只露出它以上.
# 播放器那一处写在 player/style.css 的 --keep, CSS 读不到这里, 要手动保持相等 (tests/ 里有一条测试盯着).
BAND_TOP = 0.74

PART = re.compile(r"p\d\d(-\d+)?")                               # 话的名字: p03, p04-1
# 截图的名字: p04-1_0075.webp, p04-1_0122a.webp. 末尾带 _loop 的是动图 (连着几帧, 自己循环): p06_0023_loop.webp
# _loop 后面可以跟一个数, 是这张动图取几帧: p06_0236_loop6.webp (不写就照 loop.py 的 FRAMES)
FRAME = re.compile(r"(p\d\d(?:-\d+)?)_(\d{4})([a-z]?)(_loop\d*)?\.webp")


def path(*parts):
    """仓库里的路径: path("script", "ep01.csv")"""
    return os.path.join(ROOT, *parts)


# ---- 命名 ----

def part_name(text):
    """核对"话"的名字, 写得不对就停下."""
    if not PART.fullmatch(text):
        raise SystemExit(f'话的名字要写成 p03 或 p04-1 这样, 写的是 "{text}"')
    return text


def ep_name(number):
    """集的名字: 2 -> ep02"""
    return f"ep{int(number):02d}"


def video_path(part):
    return path("raw", "video", part + ".mp4")


def ocr_path(part):
    return path("raw", "ocr", part + "_ocr.csv")


def script_path(ep):
    return path("script", ep + ".csv")


def frame_name(part, number, suffix=""):
    """截图的文件名: ("p04-1", 75) -> p04-1_0075.webp.  手工补的图在序号后加一个字母: p04-1_0122a.webp"""
    return f"{part}_{int(number):04d}{suffix}.webp"


def is_loop(name):
    """这张图是不是动图 (名字末尾带 _loop). 动图怎么来的见 tools/frames/loop.py"""
    m = FRAME.fullmatch(name)
    return bool(m and m.group(4))


def frame_path(name):
    """截图放在哪: p04-1_0075.webp -> frames/p04-1/p04-1_0075.webp"""
    m = FRAME.fullmatch(name)
    if not m:
        raise SystemExit(f'截图的名字要写成 p04-1_0075.webp 这样, 写的是 "{name}"')
    return path("frames", m.group(1), name)


# ---- 时间 ----

def parse_ts(text):
    """"00:09:11.5" / "9:11" / "71.5" -> 秒"""
    parts = [float(p) for p in text.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def fmt_ts(seconds):
    """秒 -> "00:09:11.500" """
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def midpoint(row):
    """表里一行的"起""止"的正中 (秒). 截图就截在这里."""
    return (parse_ts(row["起"]) + parse_ts(row["止"])) / 2


# ---- 读写表 ----

def read_table(file):
    """读一张表 -> (列名, 行). 每一行是 {列名: 值}."""
    with open(file, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    return reader.fieldnames, rows


def write_table(file, fields, rows):
    """写一张表. 统一用带 BOM 的 UTF-8 (Excel 才认得出中文) 和 LF 换行."""
    with open(file, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
