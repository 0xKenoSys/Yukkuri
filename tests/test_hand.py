"""手工补行用的几个脚本 (tools/frames/ 下的 cuts.py、add_row.py、add_rows.py、row_sheet.py): 测读表、起名、归并的部分, 不碰视频"""
import os
import unittest

import helper
import add_row
import add_rows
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


class AddRows(helper.TempRepo):
    """照清单补好几行: 先后、行号、"续"的字、出了错表不变 (截图那一步不测)"""

    def setUp(self):
        super().setUp()
        self.table("script/ep01.csv", COLS, [
            ["1", "", "“甲”", "p01_0001.webp", "", "p01", "1", "00:00:10.000", "00:00:12.000", "白", "", ""],
            ["1", "", "“乙”", "p01_0002.webp", "", "p01", "2", "00:00:12.000", "00:00:14.000", "白", "", ""],
            ["1", "", "“丙”", "p01_0003.webp", "", "p01", "3", "00:00:20.000", "00:00:22.000", "白", "", ""],
        ])

    def items(self, *lines):
        """(行后, 时刻, 起, 止, 类型, 中文[, 时长, 字色, 帧, 备注]) 一行行 -> 写成清单文件再读回来"""
        file = self.table("list.csv", add_rows.COLUMNS, [list(l) + [""] * (len(add_rows.COLUMNS) - len(l)) for l in lines])
        return add_rows.read_list(file)

    def rows(self):
        return common.read_table(common.script_path("ep01"))[1]

    def test_rows_land_in_list_order(self):
        items = self.items(("2", "00:00:11.0", "", "", "画面", ""),
                           ("3", "", "00:00:14.5", "00:00:15.0", "", "“丁”"),
                           ("3", "", "00:00:15.0", "00:00:16.0", "续", "“丁，戊”"),
                           ("3", "00:00:17.0", "", "", "整帧", "", "800", "", "", "板子多出一行; 时长估"))
        add_rows.add_all("ep01", items, grab=False)
        rows = self.rows()
        # "行后"都是动手之前的行号; 同一个"行后"的三行照清单里的先后排
        self.assertEqual([(r["类型"], r["中文"]) for r in rows],
                         [("", "“甲”"), ("画面", ""), ("", "“乙”"), ("", "“丁”"), ("续", "“丁，戊”"), ("整帧", ""), ("", "“丙”")])
        self.assertEqual(add_rows.landing(items), [3, 5, 6, 7])
        self.assertEqual(rows[5]["备注"], "板子多出一行; 时长估")
        self.assertEqual((rows[1]["起"], rows[1]["止"]), ("00:00:11.000", "00:00:11.000"))
        self.assertEqual(len({r["图片"] for r in rows}), len(rows))            # 名字不重

    def test_cont_must_bring_its_own_text(self):
        # 从下往上插, "续"上面那一行这时候还不是最后的样子: 不给字的不收, 整张清单都不补
        before = self.rows()
        items = self.items(("3", "", "00:00:14.5", "00:00:15.0", "", "“丁”"),
                           ("3", "", "00:00:15.0", "00:00:16.0", "续", ""))
        with self.assertRaises(SystemExit) as stop:
            add_rows.add_all("ep01", items, grab=False)
        self.assertIn("清单第 3 行", str(stop.exception))
        self.assertEqual(self.rows(), before)

    def test_what_the_list_itself_gets_wrong(self):
        items = self.items(("9", "00:00:11.0", "", "", "画面", ""),                       # 表里没有这一行
                           ("2", "00:00:11.0", "00:00:11.0", "00:00:12.0", "画面", ""),   # 时刻和起止都给了
                           ("2", "", "00:00:11.0", "", "画面", ""),                       # 只给了起
                           ("2", "00:00:11.0", "", "", "旁白", ""),                       # 不认识的类型
                           ("2", "", "00:00:11.0", "00:00:12.0", "", ""),                 # 台词没给字
                           ("2", "", "00:00:11.0", "00:00:12.0", "画面", "", "", "", "9/200/200"))   # 连续帧要给时刻
        self.assertEqual(len(add_rows.problems(items, 4)), 6)
        self.assertEqual(add_rows.problems(self.items(("4", "00:00:23.0", "", "", "画面", "")), 4), [])   # 插在最后一行后面

    def test_error_half_way_restores_the_table(self):
        # 清单自己看不出来、到 add_row.py 那里才查出来的错 (起晚于止): 已经插进去的也撤回
        before = self.rows()
        items = self.items(("2", "", "00:00:13.0", "00:00:12.5", "画面", ""),
                           ("3", "00:00:15.0", "", "", "画面", ""))
        with self.assertRaises(SystemExit):
            add_rows.add_all("ep01", items, grab=False)
        self.assertEqual(self.rows(), before)

    def test_header(self):
        with self.assertRaises(SystemExit):
            add_rows.read_list(self.table("bad.csv", ["行后", "时间"], [["2", "00:00:11.0"]]))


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
