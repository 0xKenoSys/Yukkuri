#!/usr/bin/env python3
"""起一张新的台词表: 把 OCR 表里选中的段落按先后拼在一起

用法:
    python3 tools/exports/merge_script.py 2 4:10-120 5:3-88
        -> script/ep02.csv  (第 2 集 = 第 4 话的 10-120, 接第 5 话的 3-88)

序号从 1 重编. 末尾几列 (原话 / 原序号 / 起 / 止 / 字色) 记着每句的出处, 供日后查对、补音频.
只用来起头: 目标表已经存在时不会动它 —— 表里手工删改的东西, 重拼一次就全没了.
要截图的话先跑 tools/frames/grab_frames.py, 这里会把 OCR 表里的"图片"列一并带过来.
"""
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def ep_name(x):
    """话的编号 -> 文件名前缀: 3 -> ep03, 4.1 -> ep04.1 (一话分成几个 P 时用 话.P)"""
    a, _, b = str(x).partition(".")
    return f"ep{int(a):02d}" + (f".{b}" if b else "")
COLUMNS = ["话数", "序号", "类型", "层", "说话人", "中文", "英文", "图片", "音频", "原话", "原序号", "起", "止", "字色"]


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    part = int(sys.argv[1])
    out = os.path.join(ROOT, "script", f"ep{part:02d}.csv")
    if os.path.exists(out):
        sys.exit(f"{os.path.relpath(out, ROOT)} 已经有了, 不覆盖. 确实要重拼, 请先把它挪走或删掉.")

    out_rows = []
    for spec in sys.argv[2:]:
        ep, _, rng = spec.partition(":")
        a, _, b = rng.partition("-")
        a, b = int(a), int(b or a)
        table = os.path.join(ROOT, "raw", "ocr", f"{ep_name(ep)}_ocr.csv")
        with open(table, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                no = int(row["序号"])
                if a <= no <= b:
                    out_rows.append({
                        "话数": part, "序号": len(out_rows) + 1, "类型": "",
                        "层": row.get("层", ""), "说话人": row.get("说话人", ""),
                        "中文": row.get("中文", ""), "英文": row.get("英文", ""),
                        "图片": row.get("图片", ""), "音频": row.get("音频", ""),
                        "原话": row["话数"], "原序号": no,
                        "起": row.get("起", ""), "止": row.get("止", ""), "字色": row.get("字色", ""),
                    })

    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(out_rows)
    print(f"{os.path.relpath(out, ROOT)}: {len(out_rows)} 句")


if __name__ == "__main__":
    main()
