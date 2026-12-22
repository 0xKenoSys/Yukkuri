"""量抖动、量亮度 (tools/frames/shake.py、light.py): 测断镜头、认抖和往一个方向走、建议取几帧、认慢慢在变的一段. 帧是现画的, 不碰视频"""
import unittest

import helper

try:
    import cv2
    import numpy as np
    import grab_frames
    import light
    import shake
except ImportError:                      # 这台机器没装 opencv, 这两个脚本本来也跑不了
    shake = light = None


def picture(shift=0, grey=60, box=240):
    """现画一帧 (高 200 宽 320, 画面里一个方块, 往右挪 shift 个像素), 交出字幕带以上的那一块 (和脚本里取到的一样)."""
    made = np.full((200, 320, 3), grey, np.uint8)
    made[40:100, 60 + shift:140 + shift] = box
    return grab_frames.picture(made)


@unittest.skipIf(shake is None, "没装 opencv-python")
class Shake(unittest.TestCase):

    def test_pieces(self):
        a, b = picture(), picture(grey=200, box=20)
        self.assertEqual(shake.pieces([a] * 5 + [b] * 5), [(0, 4), (5, 9)])
        self.assertEqual(shake.pieces([a] * 5), [(0, 4)])
        self.assertEqual(shake.pieces([picture(0), picture(4), picture(0)]), [(0, 2)])     # 抖一下不是换镜头

    def test_shaking_in_place(self):
        kind, often, hard = shake.judge([picture(4 * (k % 2)) for k in range(24)])           # 隔一帧回一次原位
        self.assertEqual(kind, shake.SHAKES)
        self.assertEqual(often, 1.0)
        self.assertGreater(hard, shake.HARD)

    def test_still_and_talking(self):
        self.assertIsNone(shake.judge([picture()] * 24)[0])
        # 只是偶尔动一下 (张嘴闭嘴): 动了的帧不到八成, 不算一直在抖
        self.assertIsNone(shake.judge([picture(4 if k % 4 == 0 else 0) for k in range(24)])[0])

    def test_moving_one_way_is_not_shaking(self):
        # 方块一帧往右走 4 个像素, 不回来: 每一帧都在动, 可是越走越远 —— 是摇镜头, 不是抖
        self.assertEqual(shake.judge([picture(4 * k) for k in range(24)])[0], shake.MOVES)

    def test_a_cut_is_not_a_shake(self):
        # 2026-12 第十一集出过的错: 取样跨进了下一个镜头, 把换镜头的那一下量了进去. 断开之后两段都是静的
        a, b = picture(), picture(grey=200, box=20)
        pictures = [a] * 8 + [b] * 8
        self.assertEqual([shake.judge(pictures[first:last + 1])[0] for first, last in shake.pieces(pictures)], [None, None])

    def test_too_short_to_tell(self):
        self.assertIsNone(shake.judge([picture(4 * (k % 2)) for k in range(shake.SHORTEST - 1)])[0])

    def test_frames_to_take(self):
        self.assertEqual([shake.frames_to_take(n) for n in (20, 8, 7, 5, 2, 1, 0)], [8, 8, 6, 4, 2, 0, 0])
        self.assertEqual(shake.loop_name("p11_0197a.webp", 8), "p11_0197a_loop.webp")
        self.assertEqual(shake.loop_name("p11_0233a.webp", 4), "p11_0233a_loop4.webp")

    def test_span_stays_inside_the_row(self):
        row = {"起": "00:00:10.000", "止": "00:00:12.000"}
        self.assertEqual(shake.span(row, 24.0), (242, 45))                 # 第 240 到 288 帧, 两头各让开两帧
        long = {"起": "00:00:10.000", "止": "00:00:20.000"}
        first, count = shake.span(long, 24.0)                              # 太长的: 正中 (第 360 帧) 前后各取一半
        self.assertEqual((first, count), (360 - shake.LONGEST // 2, shake.LONGEST))
        self.assertEqual(shake.span({"起": "00:00:10.000", "止": "00:00:10.100"}, 24.0)[1], 0)   # 让开两头就不剩了


@unittest.skipIf(light is None, "没装 opencv-python")
class Light(unittest.TestCase):

    def test_levels_and_away(self):
        pictures = [picture(grey=g, box=g) for g in (0, 10, 30)]
        self.assertEqual(light.levels(pictures), [0.0, 10.0, 30.0])
        self.assertEqual(light.away(pictures), [0.0, 10.0, 30.0])           # 从黑里淡入: 离头一帧多远就是亮度

    def test_ramps(self):
        up, down = [2.0 * k for k in range(12)], [22.0 - 3 * k for k in range(1, 8)]
        far = up + [22.0] * 6 + down
        self.assertEqual(light.ramps(far), [(0, 11), (17, 24)])             # 升上去, 停住, 再降下来: 两段
        self.assertEqual(light.ramps([5.0] * 20), [])

    def test_ramp_may_pause(self):
        # 每两帧才更新一次的动画: 升一步停一帧, 还是同一段
        far = [float(k // 2) * 2 for k in range(16)]
        self.assertEqual(light.ramps(far), [(1, 14)])

    def test_small_or_short_changes_are_not_listed(self):
        self.assertEqual(light.ramps([0.0, 0.5, 1.0, 1.5, 2.0, 2.5]), [])   # 前后只差 2.5
        self.assertEqual(light.ramps([0.0, 10.0, 20.0]), [])                # 只有三帧

    def test_run_cell(self):
        self.assertEqual(light.run_cell(58, 24.0), "29/83/83")              # 58 帧: 隔一帧取一帧
        self.assertEqual(light.run_cell(15, 24.0), "15/42/42")              # 短的逐帧取
        self.assertEqual(light.run_cell(40, 20.0), "40/50/50")


if __name__ == "__main__":
    unittest.main()
