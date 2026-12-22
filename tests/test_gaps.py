"""找空当里没进表的画面 (tools/frames/gaps.py): 测算空当、认稳住的画面、挑哪些值得补. 帧是现画的, 不碰视频. 认字幕框的测试在 test_band.py"""
import unittest

import helper
import common

try:
    import cv2
    import numpy as np
    import cuts
    import gaps
except ImportError:                      # 这台机器没装 opencv, 这个脚本本来也跑不了
    gaps = None

COLS = ["集", "类型", "中文", "图片", "时长", "原话", "原序号", "起", "止", "字色", "帧"]


def rows(*lines):
    """(原话, 起, 止[, 帧]) 一行行 -> 记了"行"的表行"""
    made = [dict(dict.fromkeys(COLS, ""), 原话=l[0], 起=l[1], 止=l[2], 帧=l[3] if len(l) > 3 else "") for l in lines]
    return common.number_lines(made)


@unittest.skipIf(gaps is None, "没装 opencv-python")
class Gaps(unittest.TestCase):
    """相邻两行之间隔了多久"""

    def test_gap_between_rows(self):
        found = gaps.gaps(rows(("p09", "00:00:01.000", "00:00:02.000"), ("p09", "00:00:05.000", "00:00:06.000"),
                               ("p09", "00:00:06.500", "00:00:07.000")))
        self.assertEqual(found, [(2, "p09", 2.0, 5.0)])           # 第 2 行后面空了 3 秒; 第 3 行后面只有半秒, 不算

    def test_other_part_is_not_a_neighbour(self):
        # 一集由几话拼成的, 换话的地方时间对不上, 不是空当
        self.assertEqual(gaps.gaps(rows(("p03", "00:00:01.000", "00:00:02.000"), ("p02", "00:09:00.000", "00:09:01.000"))), [])

    def test_rows_without_source_are_skipped(self):
        # 字卡没有出处, 夹在中间不挡着两边算空当; 行号仍是前一行在文件里的行号
        found = gaps.gaps(rows(("p09", "00:00:01.000", "00:00:02.000"), ("", "", ""), ("p09", "00:00:05.000", "00:00:06.000")))
        self.assertEqual(found, [(2, "p09", 2.0, 5.0)])

    def test_run_ends_at_its_last_frame(self):
        # 连续帧的"起""止"都是第一帧; 它占到最后一帧为止: 10 帧, 隔 200 毫秒, 结束在 1.8 秒之后
        found = gaps.gaps(rows(("p09", "00:00:01.000", "00:00:01.000", "10/200/200"), ("p09", "00:00:05.000", "00:00:06.000")))
        self.assertEqual(found, [(2, "p09", 2.8, 5.0)])
        self.assertEqual(gaps.gaps(rows(("p09", "00:00:01.000", "00:00:01.000", "20/200/200"),
                                        ("p09", "00:00:05.000", "00:00:06.000"))), [])

    def test_least(self):
        two = rows(("p09", "00:00:01.000", "00:00:02.000"), ("p09", "00:00:02.700", "00:00:03.000"))
        self.assertEqual(gaps.gaps(two), [])
        self.assertEqual(len(gaps.gaps(two, least=0.5)), 1)


@unittest.skipIf(gaps is None, "没装 opencv-python")
class Frames(unittest.TestCase):
    """认画面: 现画的帧, 上面是画面, 下面 26% 是字幕带"""

    def frame(self, grey=60, box=None, band=False, low=False):
        """box: 画面里画一个这种颜色的方块 (没有就是空场景); band: 底下画上字幕框 (一条色带, 顶上一条亮线);
        low: 字幕带那一截里画上竖条 (整幅的画面: 板子一直铺到底)."""
        made = np.full((200, 320, 3), grey, np.uint8)
        if box is not None:
            made[40:100, 120:200] = box
        if low:
            made[150:, 20:300:8] = 255 - grey
            made[150:, 21:300:8] = 255 - grey
        if band:
            made[148:, :] = (150, 90, 140)
            made[149, :] = (235, 225, 235)
        return made

    def test_is_dark(self):
        self.assertTrue(gaps.is_dark(self.frame(grey=4)))
        self.assertFalse(gaps.is_dark(self.frame(grey=4, box=(255, 255, 255))))   # 黑底上有东西, 不算全黑
        self.assertFalse(gaps.is_dark(self.frame()))

    def test_steady(self):
        a, b = self.frame(box=(40, 200, 240)), self.frame(box=(240, 40, 40))
        # a 稳了 12 帧, b 只闪了 3 帧, 又回到 a 稳了 10 帧
        self.assertEqual(gaps.steady([a] * 12 + [b] * 3 + [a] * 10), [(0, 11), (15, 24)])
        self.assertEqual(gaps.steady([a] * 5), [])

    def test_slow_fade_is_not_steady(self):
        # 一帧亮一点, 每一步都小于 MOVE, 可头尾差得多: 是淡入, 不算稳住
        fading = [self.frame(grey=10 + 3 * k) for k in range(20)]
        self.assertEqual(gaps.steady(fading), [])

    def test_show_for(self):
        self.assertEqual(gaps.show_for(0.1), 400)              # 再短也停 400 毫秒
        self.assertEqual(gaps.show_for(9), 2000)               # 再长也只停 2 秒
        self.assertEqual(gaps.show_for(0.667), 650)            # 凑到 50 毫秒

    def test_pick(self):
        talk = self.frame(box=(40, 200, 240), band=True)       # 前一行台词用的画面
        board = self.frame(grey=230, box=(0, 0, 0), low=True)  # 骰子板: 整幅的, 没有字幕框, 一直铺到底
        scene = self.frame(box=(40, 40, 240), band=True)       # 另一个镜头, 带着空的字幕框
        black = self.frame(grey=2)
        frames = [talk] * 12 + [board] * 24 + [black] * 12 + [scene] * 12 + [scene] * 12
        found = gaps.pick(frames, 24, [talk])
        # 和前一行一样的不列, 全黑的不列, 同一个镜头只列一次; 骰子板是整帧, 带字幕框的是画面
        self.assertEqual([(a, b, kind) for a, b, kind, _ in found], [(12, 35, "整帧"), (48, 71, "画面")])
        self.assertEqual(found[0][3], 1000)                    # 稳了 24 帧, 每秒 24 帧: 停 1 秒

    def test_kind_goes_by_what_cropping_would_lose(self):
        talk = self.frame(box=(40, 200, 240), band=True)
        hand = self.frame(box=(40, 40, 240), band=True)
        hand[120:185, 120:200] = 0                             # 有框, 可一只手伸进了框里: 裁掉就把手切断了
        plain = self.frame(grey=230, box=(0, 0, 0))            # 没有框, 字幕带那一截也是空的: 裁不裁一样
        found = gaps.pick([hand] * 12 + [plain] * 12, 24, [talk])
        self.assertEqual([kind for _, _, kind, _ in found], ["整帧", "画面"])

    def test_no_box_but_same_as_neighbour_once_cropped(self):
        # 前一行的画面, 字幕框收了之后又停了一会儿: 裁掉字幕带和前一行是同一张, 不用补
        talk = self.frame(box=(40, 200, 240), band=True)
        after = self.frame(box=(40, 200, 240))
        self.assertEqual(gaps.pick([after] * 12, 24, [talk]), [])


@unittest.skipIf(gaps is None, "没装 opencv-python")
class Moments(unittest.TestCase):
    """cuts.py --at 拼出来的图叫什么"""

    def test_moment_name(self):
        self.assertEqual(cuts.moment_name("p09", ["9:10.4", "9:30.6"], True), "at_p09_0009104-0009306_band.jpg")
        self.assertEqual(cuts.moment_name("p09", ["5:12"], False), "at_p09_0005120-0005120.jpg")


if __name__ == "__main__":
    unittest.main()
