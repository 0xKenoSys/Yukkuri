#!/usr/bin/env python3
"""起一张新的台词表: 把 OCR 表里选中的段落按先后拼在一起

用法:
    python3 tools/exports/merge_script.py 2 p04-1:75-131 p04-1:137-217 p04-2:53-200
        -> script/ep02.csv  (第 2 集 = 第 4 话 P1 的 75-131、137-217, 接 P2 的 53-200)

表里不另编序号: 指认某一行, 用它在文件里的行号. 末尾几列 (原话 / 原序号 / 起 / 止 / 字色) 记着每句的出处, 供日后查对、补图、补音频.
只用来起头: 目标表已经存在时不会动它 —— 表里手工删改的东西, 重拼一次就全没了.
要截图的话先跑 tools/frames/grab_frames.py, 这里会把 OCR 表里的"图片"列一并带过来.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common

COLUMNS = ["集", "类型", "层", "说话人", "中文", "英文", "图片", "音频", "时长", "原话", "原序号", "起", "止", "字色", "帧", "备注"]


def merge(ep_number, specs):
    """specs 是 ["p04-1:75-131", "p04-2:53", ...] -> 台词表的行"""
    out_rows = []
    for spec in specs:
        part, _, span = spec.partition(":")
        part = common.part_name(part)
        first, _, last = span.partition("-")
        first, last = int(first), int(last or first)
        _, rows = common.read_table(common.ocr_path(part))
        for row in rows:
            number = int(row["序号"])
            if first <= number <= last:
                out_rows.append({
                    "集": ep_number, "类型": "",
                    "层": row.get("层", ""), "说话人": row.get("说话人", ""),
                    "中文": row.get("中文", ""), "英文": row.get("英文", ""),
                    "图片": row.get("图片", ""), "音频": row.get("音频", ""), "时长": "",
                    "原话": part, "原序号": number,
                    "起": row.get("起", ""), "止": row.get("止", ""), "字色": row.get("字色", ""), "帧": "", "备注": "",
                })
    return out_rows


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    ep_number = int(sys.argv[1])
    out = common.script_path(common.ep_name(ep_number))
    if os.path.exists(out):
        sys.exit(f"{os.path.relpath(out, common.ROOT)} 已经有了, 不覆盖. 确实要重拼, 请先把它挪走或删掉.")
    rows = merge(ep_number, sys.argv[2:])
    common.write_table(out, COLUMNS, rows)
    print(f"{os.path.relpath(out, common.ROOT)}: {len(rows)} 句")


if __name__ == "__main__":
    main()
