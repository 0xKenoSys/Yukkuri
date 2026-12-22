#!/usr/bin/env python3
"""手工补好几行: 照一张清单, 从下往上一行行交给 add_row.py

用法:
    python3 tools/frames/add_rows.py 11 清单.csv --dry     只说打算怎么补, 不动表, 不截图
    python3 tools/frames/add_rows.py 11 清单.csv           照清单补进第 11 集, 末了把图一次截齐

清单是一张 csv, 表头如下, 一行补一行, 从上往下照成品里的先后写:
    行后,时刻,起,止,类型,中文,时长,字色,帧,备注
    19,,00:01:32.958,00:01:36.583,画面,,3600,,,空当里稳住的画面; 时长照原
    92,00:09:15.750,,,整帧,,800,,,骰子板多出一行的那一步; 时长估 (原片 1000)
    99,,00:09:53.959,00:09:54.700,,“…………”,,白,,OCR 漏的
  行后        插在第几行后面. 是动手之前表里的行号, 整张清单都照同一张表写, 不用自己算"上面插了几行之后它变成第几行".
              几行写了同一个"行后"的, 补完照清单里的先后排.
  时刻        只截一帧的, 填这一帧的时间 ("起""止"空着);  起、止  有头有尾的, 填这两格 ("时刻"空着).
  其余各格    同 add_row.py 的 --kind、--text、--ms、--color、--run、--note.

和一条一条敲 add_row.py 比, 多管三件事 (都是 2026-12 做第十一集时现写的脚本出过的错):
    从下往上     插了一行, 它下面各行的行号都加一. 这里先插"行后"最大的, 上面的行号始终是清单里写的那个.
    "续"的字     add_row.py 补"续"不给字时照抄上一行. 从下往上插的时候, 它上面那一行还不是最后的样子 (上面的还没插进来),
                 抄到的会是别的句子. 所以清单里"续"和台词的"中文"都要写明, 空着的不收.
    要么全补     先把整张清单查一遍 (格子填得对不对、时间读不读得到帧), 有一处不对就一行都不补; 补到半路出了错, 表恢复原样.
"备注"一格写这一行的依据 (这一帧为什么取在这里、"时长"是照原片填的还是估的), 它跟着进表; 所以清单用完不用留.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import add_row
import common

COLUMNS = ["行后", "时刻", "起", "止", "类型", "中文", "时长", "字色", "帧", "备注"]


def read_list(file):
    """读清单 -> [{列名: 值}, ...], 每一项另记着"第" (它在清单文件里是第几行). 表头不对就停下."""
    fields, items = common.read_table(file)
    unknown = [f for f in fields or [] if f not in COLUMNS]
    if unknown or "行后" not in (fields or []):
        sys.exit(f"清单的表头要是: {','.join(COLUMNS)} (用不到的列可以不写)" + (f"; 不认识的列: {'、'.join(unknown)}" if unknown else ""))
    for n, item in enumerate(items, 2):
        for column in COLUMNS:
            item[column] = (item.get(column) or "").strip()
        item["第"] = n
    return items


def problems(items, lines):
    """清单里填得不对的地方 -> 每处一句话 (没有就是空的). lines: 表现在到第几行为止.
    只查清单自己看得出来的; 图片名、"帧"和各格配不配, 留给 add_row.py 在真插的时候查."""
    found = []
    for item in items:
        where = f'清单第 {item["第"]} 行'
        if not item["行后"].isdigit() or not 1 <= int(item["行后"]) <= lines:
            found.append(f'{where}: "行后"要是 1 到 {lines} 之间的行号, 写的是"{item["行后"]}"')
        if bool(item["时刻"]) == bool(item["起"] and item["止"]) or bool(item["起"]) != bool(item["止"]):
            found.append(f'{where}: 时间给一种: 填"时刻", 或者"起""止"两格都填')
        if item["类型"] not in add_row.KINDS:
            found.append(f'{where}: "类型"只能是 画面 / 整帧 / 续, 或者空着 (普通台词), 写的是"{item["类型"]}"')
        elif item["类型"] in ("", "续") and not item["中文"]:
            found.append(f'{where}: {"续" if item["类型"] else "台词"}的"中文"要在清单里写明'
                         + (" (从下往上插, 它上面那一行这时候还不是最后的样子, 不能照抄)" if item["类型"] else ""))
        if item["帧"] and not item["时刻"]:
            found.append(f'{where}: 填了"帧"的行要给"时刻" (第一帧的时间)')
    return found


def order(items):
    """照什么先后去插 -> 清单各项的序号. "行后"大的先插; 同一个"行后"的, 清单里靠后的先插 (它们都插在同一行后面, 后插的在上)."""
    return sorted(range(len(items)), key=lambda k: (int(items[k]["行后"]), k), reverse=True)


def landing(items):
    """全补完之后, 清单各项各落在第几行 -> 行号, 顺序同清单. 一项的行号 = 它的"行后" + 1 + 排在它上面的有几项."""
    above = sorted(range(len(items)), key=lambda k: (int(items[k]["行后"]), k))
    lines = [0] * len(items)
    for before, k in enumerate(above):
        lines[k] = int(items[k]["行后"]) + 1 + before
    return lines


def add_all(ep, items, dry=False, grab=True):
    """照清单补. 返回补成的各行, 顺序同清单. 清单有不对的地方、或者补到半路出了错, 表不变.
    dry 只试不补. grab=False 不碰原片: 不查时间读不读得到帧, 也不截图 (测试用)."""
    table = common.script_path(ep)
    fields, rows = common.read_table(table)
    wrong = problems(items, len(rows) + 1)
    if wrong:
        sys.exit("\n".join(wrong) + "\n一行都没有补.")
    made = [None] * len(items)
    trials = [True] if dry else [True, False] if grab else [False]         # 先整张清单试一遍 (不动表), 都过了再真插
    try:
        for trial in trials:
            for k in order(items):
                item = items[k]
                start, end = (item["时刻"], item["时刻"]) if item["时刻"] else (item["起"], item["止"])
                _, made[k] = add_row.add(ep, int(item["行后"]), start, end, item["类型"], item["中文"], item["时长"], item["字色"],
                                         item["帧"], dry=trial, grab=False, note=item["备注"])
    except SystemExit as stop:
        common.write_table(table, fields, rows)
        sys.exit(f"{stop}\n表已恢复原样, 一行都没有补.")
    if grab and not dry:
        import grab_frames
        grab_frames.fill(ep, 80)
    return made


def main():
    p = argparse.ArgumentParser(description="照一张清单手工补好几行. 见文件开头.")
    p.add_argument("ep", help="第几集, 如 11")
    p.add_argument("list", help="清单 (csv)")
    p.add_argument("--dry", action="store_true", help="只说打算怎么补, 不动表, 不截图")
    args = p.parse_args()
    ep = common.ep_name(args.ep)
    items = read_list(args.list)
    made = add_all(ep, items, args.dry)
    print(f"{ep}: " + ("打算补" if args.dry else "已补") + f" {len(items)} 行")
    for item, line, row in zip(items, landing(items), made):
        shown = "  ".join(f"{k}={row[k]}" for k in ("类型", "中文", "图片", "时长", "起", "止", "帧") if row.get(k))
        print(f'  清单第 {item["第"]} 行 -> 第 {line} 行  {shown}')
    if args.dry:
        print("图片名是照现在的表起的; 真补的时候几行抢同一个序号的, 字母会往后排.")

if __name__ == "__main__":
    main()
