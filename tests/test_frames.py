"""tools/frames/grab_frames.py: 只测"读表、算出该去哪截"和"两张图是不是同一帧"的部分, 不碰视频"""
import unittest

import helper

try:
    import cv2
    import numpy as np
    import grab_frames
except ImportError:                      # 这台机器没装 opencv, 截图本来也跑不了
    grab_frames = None

try:
    import loop
    loop.pillow()
except (ImportError, SystemExit):        # 没装 opencv 或者 Pillow, 动图做不了
    loop = None

OCR = ["话", "序号", "中文", "图片", "起", "止"]
SCRIPT = ["类型", "中文", "图片", "原话", "原序号", "起", "止"]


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
            ["", "乙", "p01_0001.webp", "p01", "2", "00:00:12.000", "00:00:14.000"],
            # 手工补的: 照这一行自己的 原话 / 起 / 止
            ["画面", "", "p01_0002a.webp", "p01", "", "00:00:20.000", "00:00:24.000"],
            # 手工补的, 但出处没填全
            ["画面", "", "p01_0002b.webp", "p01", "", "", ""],
            # 字卡没有图
            ["字卡", "完", "", "", "", "", ""],
        ])
        self.assertEqual(grab_frames.sources("ep01"), {
            "p01_0001.webp": ("p01", 11.0),
            "p01_0002a.webp": ("p01", 22.0),
            "p01_0002b.webp": None,
        })

    def test_loops_come_from_the_same_place(self):
        # 动图的出处和单帧的图是一个规矩, 只是从那一帧起连着取几帧
        self.table("script/ep01.csv", SCRIPT, [
            ["", "甲", "p01_0001_loop.webp", "p01", "1", "00:00:10.000", "00:00:12.000"],
            ["续", "甲", "p01_0001a_loop.webp", "p01", "", "00:00:12.500", "00:00:13.500"],
        ])
        self.assertEqual(grab_frames.sources("ep01"), {
            "p01_0001_loop.webp": ("p01", 11.0),
            "p01_0001a_loop.webp": ("p01", 13.0),
        })

    def test_runs_are_unfolded(self):
        # 连续帧: 表里一行, 每一帧各有各的文件名, 时间从"起"按"帧"里写的间隔往后推
        self.table("script/ep01.csv", SCRIPT + ["时长", "帧"], [
            ["", "甲", "p01_0001a.webp", "p01", "1", "00:00:10.000", "00:00:10.000", "", "3/200/150"],
        ])
        self.assertEqual(grab_frames.sources("ep01"), {
            "p01_0001a.webp": ("p01", 10.0),
            "p01_0001a_02.webp": ("p01", 10.2),
            "p01_0001a_03.webp": ("p01", 10.4),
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


@unittest.skipIf(loop is None, "没装 opencv-python 或 Pillow")
class Loop(unittest.TestCase):
    """动图: 连着几帧存成一张自己循环的 webp"""

    def frames(self, start=0):
        """现画一段抖动: 方块隔一帧回一次原位, 中间那一帧偏出去. start 是从这一段的第几帧取起."""
        offsets = [0, 5, 0, -4, 0, 6, 0, -3, 0, 2, 0, -6]
        return [SameFrame.frame(None, moved=offsets[start + k]) for k in range(loop.FRAMES)]

    def test_round_trip(self):
        data = loop.encode(self.frames(), 20, 80)
        back = loop.decode(data)
        self.assertEqual(len(back), loop.FRAMES)                                # 一帧不少
        self.assertEqual(back[0].shape, self.frames()[0].shape)
        self.assertGreater(float(np.abs(back[0].astype(int) - back[1]).mean()), 1)   # 帧和帧确实不一样: 存下来的是动的

    def test_distance(self):
        have = loop.decode(loop.encode(self.frames(), 20, 80))
        self.assertEqual(loop.distance(have, self.frames(), 80), 0)             # 同一段, 同一个压法
        self.assertGreater(loop.distance(have, self.frames(start=1), 80), 1)    # 出处记晚了一帧
        self.assertIsNone(loop.distance(have, None, 80))
        self.assertIsNone(loop.distance(have, self.frames()[:4], 80))           # 帧数不一样
        self.assertIsNone(loop.distance(None, self.frames(), 80))

    def test_take_stops_when_the_video_runs_out(self):
        class Cap:                                                              # 只剩 3 帧的片子
            left = 3
            def read(self):
                self.left -= 1
                return (self.left >= 0, "帧")
        self.assertIsNone(loop.take(Cap()))
        self.assertEqual(loop.take(Cap(), 3), ["帧"] * 3)


if __name__ == "__main__":
    unittest.main()
