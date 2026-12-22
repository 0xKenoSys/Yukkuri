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
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 字幕带上沿, 占画面高度的比例: 它以下是硬字幕, 以上是画面.
#   OCR 只认它以下; 截图比较两帧是否同一画面时只看它以上; 播放器只露出它以上.
# 播放器那一处写在 player/style.css 的 --keep, CSS 读不到这里, 要手动保持相等 (tests/ 里有一条测试盯着).
BAND_TOP = 0.74

PART = re.compile(r"p\d\d(-\d+)?")                               # 话的名字: p03, p04-1
# 截图的名字: p04-1_0075.webp; 手工补的在序号后面带一两个字母: p04-1_0122a.webp, p04-1_0122ab.webp. 末尾带 _loop 的是动图 (连着几帧, 自己循环): p06_0023_loop.webp
# _loop 后面可以跟一个数, 是这张动图取几帧: p06_0236_loop6.webp (不写就照 loop.py 的 FRAMES)
# 末尾带两位数的是一段连续帧里的第几帧 (表里"帧"一格展开来的, 见 unfold): p06_0126a_02.webp
FRAME = re.compile(r"(p\d\d(?:-\d+)?)_(\d{4})([a-z]{0,2})(?:(_loop\d*)|_(\d\d))?\.webp")
# 台词表"帧"一格的写法: 取几帧 / 原片里每隔多少毫秒取一帧 / 每帧停多少毫秒.  21/200/200
RUN = re.compile(r"(\d+)/(\d+)/(\d+)")
MAX_RUN = 99                                                     # 一段最多几帧 (帧的编号是两位数)
ONE_OF_RUN = "连"                                                # "帧"一格的另一种写法: 手工一帧一行写的连续帧, 每一行填这个字
STILL_KINDS = ("画面", "整帧")                                   # 只放图、不出字的两种"类型"
SHEETS_KEEP = 7                                                  # 核对用的临时拼图留几天 (见 sheet_path)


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


def sheet_path(name):
    """核对用的临时拼图存在哪: raw/ocr/_sheets/<name>. 出拼图的几个脚本都从这里要路径.
    顺手把那个文件夹里放了 SHEETS_KEEP 天以上的文件清掉: 拼图看完就没用了, 不清的话越积越多
    (2026-12 清之前有 457 张、116 MB). 只清文件, 不动子文件夹; 清不掉的 (没有删除的权限) 跳过."""
    folder = path("raw", "ocr", "_sheets")
    os.makedirs(folder, exist_ok=True)
    old = time.time() - SHEETS_KEEP * 86400
    for entry in os.scandir(folder):
        try:
            if entry.is_file() and entry.stat().st_mtime < old:
                os.remove(entry.path)
        except OSError:
            pass
    return os.path.join(folder, name)


def frame_name(part, number, suffix=""):
    """截图的文件名: ("p04-1", 75) -> p04-1_0075.webp.  手工补的图在序号后加一两个字母: p04-1_0122a.webp"""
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


# ---- 连续帧: 表里一行, 展开成一帧一行 ----
#
# 一个动作 (人走近、被弹飞) 在原片里是连着的几十帧. 表里只写一行: "图片"是第一帧的名字,
# "起""止"都填第一帧的时间, "帧"填 21/200/200 —— 从那里起取 21 帧, 原片里每隔 200 毫秒取一帧, 每帧停 200 毫秒.
# 要用的时候 (导出、截图、核对出处) 先过一遍 unfold, 它把这一行变回 21 行, 和手工一帧一行写出来的一样;
# 往后的脚本照老样子一行一行处理, 不用知道"帧"这回事.
#
# 帧不等距、各帧停得不一样久的动作, 这种写法表达不了, 还是手工一帧一行写. 那样的每一行, "帧"填一个"连"字:
# 挨在一起的"连"是一段. 这种行本来就是一帧一行, unfold 不动它.

def run_problem(row):
    """这一行的"帧"填得对不对. 没填、或者填对了, 返回 None; 不对, 返回一句话说哪里不对."""
    text = (row.get("帧") or "").strip()
    if not text:
        return None
    if text == ONE_OF_RUN:
        return '字卡不是连续帧, 不能填"帧"' if (row.get("类型") or "") == "字卡" else None
    m = RUN.fullmatch(text)
    if not m:
        return f'"帧"要写成 取几帧/隔多少毫秒/每帧停多少毫秒 (如 21/200/200), 或者一个"{ONE_OF_RUN}"字, 写的是"{text}"'
    count, step, show = (int(g) for g in m.groups())
    if not 2 <= count <= MAX_RUN or step <= 0 or show <= 0:
        return f'"帧"里的三个数: 帧数要在 2 到 {MAX_RUN} 之间, 另两个要大于 0, 写的是"{text}"'
    if (row.get("类型") or "") == "字卡":
        return '字卡没有图, 不能填"帧"'
    name = FRAME.fullmatch(row.get("图片") or "")
    if not name or not name.group(3) or name.group(4) or name.group(5):
        return '"帧"填了三个数的行, "图片"要是手工补的那种名字 (序号后面带字母, 如 p06_0126a.webp)'
    if not row.get("原话") or not row.get("起") or row.get("起") != row.get("止"):
        return '"帧"填了三个数的行, "原话"要填, "起""止"都填第一帧的时间 (两格一样)'
    return None


# 哪种"类型"的行, "中文""图片""帧"三格各该怎样. 这张表是唯一的一份: check_script.py 照它查, docs/开发手册.md「哪种类型能填什么」
# 照它抄 (tests/test_common.py 里比着, 两边不一样测试不过). 要添一种类型, 先在这里添一行.
#   中文: "填" 要有字 (留空 = 这一行不演, 不查);  "空" 不能填 (填了也不显示);  "随意" 填不填都行 (整帧: 只作抄录, 不显示)
#   图片: "填" 要有;  "空" 不能有
#   帧:   "可" 可以做连续帧 (怎么填见 run_problem);  "不可"
KINDS = {
    "":     {"中文": "填", "图片": "填", "帧": "可"},
    "字卡": {"中文": "填", "图片": "空", "帧": "不可"},
    "画面": {"中文": "空", "图片": "填", "帧": "可"},
    "整帧": {"中文": "随意", "图片": "填", "帧": "可"},
    "续":   {"中文": "填", "图片": "填", "帧": "可"},
}
CLOSERS = "”’）」』"                                              # 收尾的引号、括号: 比"续"和上一句的字时先去掉


def kind_problems(row, before=None):
    """这一行各格和它的"类型"配不配 (照 KINDS) -> 问题的清单 (没问题就是空的).
    before: 它前面最近的一行要演的 (没有就是 None), "续"要拿它来对: 续的是上一句话, 字得从上一句的字接着往下写.
    "帧"一格本身填得对不对归 run_problem; 这里只管各格之间配不配."""
    kind = row.get("类型") or ""
    text = (row.get("中文") or "").strip()
    image = (row.get("图片") or "").strip()
    ms = (row.get("时长") or "").strip()
    if kind not in KINDS:
        return [f'"类型"填了不认识的"{kind}" (认得的: 留空、' + "、".join(k for k in KINDS if k) + ")"]
    want = KINDS[kind]
    if want["中文"] == "填" and not text:
        return ['"续"的"中文"空着: 这一行不演, 上一句的画面也就不换了'] if kind == "续" else []   # 留空 = 不演, 别的不查
    found = []
    if want["中文"] == "空" and text:
        found.append(f'"{kind}"不出字, "中文"里填的不会显示 (要出字: 类型留空或填"续"; 只是抄录图里的字: 填"整帧")')
    if want["图片"] == "填" and not image:
        found.append('"图片"空着')
    if want["图片"] == "空" and image:
        found.append(f'"{kind}"不配图, "图片"里填的用不上')
    if ms and not (ms.isdigit() and int(ms) > 0):
        found.append(f'"时长"要填毫秒数 (大于 0 的整数), 写的是"{ms}"')
    if kind == "续":
        said = (before.get("中文") or "").strip() if before and (before.get("类型") or "") in ("", "续") else ""
        if not said:
            found.append('"续"的前面要是一句台词 (或者另一行"续")')
        elif not text.startswith(said.rstrip(CLOSERS)):
            found.append(f'"续"的字要从上一句接着往下写 (照抄, 或者在后面添), 上一句是「{said}」')
    return found


def run_frame_name(name, k):
    """一段里第 k 帧 (从 0 数) 的文件名: 第一帧就是表里填的名字, 往后的在后面编号, 从 _02 起."""
    return name if k == 0 else f"{name[:-len('.webp')]}_{k + 1:02d}.webp"


def whole_frames(step, fps):
    """"帧"里写的间隔 (毫秒) 在每秒 fps 帧的片子里合几帧; 合不成整数帧的返回 None.
    表里的毫秒数是凑整过的 (每秒 24 帧的片子一帧 41.67 毫秒, 表里写 42), 所以和整数帧差在半毫秒以内的都算:
        每秒 24 帧: 42 -> 1, 83 -> 2, 125 -> 3, 208 -> 5;  200 -> None (合 4.8 帧)
        每秒 20 帧: 50 -> 1, 200 -> 4"""
    n = step * fps / 1000
    whole = round(n)
    return whole if whole >= 1 and abs(n - whole) <= 0.5 * fps / 1000 + 1e-9 else None


def unfold(rows, fps_of=None):
    """把"帧"填了三个数的行展开成一帧一行, 别的行原样. 返回新的一串行, 不改原来的.
    fps_of 平时不给. 截图那边 (grab_frames.py) 给: 一个函数, 话的名字 -> 那一话每秒几帧 (问不到就 None).
    给了, 间隔合整数帧的段, 各帧的时间就按帧号推 (第一帧是原片第几帧, 往后每次加几帧), 不按毫秒推:
    毫秒数是凑整过的, 一路加下去会越偏越多 (每秒 24 帧的片子里隔 42 毫秒取 99 帧, 末了偏出将近一帧).
    展开出来的每一行:
        图片      这一帧的文件名 (run_frame_name)
        起, 止    这一帧在原片里的时间 (两格一样)
        时长      "帧"里写的每帧毫秒数; 最后一帧例外: 表里这一行的"时长"填了就照它, 好让动作停在最后一帧上多看一眼
        类型      第一帧照表里的. 往后的帧: 只放图的 (画面 / 整帧) 不变; 带台词的变成"续", 字留着只换图
        段        表里没有这一列, 是这里添的: 同一行展开出来的帧, 这一格相同. 导出时靠它认"这几句是一段"
    "帧"填得不对的行不展开, 原样留着 (run_problem 会说哪里不对). 填"连"的行也原样留着."""
    out = []
    for n, row in enumerate(rows):
        text = (row.get("帧") or "").strip()
        if not text or text == ONE_OF_RUN or run_problem(row):
            out.append(row)
            continue
        count, step, show = (int(g) for g in RUN.fullmatch(text).groups())
        start = parse_ts(row["起"])
        fps = fps_of(row["原话"]) if fps_of else None
        jump = whole_frames(step, fps) if fps else None
        for k in range(count):
            at = fmt_ts((round(start * fps) + k * jump) / fps if jump else start + k * step / 1000)
            frame = dict(row, 图片=run_frame_name(row["图片"], k), 起=at, 止=at, 时长=str(show), 帧="", 段=str(n))
            if k == count - 1 and (row.get("时长") or "").strip():
                frame["时长"] = row["时长"].strip()
            if k > 0:
                frame["原序号"] = ""
                if (row.get("类型") or "") not in STILL_KINDS:
                    frame["类型"] = "续"
            out.append(frame)
    return out


# ---- 读写表 ----

def number_lines(rows):
    """给刚读出来的一张台词表的每一行记上"行": 它在文件里是第几行 (表头是第 1 行, 第一句是第 2 行).
    和编辑器、表格软件左边的行号, 还有 grep -n 报的, 是同一个数. 各脚本报"哪一行有问题"时用它.
    表里没有这一列; 记了"行"的这些行只拿来读, 不要再写回文件."""
    for n, row in enumerate(rows, 2):
        row["行"] = str(n)
    return rows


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
