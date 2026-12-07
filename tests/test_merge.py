"""tools/exports/merge_script.py: 从 OCR 表拼出台词表"""
import unittest

import helper
import merge_script

OCR = ["话", "序号", "层", "说话人", "中文", "英文", "图片", "音频", "起", "止", "字色"]


class Merge(helper.TempRepo):
    def setUp(self):
        super().setUp()
        self.table("raw/ocr/p01_ocr.csv", OCR, [
            ["p01", n, "", "", f"第一话第{n}句", "", f"p01_000{n}.webp", "", f"00:00:0{n}.000", f"00:00:0{n}.500", "白"]
            for n in range(1, 6)])
        self.table("raw/ocr/p02-1_ocr.csv", OCR, [
            ["p02-1", n, "", "", f"第二话第{n}句", "", "", "", "00:01:00.000", "00:01:02.000", "橙"]
            for n in range(1, 4)])

    def test_pick_and_join(self):
        rows = merge_script.merge(2, ["p01:2-3", "p02-1:1"])
        self.assertEqual([r["中文"] for r in rows], ["第一话第2句", "第一话第3句", "第二话第1句"])
        self.assertEqual([r["序号"] for r in rows], [1, 2, 3])                 # 序号从 1 重编
        self.assertEqual([r["原话"] for r in rows], ["p01", "p01", "p02-1"])   # 出处记下来
        self.assertEqual([r["原序号"] for r in rows], [2, 3, 1])
        self.assertEqual(rows[0]["图片"], "p01_0002.webp")                      # 截图的文件名带过来
        self.assertEqual(rows[0]["起"], "00:00:02.000")
        self.assertTrue(all(r["集"] == 2 for r in rows))
        self.assertEqual(list(rows[0]), merge_script.COLUMNS)

    def test_single_number(self):
        self.assertEqual(len(merge_script.merge(1, ["p01:4"])), 1)

    def test_bad_part_name(self):
        with self.assertRaises(SystemExit):
            merge_script.merge(1, ["4.1:1-2"])


if __name__ == "__main__":
    unittest.main()
