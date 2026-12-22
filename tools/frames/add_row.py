#!/usr/bin/env python3
"""手工补一行: 起名、插进台词表、截图, 一步做完

用法 (行号 = 这一行在文件里是第几行, 表头是第 1 行; --after 1 就是插在最前面):
    python3 tools/frames/add_row.py 5 --after 154 --at 00:11:07.310 --kind 画面 --ms 1000
        第 5 集第 154 行后面插一行"画面": 截 11:07.310 那一帧 ("起""止"都填它), 停 1 秒.
    python3 tools/frames/add_row.py 5 --after 90 --from 00:07:25.750 --to 00:07:26.400 --text "“诶”"
        补一句 OCR 漏掉的台词: "起""止"照填, 图截在两者正中.
    python3 tools/frames/add_row.py 5 --after 213 --from 00:16:30.100 --to 00:16:32.000 --kind 续 --ms 1900
        补一行"续": 不给 --text, "中文"就照抄它上面那一行的.
    python3 tools/frames/add_row.py 5 --after 240 --at 00:16:21.292 --kind 画面 --run 9/208/208 --ms 800
        补一段连续帧: "帧"照填, 各帧都截出来.
加 --dry 只说打算怎么做, 不动表, 不截图.

做的就是 docs/开发手册.md「手工补一行」的头两步, 规矩也是那里的:
    图片名    它上面最近一句的图片名 (同一话的) 加一个字母; a、b、c ... 里挑头一个没人用的, 26 个用完了接着 aa、ab.
              字母只求不重名, 不表示先后. 上面没有同一话的图 (插在一集最前面), 就用下面那一句的序号减一.
    出处      "原话"填这一话 (不给 --part 就照上面那一行的), "起""止"填给的时间.
    截图      不另挑时间: 表写好之后照 --fill 的规矩截 (出处的正中), 所以截出来的和 check_frames.py --check 认的是同一帧.
一次补好几行的, 从下往上补: 插了一行, 它下面各行的行号都加一.
挑时间可以先跑 cuts.py, 它把一段里画面和字幕在哪变了列出来.
"""
import argparse
import glob
import itertools
import os
import string
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common

KINDS = ("", "画面", "整帧", "续")


def letters():
    """a, b, ..., z, aa, ab, ..., zz"""
    one = string.ascii_lowercase
    return itertools.chain(one, (a + b for a in one for b in one))


def taken_names():
    """已经有人用的 (话, 序号, 字母): 各集台词表里填着的, 加上 frames/ 里现成的. 动图、连续帧各帧都算在它那个字母上."""
    names = [os.path.basename(f) for f in glob.glob(common.path("frames", "*", "*.webp"))]
    for table in glob.glob(common.path("script", "ep[0-9][0-9].csv")):
        names += [row.get("图片") or "" for row in common.read_table(table)[1]]
    found = (common.FRAME.fullmatch(name) for name in names)
    return {(m.group(1), int(m.group(2)), m.group(3)) for m in found if m}


def name_for(rows, at, part, taken):
    """插在 rows[at] 前面的这一行, 图片该叫什么 (不带扩展名)."""
    def number(candidates):
        for row in candidates:
            m = common.FRAME.fullmatch(row.get("图片") or "")
            if m and m.group(1) == part:
                return int(m.group(2))
    above, below = number(reversed(rows[:at])), number(rows[at:])
    base = above if above is not None else max(0, below - 1) if below is not None else 0
    letter = next(s for s in letters() if (part, base, s) not in taken)
    return common.frame_name(part, base, letter)[:-len(".webp")]


def add(ep, after, start, end, kind="", text=None, ms="", color="", run="", part="", dry=False, grab=True, note=""):
    """在 ep 的第 after 行后面插一行, 返回 (新行的行号, 新行). 填得不对就停下, 什么都不动.
    grab=False 只改表不截图 (测试用)."""
    table = common.script_path(ep)
    fields, rows = common.read_table(table)
    at = after - 1                                   # 新行在 rows 里的位置: 第 after 行是 rows[after - 2]
    if not 0 <= at <= len(rows):
        sys.exit(f"--after 要在 1 到 {len(rows) + 1} 之间 (这张表到第 {len(rows) + 1} 行为止)")
    if kind not in KINDS:
        sys.exit(f'--kind 只能是 画面 / 整帧 / 续, 或者不给 (普通台词), 给的是"{kind}"')
    if common.parse_ts(start) > common.parse_ts(end):
        sys.exit("起不能晚于止")
    above = rows[at - 1] if at else {}
    part = common.part_name(part or above.get("原话") or (rows[0].get("原话") if rows else "") or "")
    if text is None:
        text = above.get("中文", "") if kind == "续" else ""
    if not text and kind in ("", "续"):
        sys.exit('带台词的行要给 --text ("续"不给就照抄上一行, 可上一行也是空的)')

    cells = {"集": str(int(ep[2:])), "类型": kind, "中文": text, "图片": name_for(rows, at, part, taken_names()) + ".webp",
             "时长": str(ms or ""), "原话": part, "起": common.fmt_ts(common.parse_ts(start)),
             "止": common.fmt_ts(common.parse_ts(end)), "字色": color, "帧": run, "备注": note}
    missing = [k for k, v in cells.items() if v and k not in fields]
    if missing:
        sys.exit(f"这张表里没有这几列: {'、'.join(missing)}")
    row = {k: cells.get(k, "") for k in fields}
    wrong = common.run_problem(row)
    if wrong:
        sys.exit(wrong)

    if grab or dry:                                  # 先看这个时间截不截得到, 截不到就不动表
        import grab_frames
        if grab_frames.read_frame(grab_frames.open_video(part), common.midpoint(row)) is None:
            sys.exit(f"{part} 里读不到这个时间的帧: {common.fmt_ts(common.midpoint(row))}")
    if not dry:
        rows.insert(at, row)
        common.write_table(table, fields, rows)
        if grab:
            grab_frames.fill(ep, 80)
    return after + 1, row


def main():
    p = argparse.ArgumentParser(description="手工补一行. 见文件开头.")
    p.add_argument("ep", help="第几集, 如 5")
    p.add_argument("--after", type=int, required=True, help="插在第几行后面 (文件里的行号; 1 = 最前面)")
    p.add_argument("--at", help="只截一帧的画面: 这一帧的时间, 起止都填它")
    p.add_argument("--from", dest="start", help="这一句在原片里从哪")
    p.add_argument("--to", dest="end", help="到哪")
    p.add_argument("--kind", default="", help="类型: 画面 / 整帧 / 续; 不给是普通台词")
    p.add_argument("--text", help='"中文"填什么')
    p.add_argument("--ms", help='"时长": 停多少毫秒')
    p.add_argument("--color", default="", help='"字色"')
    p.add_argument("--run", default="", help='"帧": 连续帧, 如 9/208/208 (要和 --at 一起用)')
    p.add_argument("--note", default="", help='"备注": 给人看的一句话, 如这段连续帧的节拍是怎么定的')
    p.add_argument("--part", default="", help="哪一话; 不给就照上面那一行的")
    p.add_argument("--dry", action="store_true", help="只说打算怎么做, 不动表, 不截图")
    args = p.parse_args()
    if bool(args.at) == bool(args.start and args.end):
        sys.exit("时间给一种: --at 一个时间, 或者 --from 和 --to 两个")
    start, end = (args.at, args.at) if args.at else (args.start, args.end)
    number, row = add(common.ep_name(args.ep), args.after, start, end, args.kind, args.text, args.ms, args.color,
                      args.run, args.part, args.dry, note=args.note)
    shown = "  ".join(f"{k}={row[k]}" for k in ("类型", "中文", "图片", "时长", "原话", "起", "止", "帧", "备注") if row.get(k))
    print(("打算插成" if args.dry else "已插成") + f"第 {number} 行: {shown}")


if __name__ == "__main__":
    main()
