"""手工补行用的三个脚本 (tools/frames/ 下的 cuts.py、add_row.py、row_sheet.py): 测读表、起名、归并的部分, 不碰视频"""
import os
import unittest

import helper
import add_row
import common

try:
    import cv2
    import numpy as np
    import cuts
    import row_sheet
except ImportError:                      # 这台机器没装 opencv, 这两个本来也跑不了
    cuts = row_sheet = None

COLS = ["集", "类型", "中文", "图片", "时长", "原话", "原序号", "起", "止", "字色", "帧", "备注"]


@unittest.skipIf(cuts is None, "没装 opencv-python")
class Cuts(unittest.TestCase):
    """原片的一段里, 画面和字幕带在哪变了"""

    def frame(self, face=0, words=0):
        """现画一帧: 上面是画面, 里头一个方块; 下面是字幕带.
        face 把方块里的一小条涂黑 (人物换了表情), words 在字幕带里画几个白块 (出了几个字)."""
        picture = np.full((120, 160, 3), 60, np.uint8)
        picture[20:60, 60:100] = (40, 200, 240)
        if face:
            picture[30:38, 70:90] = (10, 10, 10)
        for k in range(words):
            picture[100:110, 10 + 20 * k:22 + 20 * k] = 255
        return picture

    def test_scan(self):
        frames = [self.frame(), self.frame(), self.frame(face=1), self.frame(face=1),
                  self.frame(face=1, words=2), self.frame(face=1, words=2), self.frame(face=1)]
        # 第 2 帧换了表情; 第 4 帧出了字, 第 6 帧字收了. 画面和字幕带各记各的
        self.assertEqual(cuts.scan(frames), ([2], [4, 6]))

    def test_slow_change_is_seen(self):
        # 慢慢淡入: 一帧一帧比, 每一步都太小; 和上一处变化之后的那一帧比, 攒够了就看得出
        frames = [np.full((120, 160, 3), 60 + 5 * k, np.uint8) for k in range(12)]
        self.assertEqual(cuts.scan(frames), ([4, 8], [4, 8]))

    def test_spans(self):
        self.assertEqual(cuts.spans([3, 40, 41, 43, 90]), [(3, 3), (40, 43), (90, 90)])
        self.assertEqual(cuts.spans([]), [])

    def test_events(self):
        # 同一帧起头的画面和字幕带并成一条 (多半是换了镜头), 其余按先后排
        self.assertEqual(cuts.events([2, 10, 11, 12], [2, 30]),
                         [(2, 2, "画面和字幕带都"), (10, 12, "画面"), (30, 30, "字幕带")])


class AddRow(helper.TempRepo):
    """补一行: 起名、插行 (截图那一步不测)"""

    def setUp(self):
        super().setUp()
        self.table("script/ep01.csv", COLS, [
            ["1", "", "“甲”", "p01_0001.webp", "", "p01", "1", "00:00:10.000", "00:00:12.000", "白", "", ""],
            ["1", "", "“乙”", "p01_0002.webp", "", "p01", "2", "00:00:12.000", "00:00:14.000", "白", "", ""],
        ])

    def rows(self):
        return common.read_table(common.script_path("ep01"))[1]

    def add(self, after, start, end, **more):
        return add_row.add("ep01", after, start, end, grab=False, **more)

    def test_still(self):
        number, _ = self.add(2, "00:00:12.5", "00:00:12.5", kind="画面", ms="1000")
        self.assertEqual(number, 3)                                  # 插在第 2 行后面, 成了第 3 行
        rows = self.rows()
        self.assertEqual([r["图片"] for r in rows], ["p01_0001.webp", "p01_0001a.webp", "p01_0002.webp"])
        self.assertEqual({k: rows[1][k] for k in ("集", "类型", "中文", "时长", "原话", "原序号", "起", "止")},
                         {"集": "1", "类型": "画面", "中文": "", "时长": "1000", "原话": "p01", "原序号": "",
                          "起": "00:00:12.500", "止": "00:00:12.500"})

    def test_letters_only_avoid_clashes(self):
        self.add(2, "00:00:12.5", "00:00:12.5", kind="画面")
        self.add(2, "00:00:12.2", "00:00:12.2", kind="画面")         # 又在它前面插一行: 用下一个字母, 原来的不改名
        self.assertEqual([r["图片"] for r in self.rows()],
                         ["p01_0001.webp", "p01_0001b.webp", "p01_0001a.webp", "p01_0002.webp"])
        self.put("frames/p01/p01_0001c_loop.webp", b"image")          # frames/ 里现成的也算有人用: 这张动图占着 c
        self.add(2, "00:00:12.1", "00:00:12.1", kind="画面")
        self.assertEqual(self.rows()[1]["图片"], "p01_0001d.webp")

    def test_line_and_cont(self):
        self.add(3, "00:00:14.5", "00:00:15.0", text="“丙”", color="橙")
        self.add(4, "00:00:15.0", "00:00:16.0", kind="续", ms="700")   # 没给字: 照抄它上面那一行
        rows = self.rows()
        self.assertEqual([(r["类型"], r["中文"], r["图片"]) for r in rows[2:]],
                         [("", "“丙”", "p01_0002a.webp"), ("续", "“丙”", "p01_0002b.webp")])
        self.assertEqual(rows[2]["字色"], "橙")

    def test_first_row(self):
        self.add(1, "00:00:08.0", "00:00:09.0", text="“序”")
        self.assertEqual(self.rows()[0]["图片"], "p01_0000a.webp")     # 上面没有图: 用下面那一句的序号减一

    def test_run(self):
        self.add(3, "00:00:20.0", "00:00:20.0", kind="画面", run="9/200/200", ms="800")
        self.assertEqual(self.rows()[2]["帧"], "9/200/200")
        self.assertIsNone(common.run_problem(self.rows()[2]))

    def test_note(self):
        self.add(3, "00:00:20.0", "00:00:20.0", kind="画面", run="9/200/200", note="隔 4 帧取, 同速")
        self.assertEqual(self.rows()[2]["备注"], "隔 4 帧取, 同速")
        self.add(2, "00:00:12.5", "00:00:12.5", kind="画面")           # 不给就空着
        self.assertEqual(self.rows()[1]["备注"], "")

    def test_wrong_input_changes_nothing(self):
        before = self.rows()
        for after, start, end, more in (
                (9, "00:00:20.0", "00:00:20.0", dict(kind="画面")),                       # 表里没有这一行
                (2, "00:00:20.0", "00:00:19.0", dict(kind="画面")),                       # 起晚于止
                (2, "00:00:20.0", "00:00:20.0", dict(kind="旁白")),                       # 不认识的类型
                (2, "00:00:20.0", "00:00:21.0", dict()),                                  # 台词没给字
                (2, "00:00:20.0", "00:00:21.0", dict(kind="画面", run="9/200/200")),      # 连续帧的起止要一样
                (2, "00:00:20.0", "00:00:20.0", dict(kind="画面", run="9/200"))):
            with self.assertRaises(SystemExit):
                self.add(after, start, end, **more)
        self.assertEqual(self.rows(), before)


@unittest.skipIf(row_sheet is None, "没装 opencv-python")
class RowSheet(helper.TempRepo):
    """把各行用的图拼成图"""

    def setUp(self):
        super().setUp()
        at = ["00:00:10.000", "00:00:10.000"]
        self.table("script/ep01.csv", COLS, [
            ["1", "", "“甲”", "p01_0001.webp", "", "p01", "1", *at, "", ""],
            ["1", "画面", "", "p01_0001a.webp", "1000", "p01", "", *at, "", ""],
            ["1", "字卡", "完", "", "", "", "", "", "", "", ""],
            ["1", "续", "“甲”", "p01_0001b.webp", "", "p01", "", *at, "", "5/50/100"],
            ["1", "", "“乙”", "p01_0002_loop.webp", "", "p01", "2", *at, "", ""],
            ["1", "", "“丙”", "p01_0003.webp", "", "p01", "3", *at, "", ""],
        ])

    def rows(self):
        return common.read_table(common.script_path("ep01"))[1]

    def test_pick(self):
        lines = lambda **how: [r["行"] for r in row_sheet.pick(self.rows(), **how)]
        self.assertEqual(lines(), ["2", "3", "5", "6", "7"])                       # 没有图的字卡不拼
        self.assertEqual(lines(wanted={3, 4, 5}), ["3", "5"])
        self.assertEqual(lines(hand=True), ["2", "3", "5", "6"])                   # 手工补的两行, 连同前后各一行

    def test_label(self):
        self.assertEqual([row_sheet.label(r) for r in row_sheet.pick(self.rows())],
                         ["2  0001", "3  0001a  1000  S", "5  0001b  Cx5", "6  0002_loop  L", "7  0003"])

    def test_make(self):
        for name in ("p01_0001.webp", "p01_0001a.webp"):       # 其余几张 frames/ 里没有: 那几格写 no image, 不停下
            os.makedirs(os.path.dirname(common.frame_path(name)), exist_ok=True)
            cv2.imwrite(common.frame_path(name), np.full((90, 160, 3), 200, np.uint8))
        files = row_sheet.make("ep01")
        self.assertEqual([os.path.relpath(f, self.root) for f in files],
                         [os.path.join("raw", "ocr", "_sheets", "ep01_r01.jpg")])
        self.assertEqual(cv2.imread(files[0]).shape[1], row_sheet.ACROSS * row_sheet.WIDTH)
        self.assertEqual(row_sheet.make("ep01", wanted={99}), [])


if __name__ == "__main__":
    unittest.main()
