#!/usr/bin/env python3
"""台词表自查: 《字幕校对标准》第九节里机器查得了的几项

用法:
    python3 tools/check_script.py          查全部集
    python3 tools/check_script.py 2        只查第 2 集

查这几样 (字卡、整帧、"中文"留空的行不查):
    1. 台词里有空格
    2. 引号、括号不成对; 双引号里面又套了双引号
    3. 用了【】
    4. 出现了词表左边的写法. 词表就是 docs/字幕校对标准.md 里"原来 | 改成""缩写 | 写成"那两张表,
       这里直接读文档, 不另存一份 —— 所以那两张表的表头不要改.
    5. 句尾挂着东西: 以引号 (或括号) 开头的句子, 收尾的引号外面还挂着几个字 (OCR 的残字多是这样);
       或者一句话以字母、数字结尾

另外, 填了"帧"的行 (连续帧, 见 common.unfold), 那一格填得不对的也报.

查出来的不一定是错 (比如台词本来就以英文结尾), 逐条看过即可.
对照原片画面改字、判断删不删句, 这里查不了, 仍然照标准由人来做.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

STANDARD = ("docs", "字幕校对标准.md")
WORD_TABLES = (("原来", "改成"), ("缩写", "写成"))        # 认这两种表头
PAIRS = ("“”", "‘’", "（）", "『』", "「」")
TAIL = 8        # 收尾引号外面的字不超过这么多个, 才当作残字报出来; 再长多半是正经的半句话


def load_words(file):
    """从标准文档里读出词表 -> [(不该出现的写法, 该写成什么), ...]"""
    words, inside = [], False
    with open(file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line.startswith("|"):
                inside = False
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            if tuple(cells[:2]) in WORD_TABLES:
                inside = True                              # 表头, 下面开始是词
            elif inside and not set(cells[0]) <= set("-: "):   # 跳过 |---|---| 那一行
                words.append((cells[0], cells[1]))
    return words


def has_word(text, word):
    """text 里有没有 word. 英文缩写要整词才算 (GM 算, 但别的英文词里夹着的 GM 不算)."""
    if word.isascii() and word.isalnum():
        return re.search(rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])", text) is not None
    return word in text


def check_line(text, words):
    """查一句台词 -> 问题的清单 (没问题就是空的)"""
    found = []
    if " " in text or "　" in text:
        found.append("有空格")
    for left, right in PAIRS:
        if text.count(left) != text.count(right):
            found.append(f"{left}{right} 不成对")
    depth = 0
    for ch in text:
        if ch == "“":
            if depth:
                found.append("双引号里又套了双引号, 里面的该用 ‘ ’")
                break
            depth += 1
        elif ch == "”":
            depth = max(0, depth - 1)
    if "【" in text or "】" in text:
        found.append("用了【】")
    for bad, good in words:
        if has_word(text, bad):
            found.append(f"「{bad}」该写成「{good}」")
    for left, right in ("“”", "（）"):
        if text.startswith(left) and right in text:
            tail = text[text.rindex(right) + 1:]
            if 0 < len(tail) <= TAIL:
                found.append(f"收尾的 {right} 外面还挂着「{tail}」")
    if re.search(r"[A-Za-z0-9]$", text):
        found.append("以字母或数字结尾")
    return found


def check_table(ep, words):
    """查一集 -> [(行号, 台词, 问题清单), ...], 只列有问题的行. 行号是这一行在文件里的第几行 (表头是第 1 行)"""
    _, rows = common.read_table(common.script_path(ep))
    common.number_lines(rows)
    result = []
    for row in rows:
        text = (row.get("中文") or "").strip()
        wrong = common.run_problem(row)          # "帧"一格: 什么类型的行都查
        if wrong:
            result.append((row["行"], text, [wrong]))
        if not text or row.get("类型") in ("字卡", "整帧"):
            continue
        found = check_line(text, words)
        if found:
            result.append((row["行"], text, found))
    return result


def main():
    if sys.argv[1:]:
        eps = [common.ep_name(a) for a in sys.argv[1:]]
    else:
        eps = [os.path.basename(f)[:-len(".csv")] for f in sorted(glob.glob(common.path("script", "ep[0-9][0-9].csv")))]
    words = load_words(common.path(*STANDARD))
    if not words:
        sys.exit("没能从 docs/字幕校对标准.md 里读出词表 (表头应是 原来|改成 和 缩写|写成)")

    total = 0
    for ep in eps:
        result = check_table(ep, words)
        total += len(result)
        print(f"{ep}: {len(result)} 行要看一眼" if result else f"{ep}: 没查出问题")
        for number, text, found in result:
            print(f"  第 {number} 行: {'; '.join(found)}")
            print(f"      {text}")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
