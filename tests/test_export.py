"""tools/exports/export_json.py: 台词表 -> 成品"""
import contextlib
import io
import json
import os
import unittest

import helper
import export_json

COLS = ["集", "序号", "类型", "层", "说话人", "中文", "英文", "图片", "音频", "原话", "原序号", "起", "止", "字色"]


def row(text, image="", kind=""):
    """一行台词表, 只填测试关心的几格."""
    return ["1", "1", kind, "", "", text, "", image, "", "p01", "", "", "", ""]


class ToLine(unittest.TestCase):
    """表里的一行 -> JSON 里的一句"""

    def line(self, **cells):
        self.problems = []
        return export_json.to_line(cells, "某处", self.problems)

    def test_plain(self):
        self.assertEqual(self.line(中文="你好", 图片="p01_0001.webp"), {"zh": "你好", "img": "p01_0001.webp"})
        self.assertEqual(self.problems, [])

    def test_empty_text_is_skipped(self):
        self.assertIsNone(self.line(中文="", 图片="p01_0001.webp"))

    def test_still_needs_no_text(self):
        self.assertEqual(self.line(类型="画面", 中文="", 图片="p01_0001a.webp"),
                         {"zh": "", "type": "still", "img": "p01_0001a.webp"})

    def test_full_shows_no_text(self):
        self.assertEqual(self.line(类型="整帧", 中文="板上的字", 图片="p01_0001.webp"),
                         {"zh": "", "type": "full", "img": "p01_0001.webp"})

    def test_cont_keeps_its_text(self):
        self.assertEqual(self.line(类型="续", 中文="上一句", 图片="p01_0001a.webp"),
                         {"zh": "上一句", "type": "cont", "img": "p01_0001a.webp"})

    def test_line_break_in_plain_line(self):
        self.assertEqual(self.line(中文="“甲”｜“乙”", 图片="p01_0001.webp"),
                         {"zh": "“甲”\n“乙”", "img": "p01_0001.webp"})

    def test_duration(self):
        self.assertEqual(self.line(中文="你好", 图片="x.webp", 时长="2460"), {"zh": "你好", "img": "x.webp", "ms": 2460})
        self.assertEqual(self.problems, [])
        self.assertEqual(self.line(中文="你好", 图片="x.webp", 时长="两秒"), {"zh": "你好", "img": "x.webp"})
        self.assertEqual(len(self.problems), 1)

    def test_card(self):
        self.assertEqual(self.line(类型="字卡", 中文="原作｜某某"), {"zh": "原作\n某某", "type": "card"})
        self.assertEqual(self.problems, [])            # 字卡不配图, 不算缺图

    def test_missing_image_is_reported(self):
        self.line(中文="你好", 图片="")
        self.assertEqual(len(self.problems), 1)

    def test_unknown_kind_is_reported(self):
        self.assertEqual(self.line(类型="旁白", 中文="你好", 图片="x.webp"), {"zh": "你好", "img": "x.webp"})
        self.assertEqual(len(self.problems), 1)

    def test_optional_fields(self):
        self.assertEqual(self.line(中文="你好", 英文="hi", 图片="x.webp", 层="故事", 说话人="妖梦"),
                         {"zh": "你好", "en": "hi", "img": "x.webp", "layer": "故事", "who": "妖梦"})


class WholeExport(helper.TempRepo):
    """在一个临时小仓库里从头导出一遍"""

    def setUp(self):
        super().setUp()
        self.table("script/ep01.csv", COLS, [row("第一句", "p01_0001.webp"), row("", "p01_0009.webp")])
        self.table("script/ep02.csv", COLS, [row("第二集第一句", "p01_0002.webp"), row("", "p01_0002a.webp", "画面")])
        self.table("script/cards.csv", ["位置", "中文", "英文"], [["开头", "片名", ""], ["结尾", "完", ""]])
        for name in ("p01_0001.webp", "p01_0002.webp", "p01_0002a.webp", "p01_0009.webp"):
            self.put("frames/p01/" + name, b"image")
        self.put("player/index.html", '<link rel="stylesheet" href="style.css">\n<script src="player.js"></script>\n')
        self.put("player/style.css", "body{}")
        self.put("player/player.js", "// player")
        self.put("dist/img/old_unused.webp", b"stale")
        self.put("dist/data/ep09.json", "{}")           # 表已经没有了的一集

    def export(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return export_json.export_all()

    def data(self, name):
        with open(os.path.join(self.root, "dist", "data", name), encoding="utf-8") as f:
            return json.load(f)

    def test_export(self):
        self.assertEqual(self.export(), [])
        self.assertEqual(self.data("index.json"), {"episodes": ["ep01", "ep02"]})
        # 开头的字卡并在第一集最前; 中文留空的那一行不演
        self.assertEqual(self.data("ep01.json")["lines"],
                         [{"zh": "片名", "type": "card"}, {"zh": "第一句", "img": "p01_0001.webp"}])
        # 画面行留着; 结尾的字卡并在最后一集最后
        self.assertEqual(self.data("ep02.json")["lines"],
                         [{"zh": "第二集第一句", "img": "p01_0002.webp"},
                          {"zh": "", "type": "still", "img": "p01_0002a.webp"},
                          {"zh": "完", "type": "card"}])
        # 只收用到的图: 没演的那一行的图、以前剩下的图都不在
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "dist", "img"))),
                         ["p01_0001.webp", "p01_0002.webp", "p01_0002a.webp"])
        # 表没了的集, 成品里也撤掉
        self.assertFalse(os.path.exists(os.path.join(self.root, "dist", "data", "ep09.json")))
        # 播放器文件抄过去, 地址挂上了指纹
        with open(os.path.join(self.root, "dist", "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertRegex(html, r'href="style\.css\?v=[0-9a-f]{8}"')
        self.assertRegex(html, r'src="player\.js\?v=[0-9a-f]{8}"')

    def test_missing_frame_is_reported(self):
        os.remove(os.path.join(self.root, "frames", "p01", "p01_0002.webp"))
        problems = self.export()
        self.assertEqual(len(problems), 1)
        self.assertIn("p01_0002.webp", problems[0])

    def test_fingerprint_follows_content(self):
        def build():
            self.export()
            with open(os.path.join(self.root, "dist", "index.html"), encoding="utf-8") as f:
                return f.read()
        before = build()
        self.assertEqual(build(), before)               # 内容没变, 指纹不变
        self.table("script/ep01.csv", COLS, [row("改了一个字", "p01_0001.webp")])
        self.assertNotEqual(build(), before)            # 台词一变, 指纹跟着变


if __name__ == "__main__":
    unittest.main()
