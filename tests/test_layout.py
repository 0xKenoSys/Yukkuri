"""真仓库里的约定: 改名字、挪文件、调字幕带位置时, 这几条会先报出来"""
import glob
import os
import re
import unittest

import helper
import common


class Layout(unittest.TestCase):
    def test_player_shows_what_is_above_the_subtitle_band(self):
        """player/style.css 的 --keep 要等于 common.BAND_TOP"""
        with open(common.path("player", "style.css"), encoding="utf-8") as f:
            keep = re.search(r"--keep:\s*([\d.]+)", f.read())
        self.assertIsNotNone(keep, "style.css 里找不到 --keep")
        self.assertEqual(float(keep.group(1)), common.BAND_TOP)

    def test_script_tables(self):
        """台词表: 第一列叫"集"; "原话"是话的名字; "图片"是合规矩的截图名"""
        tables = sorted(glob.glob(common.path("script", "ep[0-9][0-9].csv")))
        self.assertTrue(tables)
        for table in tables:
            fields, rows = common.read_table(table)
            name = os.path.basename(table)
            self.assertEqual(fields[0], "集", name)
            for row in rows:
                where = f"{name} 序号 {row['序号']}"
                if row["原话"]:
                    self.assertRegex(row["原话"], f"^{common.PART.pattern}$", where)
                if row["图片"]:
                    self.assertRegex(row["图片"], f"^{common.FRAME.pattern}$", where)

    def test_ocr_tables(self):
        """OCR 表: 文件名是 <话>_ocr.csv, 第一列叫"话", 里面填的就是这一话的名字"""
        for table in sorted(glob.glob(common.path("raw", "ocr", "*.csv"))):
            name = os.path.basename(table)
            part = name[:-len("_ocr.csv")]
            self.assertRegex(part, f"^{common.PART.pattern}$", name)
            fields, rows = common.read_table(table)
            self.assertEqual(fields[0], "话", name)
            self.assertEqual({row["话"] for row in rows}, {part}, name)


if __name__ == "__main__":
    unittest.main()
