#!/usr/bin/env python3
"""把 OCR 表里选中的段落按先后拼成一张台词表

用法:
    python merge_script.py 1 3:29-194 2:68-237
        -> script/ep01.csv  (第 1 集 = 第 3 话的 29-194, 接第 2 话的 68-237)

序号从 1 重编. 末尾几列(原话/原序号/起/止/字色)记着每句的出处, 供日后查对、补音频.
注意: 会整张覆盖目标表. 表里手改过台词之后不要再跑.
"""
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COLUMNS = ["话数", "序号", "层", "说话人", "中文", "英文", "图片", "音频", "原话", "原序号", "起", "止", "字色"]


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    part = int(sys.argv[1])
    out_rows = []
    for spec in sys.argv[2:]:
        ep, _, rng = spec.partition(":")
        a, _, b = rng.partition("-")
        a, b = int(a), int(b or a)
        table = os.path.join(ROOT, "raw", "ocr", f"ep{int(ep):02d}_ocr.csv")
        with open(table, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                no = int(row["序号"])
                if a <= no <= b:
                    out_rows.append({
                        "话数": part, "序号": len(out_rows) + 1,
                        "层": row.get("层", ""), "说话人": row.get("说话人", ""),
                        "中文": row.get("中文", ""), "英文": row.get("英文", ""),
                        "图片": row.get("图片", ""), "音频": row.get("音频", ""),
                        "原话": row["话数"], "原序号": no,
                        "起": row.get("起", ""), "止": row.get("止", ""), "字色": row.get("字色", ""),
                    })
    out = os.path.join(ROOT, "script", f"ep{part:02d}.csv")
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(out_rows)
    print(f"{os.path.relpath(out, ROOT)}: {len(out_rows)} 句")


if __name__ == "__main__":
    main()
