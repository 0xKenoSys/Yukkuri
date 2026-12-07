"""tools/frames/grab_frames.py: 只测"读表、算出该去哪截"和"两张图是不是同一帧"的部分, 不碰视频"""
import unittest

import helper

try:
    import cv2
    import numpy as np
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


@unittest.skipIf(grab_frames is None, "没装 opencv-python")
class SameFrame(unittest.TestCase):
    """--check 靠这两样认: 现有的图和重截出来的, 是不是同一帧"""

    def frame(self, moved=0):
        """现画一帧: 底上一片斜纹, 中间一个方块. moved 把方块往右挪几个像素 (动作里的下一帧)."""
        y, x = np.mgrid[0:120, 0:160]
        picture = np.zeros((120, 160, 3), np.uint8)
        picture[..., 0] = (x + y) % 256
        picture[40:80, 30 + moved:70 + moved] = (40, 200, 240)
        return picture

    def stored(self, picture):
        """存进 frames/ 再读出来的样子: 压过一遍 webp."""
        _, data = cv2.imencode(".webp", picture, [cv2.IMWRITE_WEBP_QUALITY, 80])
        return cv2.imdecode(data, cv2.IMREAD_COLOR)

    def test_distance(self):
        have = self.stored(self.frame())
        self.assertEqual(grab_frames.distance(have, self.frame(), 80), 0)             # 同一帧, 同一个压法
        self.assertGreater(grab_frames.distance(have, self.frame(moved=6), 80), 1)    # 动作里的下一帧
        self.assertIsNone(grab_frames.distance(None, self.frame(), 80))
        self.assertIsNone(grab_frames.distance(have, None, 80))
        self.assertIsNone(grab_frames.distance(have[:60], self.frame(), 80))          # 尺寸不一样

    def test_clearly_better(self):
        better = grab_frames.clearly_better
        self.assertEqual(better(0.0, {}), 0)                                  # 一模一样, 用不着看别的帧
        self.assertEqual(better(3.1, {-1: 0.0, 1: 4.2}), -1)                  # 表里记晚了一帧
        self.assertEqual(better(2.6, {-1: 3.9, 1: 1.5, 2: 4.0}), 1)           # 换了机器压法不同, 仍然看得出记早了一帧
        self.assertEqual(better(1.9, {-1: 1.88, 1: 1.93, 2: 1.9}), 0)         # 画面没动, 几帧都一样: 不算记错


if __name__ == "__main__":
    unittest.main()
