"""字幕带那一截里有什么 (tools/frames/band.py): 认字幕框的上沿、认压在框上的东西、认没框时那一截空不空. 帧是现画的, 不碰视频"""
import unittest

import helper
import common

try:
    import cv2
    import numpy as np
    import band
except ImportError:                      # 这台机器没装 opencv, 这个脚本本来也跑不了
    band = None

PURPLE, BLUE, CYAN = (140, 85, 150), (150, 75, 60), (200, 180, 100)      # 各话字幕框的颜色 (蓝、绿、红的顺序)


def frame(grey=60, box=None, over=None, low=False):
    """现画一帧, 高 200 宽 320: 字幕带从第 148 行起.
    box:  底下画一个这种颜色的字幕框, 顶上一条亮线 (各话的框都是这样)
    over: (从哪一列, 到哪一列) 这一段画一块黑的, 从画面一直伸进框里, 把亮线挡住 (伸进框里的手)
    low:  字幕带那一截里画上竖条 (整幅的画面、骰子板的下半截)"""
    made = np.full((200, 320, 3), grey, np.uint8)
    if low:
        made[150:, 20:300:8] = 255 - grey
        made[150:, 21:300:8] = 255 - grey
    if box is not None:
        made[148:] = box
        made[149] = (235, 225, 235)
    if over is not None:
        made[120:185, over[0]:over[1]] = 0
    return made


@unittest.skipIf(band is None, "没装 opencv-python")
class Band(unittest.TestCase):

    def test_box_of_any_colour(self):
        # 认的是上沿那条亮线, 不是颜色: 紫的、蓝的、青的框都认得, 框后面是黑是白也一样
        for colour in (PURPLE, BLUE, CYAN):
            for grey in (0, 60, 250):
                self.assertTrue(band.has_box(frame(grey, box=colour)), (colour, grey))
                self.assertEqual(band.what(frame(grey, box=colour)), band.BOXED)

    def test_no_box(self):
        self.assertFalse(band.has_box(frame()))
        self.assertFalse(band.has_box(frame(grey=250)))            # 白底的骰子板
        purple = frame()
        purple[:] = PURPLE                                          # 整幅都是框的颜色, 可没有那条亮线: 不是字幕框
        self.assertFalse(band.has_box(purple))

    def test_something_over_the_box(self):
        # 一只手从画面伸进框里, 挡掉亮线的四分之一: 框还在, 上沿缺了一截
        hand = frame(box=BLUE, over=(120, 200))
        self.assertTrue(band.has_box(hand))
        self.assertAlmostEqual(band.top_line(hand), 0.75)
        self.assertEqual(band.what(hand), band.COVERED)
        self.assertTrue(band.needs_whole(hand))
        # 挡掉一大半的 (板子盖住了框): 算没有框
        self.assertFalse(band.has_box(frame(box=BLUE, over=(40, 300))))

    def test_without_a_box_is_there_a_picture(self):
        self.assertEqual(band.what(frame()), band.EMPTY)           # 空场景: 那一截里什么都没有
        self.assertEqual(band.what(frame(grey=0)), band.EMPTY)     # 黑场
        self.assertEqual(band.what(frame(low=True)), band.PICTURE) # 整幅的画面: 那一截是画的一部分
        self.assertTrue(band.needs_whole(frame(low=True)))
        self.assertFalse(band.needs_whole(frame()))
        self.assertFalse(band.needs_whole(frame(box=PURPLE)))      # 有框的: 裁掉只少了框

    def test_detail(self):
        self.assertEqual(band.detail(frame()), 0)
        self.assertEqual(band.detail(frame(box=PURPLE)), 0)        # 空的框
        self.assertGreater(band.detail(frame(low=True)), band.DENSE)

    def test_gradient_is_not_a_picture(self):
        # 从左到右慢慢变亮的底 (第九集板子下面那一条): 每一步都小, 不算细节
        made = frame()
        made[148:] = np.linspace(40, 160, 320).astype(np.uint8)[None, :, None]
        self.assertEqual(band.what(made), band.EMPTY)


if __name__ == "__main__":
    unittest.main()
