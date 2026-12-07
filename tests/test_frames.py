"""tools/frames/grab_frames.py: 只测"读表、算出该去哪截"的部分, 不碰视频"""
import unittest

import helper

try:
    import grab_frames
except ImportError:                      # 这台机器没装 opencv, 截图本来也跑不了
    grab_frames = None

OCR = ["话", "序号", "中文", "图片", "起", "止"]
SCRIPT = ["序号", "类型", "中文", "图片", "原话", "原序号", "起", "止"]


@unittest.skipIf(grab_frames is None, "没装 opencv-python")
class Sources(helper.TempRepo):
    def setUp(self):
        super().setUp()
        self.table("raw/ocr/p01_ocr.csv", OCR, [
            ["p01", "1", "甲", "p01_0001.webp", "00:00:10.000", "00:00:12.000"],
            ["p01", "2", "乙", "p01_0001.webp", "00:00:12.000", "00:00:14.000"],
        ])

    def test_where_each_image_comes_from(self):
        self.table("script/ep01.csv", SCRIPT, [
            # 用 p01_0001 的第一句 (OCR 序号 1) 已经从台词表里删掉了, 剩下的是 OCR 序号 2 这一句:
            # 仍然回 OCR 表里序号 1 的中点去截, 和当初是同一帧
            ["1", "", "乙", "p01_0001.webp", "p01", "2", "00:00:12.000", "00:00:14.000"],
            # 手工补的: 照这一行自己的 原话 / 起 / 止
            ["2", "画面", "", "p01_0002a.webp", "p01", "", "00:00:20.000", "00:00:24.000"],
            # 手工补的, 但出处没填全
            ["3", "画面", "", "p01_0002b.webp", "p01", "", "", ""],
            # 字卡没有图
            ["4", "字卡", "完", "", "", "", "", ""],
        ])
        self.assertEqual(grab_frames.sources("ep01"), {
            "p01_0001.webp": ("p01", 11.0),
            "p01_0002a.webp": ("p01", 22.0),
            "p01_0002b.webp": None,
        })

    def test_ranges(self):
        self.assertEqual(grab_frames.parse_ranges("41-43, 54"), {41, 42, 43, 54})


if __name__ == "__main__":
    unittest.main()
