"""找空当里没进表的字幕 (tools/frames/missed.py): 测认框上的字、认同一行字、归成段、挑哪些值得补. 帧是现画的, 不碰视频"""
import unittest

import helper

try:
    import cv2
    import numpy as np
    import missed
except ImportError:                      # 这台机器没装 opencv, 这个脚本本来也跑不了
    missed = None

BLUE, PURPLE = (150, 75, 60), (140, 85, 150)


def frame(words=(), box=BLUE, grey=60, dark=False):
    """现画一帧, 高 200 宽 320: 字幕带从第 148 行起, 框顶上一条亮线.
    words: 框上这几列各画一个字 (黑的描边, 白的芯);  box=None 不画框;  dark: 整条框暗着 (场景正从黑里淡入)."""
    made = np.full((200, 320, 3), grey, np.uint8)
    if box is not None:
        made[148:] = (20, 12, 15) if dark else box
        made[149] = (90, 80, 90) if dark else (235, 225, 235)
    for column in words:
        made[158:168, column:column + 10] = 0
        made[161:165, column + 3:column + 7] = 255
    return made


@unittest.skipIf(missed is None, "没装 opencv-python")
class Words(unittest.TestCase):

    def test_has_words(self):
        self.assertTrue(missed.has_words(frame(words=(20,))))             # 一个字也认得
        self.assertTrue(missed.has_words(frame(words=(20, 40, 60), box=PURPLE)))
        self.assertFalse(missed.has_words(frame()))                        # 空的框
        self.assertFalse(missed.has_words(frame(words=(20, 40), box=None)))  # 没有框: 画面上的黑东西不是字幕

    def test_dark_box_is_not_words(self):
        # 场景从黑里淡入: 整条框都暗, 上半截全是"黑点", 可最下面那一条也是 —— 不是字
        self.assertFalse(missed.has_words(frame(dark=True)))
        # 一团黑从上到下压在框上 (第十一集的黑影): 也不是字
        shadow = frame()
        shadow[120:200, 100:180] = 0
        self.assertFalse(missed.has_words(shadow))

    def test_same_words(self):
        a, b = missed.ink(frame(words=(20, 40))), missed.ink(frame(words=(20, 40), box=PURPLE, grey=200))
        self.assertTrue(missed.same_words(a, b))                           # 框的颜色、框后面的画面换了, 字没换
        self.assertFalse(missed.same_words(a, missed.ink(frame(words=(20, 40, 60, 80, 100)))))   # 话多出一截
        self.assertFalse(missed.same_words(a, missed.ink(frame())))


@unittest.skipIf(missed is None, "没装 opencv-python")
class Runs(unittest.TestCase):

    def setUp(self):
        self.empty, self.one, self.two = frame(), frame(words=(20, 40)), frame(words=(100, 120, 140))

    def test_runs(self):
        frames = [self.empty] * 3 + [self.one] * 5 + [self.two] * 4 + [self.empty] * 2
        self.assertEqual(missed.runs(frames), [(3, 7), (8, 11)])          # 字换了另起一段
        self.assertEqual(missed.runs([self.one] * 4), [(0, 3)])           # 到头还有字
        self.assertEqual(missed.runs([self.empty] * 4), [])

    def test_skipped_frames_end_a_run(self):
        # 第 5、6 帧是 OCR 表里已经有的时间: 不看, 一段到它为止
        self.assertEqual(missed.runs([self.one] * 10, skip={5, 6}), [(0, 4), (7, 9)])

    def test_pick(self):
        frames = [self.one] * 6 + [self.empty] * 3 + [self.two] * 6 + [self.empty] * 3 + [frame(words=(200,))] * 2
        # 和前一行的字一样的不列 (前一句的字幕多留了几帧); 只闪了两帧的不列
        self.assertEqual(missed.pick(frames, [self.one]), [(9, 14)])
        self.assertEqual(missed.pick(frames, []), [(0, 5), (9, 14)])
        self.assertEqual(missed.pick(frames, [self.empty]), [(0, 5), (9, 14)])   # 邻居的框是空的: 没有字可比

    def test_covered(self):
        # 从第 24 帧起的 48 帧 (每秒 24 帧: 1 秒到 3 秒), OCR 表里有 2.0 到 2.5 秒这一句, 前后各让 0.25 秒
        skip = missed.covered([(2.0, 2.5)], 24, 48, 24.0)
        self.assertEqual((min(skip), max(skip)), (18, 42))                 # 1.75 秒到 2.75 秒
        self.assertEqual(missed.covered([], 24, 48, 24.0), set())


if __name__ == "__main__":
    unittest.main()
