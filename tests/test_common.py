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
        for name in ("p04-1_0122a.webp", "p04-1_0122ab.webp"):       # 手工补的: 一两个字母. 一处补的图多过 26 张, 用两个字母
            self.assertTrue(common.frame_path(name).endswith(os.path.join("frames", "p04-1", name)))
        with self.assertRaises(SystemExit):
            common.frame_path("p04-1_0122abc.webp")
        self.assertTrue(common.frame_path("p04-1_0122a.webp").endswith(os.path.join("frames", "p04-1", "p04-1_0122a.webp")))
        with self.assertRaises(SystemExit):
            common.frame_path("ep03_0029.webp")

    def test_loop_names(self):
        for name in ("p06_0023_loop.webp", "p06_0022a_loop.webp", "p06_0236_loop6.webp"):   # 动图: 末尾带 _loop, 后面可以跟帧数
            self.assertTrue(common.is_loop(name), name)
            self.assertTrue(common.frame_path(name).endswith(os.path.join("frames", "p06", name)))
        for name in ("p06_0023.webp", "p06_0022a.webp", "p06_0023_loop.png", "随便.webp", "p06_0126a_02.webp"):
            self.assertFalse(common.is_loop(name), name)


class Runs(unittest.TestCase):
    """连续帧: 表里一行 ("帧"一格填了), 展开成一帧一行"""

    def row(self, **cells):
        base = {"类型": "", "中文": "边走边说", "图片": "p06_0126a.webp", "时长": "", "原话": "p06",
                "原序号": "126", "起": "00:09:38.250", "止": "00:09:38.250", "帧": "3/200/150"}
        return {**base, **cells}

    def test_frame_names(self):
        self.assertEqual(common.run_frame_name("p06_0126a.webp", 0), "p06_0126a.webp")
        self.assertEqual(common.run_frame_name("p06_0126a.webp", 1), "p06_0126a_02.webp")
        self.assertEqual(common.run_frame_name("p06_0126a.webp", 20), "p06_0126a_21.webp")
        self.assertTrue(common.frame_path("p06_0126a_21.webp").endswith(os.path.join("frames", "p06", "p06_0126a_21.webp")))

    def test_unfold_a_line_with_words(self):
        plain = {"中文": "前一句", "图片": "p06_0125.webp", "帧": ""}
        rows = [plain, self.row(时长="400")]
        out = common.unfold(rows)
        self.assertIs(out[0], plain)                                # 没填"帧"的行原样
        self.assertEqual([r["图片"] for r in out[1:]], ["p06_0126a.webp", "p06_0126a_02.webp", "p06_0126a_03.webp"])
        self.assertEqual([r["起"] for r in out[1:]], ["00:09:38.250", "00:09:38.450", "00:09:38.650"])
        self.assertEqual([r["止"] for r in out[1:]], [r["起"] for r in out[1:]])
        self.assertEqual([r["时长"] for r in out[1:]], ["150", "150", "400"])     # 最后一帧照表里的"时长"
        self.assertEqual([r["类型"] for r in out[1:]], ["", "续", "续"])          # 带台词的: 往后的帧是"续"
        self.assertEqual([r["中文"] for r in out[1:]], ["边走边说"] * 3)
        self.assertEqual([r["原序号"] for r in out[1:]], ["126", "", ""])
        self.assertEqual(len({r["段"] for r in out[1:]}), 1)                      # 同一行展开来的, 记号相同
        self.assertNotIn("段", out[0])
        self.assertEqual(rows[1]["帧"], "3/200/150")                # 原来的行没有被改

    def test_unfold_stills(self):
        for kind in ("画面", "整帧"):
            out = common.unfold([self.row(类型=kind, 中文="", 原序号="")])
            self.assertEqual([r["类型"] for r in out], [kind] * 3)                # 只放图的: 每一帧都还是只放图
            self.assertEqual([r["时长"] for r in out], ["150"] * 3)               # "时长"没填: 最后一帧和别的帧一样

    def test_unfold_a_line_that_continues(self):
        # "续"的行也能填"帧": 一句话先定住、后半句才动起来. 接着上一句的字, 所以每一帧都是"续"
        out = common.unfold([self.row(类型="续", 原序号="")])
        self.assertEqual([r["类型"] for r in out], ["续"] * 3)
        self.assertEqual([r["中文"] for r in out], ["边走边说"] * 3)

    def test_whole_frames(self):
        # 表里的毫秒数是凑整的: 每秒 24 帧的片子一帧 41.67 毫秒, 写成 42
        self.assertEqual([common.whole_frames(ms, 24) for ms in (42, 83, 125, 167, 208, 250)], [1, 2, 3, 4, 5, 6])
        self.assertEqual([common.whole_frames(ms, 20) for ms in (50, 100, 200)], [1, 2, 4])
        self.assertEqual(common.whole_frames(42, 23.99997), 1)        # 原片报的帧率不是整数也认
        for ms, fps in ((200, 24), (41, 24), (100, 24), (42, 20), (10, 24)):
            self.assertIsNone(common.whole_frames(ms, fps), (ms, fps))

    def test_unfold_keeps_to_whole_frames(self):
        # 给了帧率: 各帧的时间按帧号推. 每秒 24 帧、隔 42 毫秒取 99 帧, 照毫秒加到末了是 14.116 秒, 偏出将近一帧
        row = self.row(起="00:00:10.000", 止="00:00:10.000", 帧="99/42/42")
        by_number = common.unfold([row], lambda part: 24)
        self.assertEqual(by_number[1]["起"], "00:00:10.042")
        self.assertEqual(by_number[-1]["起"], "00:00:14.083")          # 第 240 + 98 帧
        self.assertEqual(common.unfold([row])[-1]["起"], "00:00:14.116")
        # 间隔合不成整数帧的 (这里是 4.8 帧)、问不到帧率的: 仍照毫秒推
        odd = self.row(起="00:00:10.000", 止="00:00:10.000", 帧="3/200/200")
        self.assertEqual([r["起"] for r in common.unfold([odd], lambda part: 24)],
                         ["00:00:10.000", "00:00:10.200", "00:00:10.400"])
        self.assertEqual(common.unfold([row], lambda part: None)[-1]["起"], "00:00:14.116")

    def test_two_runs_get_different_marks(self):
        out = common.unfold([self.row(), self.row(图片="p06_0127a.webp")])
        self.assertEqual(len({r["段"] for r in out}), 2)

    def test_what_counts_as_wrong(self):
        self.assertIsNone(common.run_problem(self.row()))
        self.assertIsNone(common.run_problem(self.row(帧="")))
        self.assertIsNone(common.run_problem(self.row(图片="p06_0126ab.webp")))          # 两个字母的名字也行
        hand = self.row(类型="画面", 帧="连", 图片="p06_0188.webp", 止="00:09:40.000")   # 手工一帧一行写的: 填"连", 别的不管
        self.assertIsNone(common.run_problem(hand))
        self.assertEqual(common.unfold([hand]), [hand])                                  # 本来就是一帧一行, 不展开
        self.assertIsNotNone(common.run_problem(self.row(类型="字卡", 帧="连")))
        for cells in (dict(帧="三帧"), dict(帧="3/200"), dict(帧="1/200/150"), dict(帧="100/200/150"), dict(帧="3/0/150"),
                      dict(类型="字卡"),
                      dict(图片="p06_0126.webp"),                   # 不带字母: 那是按 OCR 表截的图, 出处另有规矩
                      dict(图片="p06_0126a_loop.webp"), dict(图片="p06_0126a_02.webp"), dict(图片=""),
                      dict(止="00:09:42.000"), dict(起="", 止=""), dict(原话="")):
            row = self.row(**cells)
            self.assertIsNotNone(common.run_problem(row), cells)
            self.assertEqual(common.unfold([row]), [row], cells)    # 填得不对的不展开


class Kinds(unittest.TestCase):
    def row(self, kind="", text="", image="", ms=""):
        return {"类型": kind, "中文": text, "图片": image, "时长": ms}

    def test_what_fits(self):
        said = self.row("", "“话说到一半”", "p01_0001.webp")
        for row, before in [
            (said, None),
            (self.row("", "", ""), None),                                        # 中文留空: 不演, 不查
            (self.row("字卡", "完"), said),
            (self.row("画面", "", "p01_0001a.webp", "600"), said),
            (self.row("整帧", "板上的字", "p01_0002.webp"), said),               # 整帧的字只是抄录
            (self.row("整帧", "", "p01_0002.webp"), said),
            (self.row("续", "“话说到一半”", "p01_0001a.webp"), said),            # 照抄
            (self.row("续", "“话说到一半，说完了”", "p01_0001a.webp"), said),    # 在后面添
            (self.row("续", "“话说到一半，说完了”", "p01_0001b.webp"), self.row("续", "“话说到一半”", "p01_0001a.webp")),
        ]:
            self.assertEqual(common.kind_problems(row, before), [], row)

    def test_what_does_not(self):
        said = self.row("", "“话说到一半”", "p01_0001.webp")
        still = self.row("画面", "", "p01_0001a.webp")
        for row, before, count in [
            (self.row("插图", "", "p01_0001.webp"), None, 1),                    # 不认识的类型
            (self.row("", "“有话没图”", ""), None, 1),
            (self.row("字卡", "完", "p01_0001.webp"), None, 1),                  # 字卡不配图
            (self.row("画面", "画面不出字", "p01_0001a.webp"), None, 1),
            (self.row("整帧", "", ""), None, 1),
            (self.row("", "“话”", "p01_0001.webp", "两秒"), None, 1),            # 时长不是数
            (self.row("", "“话”", "p01_0001.webp", "0"), None, 1),
            (self.row("续", "", "p01_0001a.webp"), said, 1),                     # 续的中文空着
            (self.row("续", "“话说到一半”", "p01_0001a.webp"), None, 1),         # 头一行就是续
            (self.row("续", "“话说到一半”", "p01_0001b.webp"), still, 1),        # 前面是画面
            (self.row("续", "“另一句话”", "p01_0001a.webp"), said, 1),           # 不是接着写的
            (self.row("续", "“另一句话”", "", "x"), said, 3),
        ]:
            self.assertEqual(len(common.kind_problems(row, before)), count, row)

    def test_readme_shows_the_same_table(self):
        """docs/开发手册.md「哪种类型能填什么」那张表是照 common.KINDS 抄的: 两边要一样."""
        shown, inside = {}, False
        with open(os.path.join(helper.REPO, "docs", "开发手册.md"), encoding="utf-8") as f:
            for line in f:
                cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
                if cells[:4] == ["类型", "中文", "图片", "帧"]:
                    inside = True
                elif inside and not line.startswith("|"):
                    break
                elif inside and not set(cells[0]) <= set("-: "):
                    shown["" if cells[0] == "留空" else cells[0]] = dict(zip(["中文", "图片", "帧"], cells[1:4]))
        self.assertEqual(shown, common.KINDS)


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


class Sheets(helper.TempRepo):
    """临时拼图存在哪, 旧的顺手清掉"""

    def test_old_sheets_are_swept(self):
        import time
        old = self.put("raw/ocr/_sheets/ep01_s01.jpg", b"old")
        fresh = self.put("raw/ocr/_sheets/ep02_s01.jpg", b"fresh")
        kept = self.put("raw/ocr/_sheets/keep/ep01_s01.jpg", b"in a folder")
        long_ago = time.time() - (common.SHEETS_KEEP + 1) * 86400
        os.utime(old, (long_ago, long_ago))
        os.utime(kept, (long_ago, long_ago))
        file = common.sheet_path("gaps_ep03_p05.jpg")
        self.assertEqual(file, os.path.join(self.root, "raw", "ocr", "_sheets", "gaps_ep03_p05.jpg"))
        self.assertFalse(os.path.exists(old))                               # 放了一个星期以上的: 清掉
        self.assertTrue(os.path.exists(fresh))                              # 新的留着
        self.assertTrue(os.path.exists(kept))                               # 子文件夹里的不动

    def test_makes_the_folder(self):
        common.sheet_path("x.jpg")
        self.assertTrue(os.path.isdir(os.path.join(self.root, "raw", "ocr", "_sheets")))


if __name__ == "__main__":
    unittest.main()
