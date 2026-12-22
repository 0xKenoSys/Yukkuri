#!/usr/bin/env python3
"""核对截图: 拿 frames/ 里现有的图和台词表里记的出处比

    python3 tools/frames/check_frames.py --check 2
        第 2 集用到的图, 照表里记的出处重截一遍 (不存盘), 和 frames/ 里现有的比. 手工补过行之后跑一遍.
        连续帧的间隔合不成整数帧的行、最后一帧换了镜头的连续帧、取过了头的动图也在这里一并报.
    python3 tools/frames/check_frames.py --where 2
        第 2 集用到的每张图回原片哪里去截、凭的是哪一条规矩, 一张一行列出来. 只读表.
    python3 tools/frames/check_frames.py --unshare 2
        第 2 集里和前面的句子共用一张图、画面其实不一样的行 (多是人物换了表情), 列出来. 加 --apply 才改表、存图.
    python3 tools/frames/check_frames.py --orphans
        frames/ 里哪一集的台词表都没用到的图 (反复换帧留下的), 按话数出来. 后面可以跟话的名字只看那几话: --orphans p09 p11.
        加 --apply 才动: 挪到 frames/_unused/<话>/, 不删.
    python3 tools/frames/check_frames.py --cropped 2
        第 2 集里要裁掉字幕带的行 (画面、台词、续), 裁了会少东西的, 列出来: 该不该改成"整帧", 看一眼. 只读 frames/ 里现成的图.

往 frames/ 里写图的几样 (按表截、--at、--fill) 在 grab_frames.py; 每张图的出处怎么算 (origins) 也在那边, 这里借来用.

--check: 出处记得对不对, 靠它验. 取帧是把时间折成"第几帧"再去取的, 四舍五入; "起""止"的正中要是恰好落在
两帧交界上, 取到前一帧还是后一帧就说不准, 画面在动的地方两帧不是一张图. 对不上的它会列出来, 连同偏了几帧:
把那一行的"起""止"改到对得上为止 (单帧的, 两格都填那一帧的时间).
"""
import argparse
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import band
import check_script
import common
import loop
from grab_frames import (LIMIT, fps_of, most_changed, open_video, origins, picture, read_frame, recompress, save,
                         sources, take_one)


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
    连续帧的间隔合不成整数帧的行 (odd_steps)、最后一帧换了镜头的连续帧 (runs_past_cut)、取过了头的动图 (loops_too_long) 也在这里一并报.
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
    odd = odd_steps(ep) + runs_past_cut(ep) + loops_too_long(ep)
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


CUT = 40.0        # 连续帧的最后一帧和前一帧整幅平均差出这个数, 而且 ...
CUT_TIMES = 3     # ... 是前面各帧之间最大差距的这么多倍以上, 算换了镜头. 是量出来的 (2026-12, 前十集的 48 段):
                  # 第九集妖梦眼睛变色那两段多取一帧, 末帧落到下一个镜头的大厅上: 末一步差 113, 前面各步不到 4.
                  # 没取过头的 48 段里末一步最大的: 画面一直在晃的 68 (前面最大 42, 不到 2 倍), 其余都在 32 以下.


def cut_at_end(steps):
    """steps: 一段连续帧里相邻两帧整幅平均差多少, 按先后. 最后一步是不是换了镜头 (前面一直小动, 末了猛地一跳).
    只有两帧的段 (一步) 没有"前面"可比, 不认."""
    return len(steps) >= 2 and steps[-1] > CUT and steps[-1] > CUT_TIMES * max(steps[:-1])


def runs_past_cut(ep, ask=None):
    """这一集里取过了头的连续帧 -> 每行一句话.
    一段连续帧取的是一个动作. 帧数多填了一个, 最后一帧就落到下一个镜头上: 动作演完闪一下别的画面.
    认法见 cut_at_end. 只认"末一帧猛地换了画面"; 末尾几帧慢慢暗下去的 (淡出) 认不出, 那种要看图.
    ask: 话 -> 每秒几帧, 默认去问原片 (fps_of). 原片不在这台机器上的那几话不查."""
    ask = ask or fps_of
    _, rows = common.read_table(common.script_path(ep))
    caps, found = {}, []
    for row in common.number_lines(rows):
        m = common.RUN.fullmatch((row.get("帧") or "").strip())
        if not m or common.run_problem(row) or not ask(row["原话"]):
            continue
        cap = caps.setdefault(row["原话"], open_video(row["原话"]))
        frames = [read_frame(cap, common.parse_ts(f["起"])) for f in common.unfold([row], ask)]
        grey = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.int16) for f in frames if f is not None]
        steps = [float(np.abs(b - a).mean()) for a, b in zip(grey, grey[1:])]
        if len(grey) == len(frames) and cut_at_end(steps):
            found.append(f'第 {row["行"]} 行: 连续帧的最后一帧换了镜头 (和前一帧整幅差 {steps[-1]:.0f}, 前面各帧之间最多差 '
                         f'{max(steps[:-1]):.0f}). 少取一帧: "帧"的头一个数改成 {int(m.group(1)) - 1}')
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


def orphans(parts=None, apply=False):
    """--orphans: frames/ 里哪一集的台词表都没用到的图 -> {话: [文件名, ...]}; apply 为真就挪到 frames/_unused/<话>/.
    用到 = 某一集台词表的"图片"里填着 (连续帧展开来的每一帧都算). 表里删了行、换了帧, 原来那张图就留在 frames/ 里没人用了:
    不碍成品 (导出只拿用到的), 但重建截图、换电脑时分不清哪些有用.
    只看已经有台词表在用的话: 还没有哪一集用到的话 (刚按 OCR 表截完图、台词表还没起) 整个不动, 数一下张数.
    parts: 只看这几话, None 是全看. 挪走的图要用回来, 从 _unused/ 挪回去, 或者在表里填上名字跑 --fill 重截."""
    used = set()
    for table in glob.glob(common.path("script", "ep[0-9][0-9].csv")):
        used |= {row.get("图片") or "" for row in common.unfold(common.read_table(table)[1])}
    in_use = {m.group(1) for m in map(common.FRAME.fullmatch, used) if m}
    found, idle = {}, {}
    for folder in sorted(glob.glob(common.path("frames", "*"))):
        part = os.path.basename(folder)
        if not common.PART.fullmatch(part) or (parts and part not in parts):
            continue
        names = sorted(os.path.basename(f) for f in glob.glob(os.path.join(folder, "*.webp")))
        if part not in in_use:
            idle[part] = len(names)
            continue
        spare = [name for name in names if name not in used]
        if spare:
            found[part] = spare
    total = sum(len(names) for names in found.values())
    print(f"frames/ 里没有哪一集用到的图: {total} 张" + (", 已挪到 frames/_unused/" if apply and total else " (加 --apply 才挪走)" if total else ""))
    for part, names in found.items():
        print(f"  {part}: {len(names)} 张")
        if apply:
            os.makedirs(common.path("frames", "_unused", part), exist_ok=True)
            for name in names:
                os.replace(common.frame_path(name), common.path("frames", "_unused", part, name))
    for part, count in idle.items():
        print(f"  {part}: 还没有哪一集的台词表用到这一话, {count} 张都没动")
    return found


CROP_TABLE = ("裁掉也无妨的图", "理由")       # 标准文档里的一张表: --cropped 列出来、看过了、就该裁的图, 记在那里往后不再列

# --cropped 的三种说法
NO_BOX = "没有字幕框, 裁掉的那一截里有画面"
ON_BOX = "有东西压在字幕框上, 裁掉就把它切断了"
UNDER_BOX = "字幕框底下透着字或密的线条 (多半是板子)"


def first_frame(name):
    """frames/ 里的一张图; 动图取第一帧. 没有或者读不了返回 None."""
    file = common.frame_path(name)
    if not os.path.exists(file):
        return None
    if common.is_loop(name):
        frames = loop.decode(file)
        return frames[0] if frames else None
    return cv2.imread(file)


def lost_by_cropping(frame, kind):
    """这一帧给"类型"是 kind 的行用, 播放时裁掉字幕带会少什么 -> 一句说法; 不少东西返回 None. 认法都在 band.py.
    框底下透着的东西只查"画面"行: 带台词的行框上有字, 量不出底下透着什么."""
    what = band.what(frame)
    if what == band.PICTURE:
        return NO_BOX
    if what == band.COVERED:
        return ON_BOX
    if kind == "画面" and what == band.BOXED and band.detail(frame) >= band.DENSE:
        return UNDER_BOX
    return None


def cropped(ep, exempt=()):
    """--cropped: 这一集里要裁掉字幕带的行, 裁了会少东西的 -> [(头一个用这张图的行号, 图片, 说法), ...].
    查的是要演的"画面"、台词、"续" (这三种播放时只露出字幕带以上); "整帧"本来就不裁, 不查. 一张图几行共用的只列一次.
    连续帧只看它的第一帧, 动图也是. exempt: 看过了、就该裁的图 (文件名), 不列.
    认得出的只有三种 (见上面三句说法). 透过框看得见的人物下半身要不要露全, 机器判断不了 —— 每一句台词的框后面都有人;
    那种仍由作者对着预览指."""
    _, rows = common.read_table(common.script_path(ep))
    seen, found, missing = set(exempt), [], 0
    for row in common.number_lines(rows):
        kind, name = row.get("类型") or "", row.get("图片") or ""
        if kind not in ("", "续", "画面") or not name or name in seen:
            continue
        if kind != "画面" and not (row.get("中文") or "").strip():      # 留空的台词行不演
            continue
        seen.add(name)
        frame = first_frame(name)
        if frame is None:
            missing += 1
            continue
        lost = lost_by_cropping(frame, kind)
        if lost:
            found.append((row["行"], name, lost))
    print(f"{ep}: 要裁掉字幕带的图里, {len(found)} 张裁了会少东西" + (f"; 另有 {missing} 张 frames/ 里没有, 没查 (先 --fill)" if missing else ""))
    for line, name, lost in found:
        print(f"  第 {line} 行  {name}: {lost}")
    if found:
        print('该露全的, 把那一行的"类型"改成"整帧" (台词行改了就不出字了: 字留在"中文"里只作记录). 看过了、就该裁的, '
              f'记进 docs/字幕校对标准.md 的"{CROP_TABLE[0]}"那张表, 往后不再列.')
    return found


def main():
    p = argparse.ArgumentParser(description="核对截图. 几种用法见文件开头.")
    p.add_argument("--check", metavar="集", help="这一集用到的图, 照表里记的出处重截一遍, 和现有的比, 如 --check 2")
    p.add_argument("--where", metavar="集", help="这一集用到的每张图回原片哪里去截、凭的是哪一条规矩, 列出来, 如 --where 2")
    p.add_argument("--unshare", metavar="集", help="这一集里和前面的句子共用一张图、画面其实不一样的行, 如 --unshare 2")
    p.add_argument("--cropped", metavar="集", help="这一集里要裁掉字幕带的行, 裁了会少东西的, 列出来, 如 --cropped 2")
    p.add_argument("--orphans", nargs="*", metavar="话", help="frames/ 里哪一集都没用到的图; 后面跟话的名字只看那几话")
    p.add_argument("--apply", action="store_true", help="配合 --unshare: 真的改表; 配合 --orphans: 真的挪走 (不加只列出来)")
    p.add_argument("--band-top", type=float, default=common.BAND_TOP, help="字幕带上沿; 比较画面时只看它以上的部分")
    p.add_argument("--block", type=float, default=LIMIT, help="差得最大的那一小块比这个少, 才当作同一画面")
    p.add_argument("--quality", type=int, default=80)
    args = p.parse_args()

    if args.check:
        sys.exit(1 if check(common.ep_name(args.check), args.quality) else 0)
    elif args.where:
        where(common.ep_name(args.where))
    elif args.unshare:
        unshare(common.ep_name(args.unshare), args.band_top, args.block, args.quality, args.apply)
    elif args.orphans is not None:
        orphans([common.part_name(part) for part in args.orphans] or None, args.apply)
    elif args.cropped:
        exempt = [name for name, _ in check_script.load_tables(common.path(*check_script.STANDARD), (CROP_TABLE,))]
        cropped(common.ep_name(args.cropped), exempt)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
