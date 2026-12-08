"""tools/common.py: 命名、时间、读写表"""
import os
import unittest

import helper
import common


class Names(unittest.TestCase):
    def test_part_name(self):
        self.assertEqual(common.part_name("p03"), "p03")
        self.assertEqual(common.part_name("p04-1"), "p04-1")
        for bad in ("3", "4.1", "ep03", "p4", "p04.1", "p04-"):
            with self.assertRaises(SystemExit, msg=bad):
                common.part_name(bad)

    def test_ep_name(self):
        self.assertEqual(common.ep_name(2), "ep02")
        self.assertEqual(common.ep_name("12"), "ep12")

    def test_frame_name_and_path(self):
        self.assertEqual(common.frame_name("p04-1", 75), "p04-1_0075.webp")
        self.assertEqual(common.frame_name("p04-1", 122, "a"), "p04-1_0122a.webp")
        self.assertTrue(common.frame_path("p04-1_0122a.webp").endswith(os.path.join("frames", "p04-1", "p04-1_0122a.webp")))
        with self.assertRaises(SystemExit):
            common.frame_path("ep03_0029.webp")

    def test_loop_names(self):
        for name in ("p06_0023_loop.webp", "p06_0022a_loop.webp", "p06_0236_loop6.webp"):   # 动图: 末尾带 _loop, 后面可以跟帧数
            self.assertTrue(common.is_loop(name), name)
            self.assertTrue(common.frame_path(name).endswith(os.path.join("frames", "p06", name)))
        for name in ("p06_0023.webp", "p06_0022a.webp", "p06_0023_loop.png", "随便.webp"):
            self.assertFalse(common.is_loop(name), name)


class Time(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(common.parse_ts("00:09:11.5"), 551.5)
        self.assertEqual(common.parse_ts("9:11"), 551.0)
        self.assertEqual(common.parse_ts("71.5"), 71.5)

    def test_format_round_trip(self):
        for text in ("00:00:00.000", "00:06:07.300", "01:02:03.250"):
            self.assertEqual(common.fmt_ts(common.parse_ts(text)), text)

    def test_midpoint(self):
        self.assertEqual(common.midpoint({"起": "00:00:10.000", "止": "00:00:13.000"}), 11.5)


class Tables(helper.TempRepo):
    def test_round_trip(self):
        file = self.table("t.csv", ["序号", "中文"], [["1", "你好，世界"], ["2", "带,逗号"]])
        fields, rows = common.read_table(file)
        self.assertEqual(fields, ["序号", "中文"])
        self.assertEqual(rows, [{"序号": "1", "中文": "你好，世界"}, {"序号": "2", "中文": "带,逗号"}])

    def test_file_format(self):
        """带 BOM 的 UTF-8, LF 换行"""
        file = self.table("t.csv", ["a"], [["1"]])
        with open(file, "rb") as f:
            raw = f.read()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", raw)


if __name__ == "__main__":
    unittest.main()
