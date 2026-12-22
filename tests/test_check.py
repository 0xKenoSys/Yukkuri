"""tools/check_script.py: 台词表自查"""
import unittest

import helper
import check_script
import common

WORDS = [("好象", "好像"), ("GM", "游戏主持人")]


class CheckLine(unittest.TestCase):
    def problems(self, text):
        return check_script.check_line(text, WORDS)

    def test_clean_lines(self):
        for text in ("“让你们久等了，我是搜查一课的灵梦”",
                     "（……反而更加混乱了啊……）",
                     "那么请掷“追迹”的点数",                      # 没有外层引号的句子里可以有引号
                     "“观察”的掷点成功的话，算作你看见了也可以哦",  # 引号后面跟着正经的半句话, 不算残字
                     "“快使用‘心理学’，调查一下”",
                     "“谁都没在用哦”“谁都没在用吧”",
                     "虽然无法判明，但他们有着某种『犯罪』心理",
                     "“GOOD！！”"):
            self.assertEqual(self.problems(text), [], text)

    def test_space(self):
        self.assertEqual(len(self.problems("“原来如此 那么该去搜查了”")), 1)

    def test_unpaired(self):
        self.assertEqual(len(self.problems("“我是灵能力骗子龙崎")), 1)
        self.assertEqual(len(self.problems("（果然还是说了吗……")), 1)

    def test_nested_double_quotes(self):
        self.assertEqual(len(self.problems("“这种时候就要用惯例的“心理学”判定！”")), 1)

    def test_brackets(self):
        self.assertEqual(len(self.problems("已经把【药】喝下去了")), 1)

    def test_word_list(self):
        self.assertEqual(len(self.problems("“好象在哪见过”")), 1)
        self.assertEqual(len(self.problems("（情报只是从GM那里听说的）")), 1)
        self.assertEqual(self.problems("“这是ZUNDOGMX神的宣告”"), [])      # 别的英文词里夹着的 GM 不算

    def test_exempt(self):
        # 看过了、就该这样写的那一截字不查; 同一句里别的毛病照报, 别的句子也照报
        exempt = ["GM文件", "Go Home", "的工作”"]
        check = lambda text: check_script.check_line(text, WORDS, exempt)
        self.assertEqual(check("“先从GM文件开始找起吧”"), [])
        self.assertEqual(check("“Go Home吧”"), [])
        self.assertEqual(check("似乎在那里从事着‘组织’所给予的工作”"), [])
        self.assertEqual(len(check("“先从GM文件 开始找起吧”")), 1)
        self.assertEqual(len(check("（情报只是从GM那里听说的）")), 1)
        self.assertEqual(len(self.problems("“先从GM文件开始找起吧”")), 1)       # 没给豁免的时候照报

    def test_tail(self):
        self.assertEqual(len(self.problems("“请便请便”己")), 1)
        self.assertEqual(len(self.problems("捞了一大笔钱！是H20")), 1)


class WordList(unittest.TestCase):
    def test_read_from_the_real_standard(self):
        """词表是直接从《字幕校对标准》里读的. 文档里那两张表的样子一变, 这条会先报出来."""
        words = dict(check_script.load_words(common.path(*check_script.STANDARD)))
        self.assertEqual(words.get("好象"), "好像")
        self.assertEqual(words.get("GM"), "游戏主持人")


    def test_exempt_read_from_the_real_standard(self):
        """豁免的写法也是从《字幕校对标准》里读的 (第九节那张表), 而且不会混进词表里去."""
        standard = common.path(*check_script.STANDARD)
        exempt = check_script.load_exempt(standard)
        self.assertIn("PC文件", exempt)
        self.assertFalse(set(exempt) & set(dict(check_script.load_words(standard))))


class Tables(helper.TempRepo):
    def test_each_table_is_read_by_its_header(self):
        file = self.put("docs/标准.md", "\n".join([
            "| 原来 | 改成 | 出处 |", "|---|---|---|", "| 好象 | 好像 | 例 |", "",
            "一段话", "",
            "| 豁免的写法 | 理由 |", "|---|---|", "| PC文件 | 这里是电脑 |",
            "| 缩写 | 写成 |", "|---|---|", "| GM | 游戏主持人 |", "",
            "| 别的表 | 不相干 |", "|---|---|", "| 甲 | 乙 |", ""]))
        self.assertEqual(check_script.load_words(file), [("好象", "好像"), ("GM", "游戏主持人")])
        self.assertEqual(check_script.load_exempt(file), ["PC文件"])


class Timing(helper.TempRepo):
    COLS = ["类型", "中文", "时长", "起", "止", "帧"]

    def test_long_and_short(self):
        self.table("script/ep01.csv", self.COLS, [
            ["", "和原片一样久", "2000", "00:00:10.000", "00:00:12.100", ""],
            ["", "比原片久得多", "5000", "00:00:13.000", "00:00:15.000", ""],
            ["", "没填时长的不看", "", "00:00:16.000", "00:00:17.000", ""],
            ["", "一句拆成两行", "1500", "00:00:20.000", "00:00:21.500", ""],        # 两行加起来 3000, 原片 3000
            ["续", "一句拆成两行", "1500", "00:00:21.500", "00:00:23.000", ""],
            ["", "拆了, 加起来太短", "500", "00:00:30.000", "00:00:32.000", ""],     # 加起来 1000, 原片 4000
            ["续", "拆了, 加起来太短", "500", "00:00:32.000", "00:00:34.000", ""],
            ["画面", "", "800", "00:00:40.000", "00:00:40.000", ""],                 # 只截了一帧: 核对不了
            ["画面", "", "400", "00:00:50.000", "00:00:50.000", "5/50/100"],         # 连续帧: 核对不了
            ["", "差得不到 300 毫秒", "400", "00:01:00.000", "00:01:00.200", ""],
        ])
        listed, blind = check_script.timing("ep01")
        self.assertEqual(listed, [("3", 1, 5000, 2000), ("7", 2, 1000, 4000)])
        self.assertEqual(blind, 2)


class Basis(helper.TempRepo):
    def test_what_each_duration_went_by(self):
        self.table("script/ep01.csv", ["类型", "中文", "时长", "备注"], [
            ["画面", "", "1750", "空当里稳住的一段；时长照原"],
            ["整帧", "", "800", "时长估（原片里这个画面停了 1150）"],
            ["画面", "", "2000", ""],                                        # 填了时长, 没记是照什么填的
            ["", "没填时长的不在里面", "", "OCR 漏的台词"],
            ["画面", "", "400", "连续帧的节拍照原片；时长照原, 末一帧时长估"],   # 两个词都有: 算估
        ])
        found = check_script.basis("ep01")
        self.assertEqual([number for number, _, _ in found["照原"]], ["2"])
        self.assertEqual([(number, ms) for number, ms, _ in found["估"]], [("3", "800"), ("6", "400")])
        self.assertEqual([number for number, _, _ in found["没记"]], ["4"])


class CheckTable(helper.TempRepo):
    def test_cards_and_empty_rows_are_skipped(self):
        self.table("script/ep01.csv", ["类型", "中文", "图片"], [
            ["字卡", "原作　某某", ""],                    # 字卡里的全角空格是排版用的
            ["", "", ""],
            ["", "“有 空格”", "p01_0001.webp"],
        ])
        result = check_script.check_table("ep01", WORDS)
        self.assertEqual([number for number, _, _ in result], ["4"])      # 报的是文件里的行号: 表头第 1 行, 这一句第 4 行

    def test_cells_that_do_not_fit_the_kind(self):
        """各格和"类型"配不配 (common.KINDS), 什么类型的行都查; 一行有几样不对, 并成一条报"""
        self.table("script/ep01.csv", ["类型", "中文", "图片", "时长"], [
            ["", "“第一句”", "p01_0001.webp", ""],
            ["续", "“第一句，还没完”", "p01_0001a.webp", "800"],      # 接着上一句往下写: 对的
            ["续", "“另一句”", "p01_0001b.webp", ""],                # 不是接着写的
            ["画面", "这里的字不会显示", "p01_0002a.webp", ""],
            ["续", "这里的字不会显示", "p01_0002b.webp", ""],         # 前面是画面, 没有话可续
            ["字卡", "完", "p01_0003.webp", ""],
            ["整帧", "板上的字", "", "两秒"],                         # 没有图, 时长也不是数
            ["插图", "", "p01_0004.webp", ""],
        ])
        result = check_script.check_table("ep01", WORDS)
        self.assertEqual([number for number, _, _ in result], ["4", "5", "6", "7", "8", "9"])
        self.assertEqual([len(found) for _, _, found in result], [1, 1, 1, 1, 2, 1])

    def test_run_cell_is_checked(self):
        """连续帧的"帧"一格填得不对的也报, 只放图的行也查"""
        self.table("script/ep01.csv", ["类型", "中文", "图片", "原话", "起", "止", "帧"], [
            ["", "“边走边说”", "p01_0001a.webp", "p01", "00:00:10.000", "00:00:10.000", "3/200/150"],
            ["画面", "", "p01_0002a.webp", "p01", "00:00:20.000", "00:00:20.000", "三帧"],
            ["", "“起止不一样”", "p01_0003a.webp", "p01", "00:00:30.000", "00:00:31.000", "3/200/150"],
            ["画面", "", "p01_0004a.webp", "p01", "00:00:40.000", "00:00:40.000", "连"],
        ])
        result = check_script.check_table("ep01", WORDS)
        self.assertEqual([number for number, _, _ in result], ["3", "4"])


if __name__ == "__main__":
    unittest.main()
