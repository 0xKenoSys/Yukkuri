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

    def test_tail(self):
        self.assertEqual(len(self.problems("“请便请便”己")), 1)
        self.assertEqual(len(self.problems("捞了一大笔钱！是H20")), 1)


class WordList(unittest.TestCase):
    def test_read_from_the_real_standard(self):
        """词表是直接从《字幕校对标准》里读的. 文档里那两张表的样子一变, 这条会先报出来."""
        words = dict(check_script.load_words(common.path(*check_script.STANDARD)))
        self.assertEqual(words.get("好象"), "好像")
        self.assertEqual(words.get("GM"), "游戏主持人")


class CheckTable(helper.TempRepo):
    def test_cards_and_empty_rows_are_skipped(self):
        self.table("script/ep01.csv", ["类型", "中文"], [
            ["字卡", "原作　某某"],        # 字卡里的全角空格是排版用的
            ["", ""],
            ["", "“有 空格”"],
        ])
        result = check_script.check_table("ep01", WORDS)
        self.assertEqual([number for number, _, _ in result], ["4"])      # 报的是文件里的行号: 表头第 1 行, 这一句第 4 行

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
