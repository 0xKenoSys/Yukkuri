#!/usr/bin/env python3
"""截图

六种用法:
    python3 tools/frames/grab_frames.py p04-1 75-131,137-217
        按 OCR 表截: 第 4 话 P1, 表里这几段序号. 文件名写回 OCR 表的"图片"列.
    python3 tools/frames/grab_frames.py p03 --at 00:09:11 --name p03_0166a
        不按表, 只在这个时间点截一张. 给原片里没有字幕的画面用 (OCR 认不到字, 表里就没有这一行).
    python3 tools/frames/grab_frames.py --fill 2
        第 2 集的台词表里用到、frames/ 里却没有的图, 照表补截回来.
    python3 tools/frames/grab_frames.py --check 2
        第 2 集用到的图, 照表里记的出处重截一遍 (不存盘), 和 frames/ 里现有的比. 手工补过行之后跑一遍.
    python3 tools/frames/grab_frames.py --where 2
        第 2 集用到的每张图回原片哪里去截、凭的是哪一条规矩 (见下面 --fill), 一张一行列出来. 只读表.
    python3 tools/frames/grab_frames.py --unshare 2
        第 2 集里和前面的句子共用一张图、画面其实不一样的行 (多是人物换了表情), 列出来. 加 --apply 才改表.

按 OCR 表截: 每句取字幕显示区间的中点截一帧; 与上一张相比, 字幕带以上的画面没变, 就共用上一张.
"没变"要过两关: 整幅平均差得少 (--threshold), 差得最大的那一小块也差得少 (--block). 只过头一关的话,
人物只动了眼和嘴的会被当成没变 (--unshare 就是回头找这种的).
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
出处的规矩同上; --check 也照着比. 细节见同一个文件夹里的 loop.py.

连续帧 (台词表里填了"帧"的行): 一行管着一个动作的几十帧. --fill 和 --check 都先把它展开 (common.unfold),
每一帧的文件名是第一帧的名字后面编号 (p06_0126a.webp, p06_0126a_02.webp, ...), 时间从"起"按"帧"里写的间隔往后推.
各话帧率不一样 (p01-p06 每秒 20 帧, p07 起 24 帧), 间隔要合整数帧: 20 帧的填 50 的倍数, 24 帧的填 42、83、125、167、208 ...
合整数帧的, 各帧按帧号取, 不会越推越偏; 合不成的 (24 帧的片子里填了 200), --check 会报.

--check: 出处记得对不对, 靠它验. 取帧是把时间折成"第几帧"再去取的, 四舍五入; "起""止"的正中要是恰好落在
两帧交界上, 取到前一帧还是后一帧就说不准, 画面在动的地方两帧不是一张图. 对不上的它会列出来, 连同偏了几帧:
把那一行的"起""止"改到对得上为止 (单帧的, 两格都填那一帧的时间).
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
    """这一集用到的每张图 -> (话, 秒); 出处不全的图对应 None. --fill 和 --check 用的就是它 (origins 的前两样)."""
    return {name: origin and origin[:2] for name, origin in origins(ep).items()}


def where(ep, ask=None):
    """--where: 这一集用到的每张图回哪里去截、凭的是哪一条规矩, 一张一行列出来. 只读表, 不碰 frames/.
    ask: 话 -> 每秒几帧, 默认去问原片 (fps_of); 问得到的, 连是第几帧一起列."""
    ask = ask or fps_of
    out = []
    for name, origin in origins(ep).items():
        if origin is None:
            out.append(f"{name}: 出处不全 (这一行的 原话 / 起 / 止 没填全)")
            continue
        part, seconds, _, why = origin
        fps = ask(part)
        frame = f" 第 {round(seconds * fps)} 帧" if fps else ""
        frames = f", 从这一帧起连着取 {loop.count(name)} 帧" if common.is_loop(name) else ""
        out.append(f"{name}: {part} {common.fmt_ts(seconds)}{frame}{frames}  ({why})")
    for line in out:
        print(line)
    return out


SLACK = 2         # 动图取的帧过了出处那一句的"止", 过出这么几帧以内不算: 表里的起止是隔几帧采一次样记下的, 本来就差着一两帧
                  # (第四集 p06_0221_loop 过了一帧, 那一帧画面、字幕都还没换)


def loops_too_long(ep, ask=None):
    """这一集里取过了头的动图 -> 每张一句话.
    动图从出处那一帧起连着取几帧 (loop.count). 取到的最后一帧要是已经过了出处那一句的"止", 那几帧里字幕就换过了
    (画面多半也换了): 循环到头会跳一下. 只过了一两帧 (SLACK) 的不报. 出处的起止填的是同一个时间点的 (只记了一帧, 不知道这个画面到哪为止), 不查.
    ask: 话 -> 每秒几帧, 默认去问原片 (fps_of). 原片不在这台机器上的那几话问不到, 不报."""
    ask = ask or fps_of
    found = []
    for name, origin in origins(ep).items():
        if origin is None or not common.is_loop(name):
            continue
        part, seconds, end, _ = origin
        fps = ask(part)
        if not fps or end <= seconds:
            continue
        first = round(seconds * fps)                             # 出处是第几帧
        fit = int(end * fps - 1e-6) - first + 1                  # 从它起, "止"之前还有几帧
        if loop.count(name) > fit + SLACK:
            found.append(f"{name}: 取 {loop.count(name)} 帧, 从 {part} {common.fmt_ts(seconds)} 起, 到出处那一句的止 "
                         f"({common.fmt_ts(end)}) 只有 {fit} 帧, 后面几帧里字幕已经换了. 少取几帧 (名字里写 _loop{max(fit, 1)}), "
                         f"或者把这一行的起止改到画面稳住的那一段")
    return found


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


NEAR = 3          # --check: 现有的图和重截出来的不一样时, 往前往后各看这么几帧, 找有没有更像的
CLEARLY = 0.3     # 别的帧比表里记的那一帧更像, 像出这么多 (平均每个像素的差) 才算数


def distance(have, frame, quality):
    """现成的图和原片里的一帧差多少 (平均每个像素); 比不了返回 None.
    have: frames/ 里的图, 存的时候压过一遍 webp. frame: 刚从原片取出来的一帧, 先照同样的压法压一遍再比:
    同一帧、同一台机器上是 0. 换一个版本的 opencv, 压出来的不完全一样, 同一帧也会差出一两点,
    所以认"是不是同一帧"不看这个数本身, 看前后几帧里有没有明显更像的 (见 clearly_better)."""
    if have is None or frame is None or have.shape != frame.shape:
        return None
    return float(np.abs(have.astype(np.int16) - recompress(frame, quality).astype(np.int16)).mean())


def clearly_better(here, others):
    """here: 现有的图和表里记的那一帧差多少. others: {往后偏几帧 (负数是往前): 差多少}.
    有哪一帧明显更像, 返回它偏了几帧; 没有 (包括画面没动、几帧都一样的情形) 返回 0."""
    if not others:
        return 0
    k = min(others, key=others.get)
    return k if others[k] < here - CLEARLY else 0


def check(ep, quality):
    """--check: 照 --fill 的规矩把这一集用到的每张图重截一遍 (不存盘), 和 frames/ 里现有的比.
    对不上, 就是表里记的出处和这张图不是同一帧: 哪天 frames/ 丢了, --fill 补回来的会是另一帧.
    连续帧的间隔合不成整数帧的行 (odd_steps)、取过了头的动图 (loops_too_long) 也在这里一并报.
    返回要看的清单 (每条一句话)."""
    caps = {}
    same, wrong = 0, []
    for name, source in sources(ep).items():
        if source is None or not common.FRAME.fullmatch(name):
            wrong.append(f"{name}: 文件名不合规矩, 或者表里这一行的 原话 / 起 / 止 没填全")
            continue
        file = common.frame_path(name)
        if not os.path.exists(file):
            wrong.append(f"{name}: frames/ 里没有这张图 (用 --fill 补)")
            continue
        part, seconds = source
        if part not in caps:
            caps[part] = open_video(part)
        cap = caps[part]
        # 单帧的图取一帧、比一帧; 动图连着取几帧、几帧一起比. 往下的做法两样是一样的
        if common.is_loop(name):
            have, take, differ = loop.decode(file), (lambda c: loop.take(c, loop.count(name))), loop.distance
        else:
            have, take, differ = cv2.imread(file), take_one, distance
        cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
        at = int(cap.get(cv2.CAP_PROP_POS_FRAMES))              # 出处是原片的第几帧 (动图: 第一帧)
        here = differ(have, take(cap), quality)
        if here is None:
            wrong.append(f"{name}: 读不到帧, 或者图的尺寸和原片不一样 ({part} {common.fmt_ts(seconds)})")
            continue
        others = {}
        if here > 0:                                             # 不是一模一样: 看看前后几帧
            for k in [k for k in range(-NEAR, NEAR + 1) if k and at + k >= 0]:
                cap.set(cv2.CAP_PROP_POS_FRAMES, at + k)
                d = differ(have, take(cap), quality)
                if d is not None:
                    others[k] = d
        k = clearly_better(here, others)
        if k:
            wrong.append(f"{name}: 表里记的出处是 {part} {common.fmt_ts(seconds)}, 现有的图却是它"
                         f"{'后' if k > 0 else '前'}面第 {abs(k)} 帧")
        else:
            same += 1
    odd = odd_steps(ep) + loops_too_long(ep)
    print(f"{ep}: {same} 张对得上, {len(wrong)} 张对不上")
    for line in wrong + odd:
        print("  !", line)
    return wrong + odd


def odd_steps(ep, ask=None):
    """这一集里"帧"的间隔合不成整数帧的行 -> 每行一句话.
    每秒 24 帧的片子里填了 200 毫秒, 合 4.8 帧: 取到的帧在原片里隔得忽远忽近 (5、5、4、5 ...), 动作看着一顿一顿.
    ask: 话 -> 每秒几帧, 默认去问原片 (fps_of). 原片不在这台机器上的那几话问不到, 不报."""
    ask = ask or fps_of
    _, rows = common.read_table(common.script_path(ep))
    found = []
    for row in common.number_lines(rows):
        m = common.RUN.fullmatch((row.get("帧") or "").strip())
        if not m or common.run_problem(row):
            continue
        step, fps = int(m.group(2)), ask(row["原话"])
        if fps and common.whole_frames(step, fps) is None:
            near = max(1, round(step * fps / 1000))
            found.append(f'第 {row["行"]} 行: "帧"里的间隔 {step} 毫秒合不成整数帧 ({row["原话"]} 每秒 {fps:g} 帧, '
                         f'一帧 {1000 / fps:.1f} 毫秒), 取到的帧隔得忽远忽近. 隔 {near} 帧是 {round(near * 1000 / fps)} 毫秒')
    return found


def shared(row):
    """这一行是不是和前面的句子共用着一张按表截的图. 是, 返回它自己那一帧该叫的名字; 不是, 返回 None.
    认法: 要演的普通台词行, 有"原序号"; "图片"是按表截出来的那种名字 (不带字母, 不是动图), 名字里的序号比它自己的小."""
    m = common.FRAME.fullmatch(row.get("图片") or "")
    number = (row.get("原序号") or "").strip()
    if not m or m.group(3) or m.group(4) or m.group(5) or not number.isdigit():
        return None
    if (row.get("类型") or "") or (row.get("帧") or "").strip() or not (row.get("中文") or "").strip():
        return None
    if m.group(1) != row.get("原话") or int(m.group(2)) >= int(number):
        return None
    return common.frame_name(m.group(1), number)


def unshare(ep, band_top, block, quality, apply):
    """--unshare: 这一集里和前面的句子共用一张图、画面其实不一样的行, 找出来; apply 为真才改表、存图.
    按表截图时相邻几句画面没变就共用一张. 早先只看整幅平均, 人物换了表情 (只动了眼和嘴) 的也被并了进去.
    这里把每一句自己的那一帧取出来 (出处同按表截图: OCR 表里这一句的中点), 和它现在用的图比差得最大的那一小块:
        还是同一画面    不动
        不一样          改用自己的图, 文件名由"原序号"得出 (p07_0145.webp); 后面几句画面和它一样的, 跟着用它这一张
    返回 [(行号, 现在用的图, 改用的图, 和现在用的图差多少), ...]."""
    table = common.script_path(ep)
    fields, rows = common.read_table(table)
    caps, ocr, seen, families, found, looked = {}, {}, {}, {}, [], 0

    def view(name):
        """一张图字幕带以上的画面: 这一趟新取的用新取的, 不然读 frames/ 里的; 没有这张图返回 None."""
        if name not in seen:
            have = cv2.imread(common.frame_path(name))
            seen[name] = None if have is None else picture(have, band_top)
        return seen[name]

    for n, row in enumerate(rows, 2):
        own = shared(row)
        if not own:
            continue
        part, now = row["原话"], row["图片"]
        if part not in caps:
            caps[part] = open_video(part)
            table_of_part = common.ocr_path(part)
            ocr[part] = ({int(r["序号"]): r for r in common.read_table(table_of_part)[1]}
                         if os.path.exists(table_of_part) else {})
        frame = read_frame(caps[part], common.midpoint(ocr[part].get(int(row["原序号"]), row)))
        if frame is None or view(now) is None or view(now).shape != picture(frame, band_top).shape:
            print(f"  第 {n} 行: 读不到帧, 或者 frames/ 里的 {now} 用不了, 跳过")
            continue
        looked += 1
        mine = picture(recompress(frame, quality), band_top)
        family = families.setdefault(now, [now])     # 原来共用这张图的几句现在用着的图, 最近用上的排在最后
        best = next((name for name in reversed(family) if most_changed(mine, view(name)) < block), None)
        if best is None:                             # 和哪一张都不一样: 用它自己的
            best, seen[own] = own, mine
            if apply:
                save(frame, own, quality)
        if best in family:
            family.remove(best)
        family.append(best)
        if best != now:
            found.append((n, now, best, most_changed(mine, view(now))))
            row["图片"] = best
    if apply and found:
        common.write_table(table, fields, rows)
    print(f"{ep}: 和前面的句子共用图的 {looked} 句里, {len(found)} 句画面不一样"
          + ("" if not found else ", 已改" if apply else " (加 --apply 才改)"))
    for n, now, best, gap in found:
        print(f"  第 {n} 行: {now} -> {best} (差 {gap:.0f})")
    return found


def main():
    p = argparse.ArgumentParser(description="截图. 六种用法见文件开头.")
    p.add_argument("part", nargs="?", help="哪一话, 如 p04-1")
    p.add_argument("ranges", nargs="?", help="OCR 表里的序号范围, 如 41-43,54-59,68-237")
    p.add_argument("--at", help="只在这个时间点截一张, 写成 时:分:秒, 如 00:09:11")
    p.add_argument("--name", help="配合 --at: 存成的文件名, 不带扩展名, 如 p03_0166a")
    p.add_argument("--fill", metavar="集", help="按这一集的台词表, 把 frames/ 里缺的图补回来, 如 --fill 2")
    p.add_argument("--check", metavar="集", help="这一集用到的图, 照表里记的出处重截一遍, 和现有的比, 如 --check 2")
    p.add_argument("--where", metavar="集", help="这一集用到的每张图回原片哪里去截、凭的是哪一条规矩, 列出来, 如 --where 2")
    p.add_argument("--band-top", type=float, default=common.BAND_TOP, help="字幕带上沿; 比较画面时只看它以上的部分")
    p.add_argument("--unshare", metavar="集", help="这一集里和前面的句子共用一张图、画面其实不一样的行, 如 --unshare 2")
    p.add_argument("--apply", action="store_true", help="配合 --unshare: 真的改表 (不加只列出来)")
    p.add_argument("--threshold", type=float, default=4.0, help="整幅平均每个像素差得比这个少, 而且 ...")
    p.add_argument("--block", type=float, default=LIMIT, help="... 差得最大的那一小块也比这个少, 才当作同一画面")
    p.add_argument("--quality", type=int, default=80)
    p.add_argument("--dry", action="store_true", help="按表截时只截图, 不写回表")
    args = p.parse_args()

    if args.fill:
        fill(common.ep_name(args.fill), args.quality)
    elif args.check:
        sys.exit(1 if check(common.ep_name(args.check), args.quality) else 0)
    elif args.where:
        where(common.ep_name(args.where))
    elif args.unshare:
        unshare(common.ep_name(args.unshare), args.band_top, args.block, args.quality, args.apply)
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
