"""真仓库里的约定: 改名字、挪文件、调字幕带位置时, 这几条会先报出来"""
import glob
import os
import re
import unittest

import helper
import common
import export_json
import merge_script


class Layout(unittest.TestCase):
    def test_player_shows_what_is_above_the_subtitle_band(self):
        """player/style.css 的 --keep 要等于 common.BAND_TOP"""
        with open(common.path("player", "style.css"), encoding="utf-8") as f:
            keep = re.search(r"--keep:\s*([\d.]+)", f.read())
        self.assertIsNotNone(keep, "style.css 里找不到 --keep")
        self.assertEqual(float(keep.group(1)), common.BAND_TOP)

    def test_script_tables(self):
        """台词表: 第一列叫"集"; "原话"是话的名字; "图片"是合规矩的截图名"""
        tables = sorted(glob.glob(common.path("script", "ep[0-9][0-9].csv")))
        self.assertTrue(tables)
        for table in tables:
            fields, rows = common.read_table(table)
            name = os.path.basename(table)
            self.assertEqual(fields[0], "集", name)
            for row in common.number_lines(rows):
                where = f"{name} 第 {row['行']} 行"
                if row["原话"]:
                    self.assertRegex(row["原话"], f"^{common.PART.pattern}$", where)
                if row["图片"]:
                    self.assertRegex(row["图片"], f"^{common.FRAME.pattern}$", where)

    def test_script_tables_share_one_shape(self):
        """各集的台词表: 列都一样, 就是 merge_script 起表时的那些; "集"和文件名对得上"""
        for table in sorted(glob.glob(common.path("script", "ep[0-9][0-9].csv"))):
            fields, rows = common.read_table(table)
            name = os.path.basename(table)
            self.assertEqual(fields, merge_script.COLUMNS, name)
            self.assertEqual({row["集"] for row in rows}, {str(int(name[2:4]))}, name)

    def test_export_finds_nothing_wrong(self):
        """真的台词表逐行过一遍导出: 不该有它会报的问题 (不认识的类型、"时长"填得不对、缺图)"""
        problems = []
        for table in sorted(glob.glob(common.path("script", "ep[0-9][0-9].csv"))):
            name = os.path.basename(table)
            for row in common.number_lines(export_json.read_rows(table)):
                export_json.to_line(row, f"{name} 第 {row['行']} 行", problems)
                if common.run_problem(row):
                    problems.append(f"{name} 第 {row['行']} 行: {common.run_problem(row)}")
        self.assertEqual(problems, [])

    def test_every_image_knows_where_it_came_from(self):
        """frames/ 不进仓库, 丢了要照表重截 (grab_frames.py --fill). 所以有图的行都得记着出处:
        "原话"就是图片名里的那一话; 手工补的行 (没有"原序号") "起""止"都填了, 而且起不晚于止"""
        for table in sorted(glob.glob(common.path("script", "ep[0-9][0-9].csv"))):
            name = os.path.basename(table)
            for row in common.number_lines(common.read_table(table)[1]):
                if not row["图片"]:
                    continue
                where = f"{name} 第 {row['行']} 行"
                self.assertEqual(row["原话"], common.FRAME.fullmatch(row["图片"]).group(1), where)
                if not row["原序号"]:
                    self.assertTrue(row["起"] and row["止"], where)
                    self.assertLessEqual(common.parse_ts(row["起"]), common.parse_ts(row["止"]), where)

    def test_player_handles_every_type(self):
        """导出脚本会写出的每一种 type, 播放器里都有对应的处理"""
        with open(common.path("player", "player.js"), encoding="utf-8") as f:
            script = f.read()
        for kind in filter(None, export_json.TYPES.values()):
            self.assertIn(f"'{kind}'", script)

    def test_player_finds_its_elements(self):
        """player.js 按 id 找的每一个元素, index.html 里都有. 改页面结构时, 这条会先报出来"""
        with open(common.path("player", "player.js"), encoding="utf-8") as f:
            wanted = re.findall(r"getElementById\('(\w+)'\)", f.read())
        with open(common.path("player", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertTrue(wanted)
        for element in wanted:
            self.assertIn(f'id="{element}"', page)

    def test_ocr_tables(self):
        """OCR 表: 文件名是 <话>_ocr.csv, 第一列叫"话", 里面填的就是这一话的名字"""
        for table in sorted(glob.glob(common.path("raw", "ocr", "*.csv"))):
            name = os.path.basename(table)
            part = name[:-len("_ocr.csv")]
            self.assertRegex(part, f"^{common.PART.pattern}$", name)
            fields, rows = common.read_table(table)
            self.assertEqual(fields[0], "话", name)
            self.assertEqual({row["话"] for row in rows}, {part}, name)


if __name__ == "__main__":
    unittest.main()
