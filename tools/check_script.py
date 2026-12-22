#!/usr/bin/env python3
"""台词表自查: 《字幕校对标准》第九节里机器查得了的几项

用法:
    python3 tools/check_script.py          查全部集
    python3 tools/check_script.py 2        只查第 2 集
    python3 tools/check_script.py 2 --timing    另一种查法: 第 2 集里"时长"和原片差得多的句子 (见 timing),
                                                 连同手填的"时长"各是照什么填的 (见 basis)

查这几样 (字卡、整帧、"中文"留空的行不查):
    1. 台词里有空格
    2. 引号、括号不成对; 双引号里面又套了双引号
    3. 用了【】
    4. 出现了词表左边的写法. 词表就是 docs/字幕校对标准.md 里"原来 | 改成""缩写 | 写成"那两张表,
       这里直接读文档, 不另存一份 —— 所以那两张表的表头不要改.
    5. 句尾挂着东西: 以引号 (或括号) 开头的句子, 收尾的引号外面还挂着几个字 (OCR 的残字多是这样);
       或者一句话以字母、数字结尾

另外两样, 什么类型的行都查:
    - 各格和"类型"配不配 (common.KINDS 那张表): 类型不认识, "画面"填了字, 字卡配了图, "续"的字不是接着上一句写的 ……
    - 填了"帧"的行 (连续帧, 见 common.unfold), 那一格填得不对.

查出来的不一定是错 (比如台词本来就以英文结尾), 逐条看过即可. 看过了、就该这样写的, 记进标准文档里
"豁免的写法 | 理由"那张表 (第九节): 台词里的这一截往后不再报. 记的是那一截字, 不是行号, 表里插行删行不受影响.
对照原片画面改字、判断删不删句, 这里查不了, 仍然照标准由人来做.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

STANDARD = ("docs", "字幕校对标准.md")
WORD_TABLES = (("原来", "改成"), ("缩写", "写成"))        # 词表: 认这两种表头
EXEMPT_TABLE = ("豁免的写法", "理由")                       # 看过了、就该这样写的: 认这一种表头
BLANK = "〓"    # 豁免的那一截, 查之前先换成它: 不是空格、引号、字母, 哪一项都不会报
BY_SOURCE, BY_GUESS = "时长照原", "时长估"   # "备注"里认这两个词: 这一行的"时长"是照原片填的, 还是估的 (见 basis)
OFF = 0.3       # --timing: "时长"和原片差出这么多 (三成) 才列
OFF_MS = 300    #           而且至少差这么多毫秒
PAIRS = ("“”", "‘’", "（）", "『』", "「」")
TAIL = 8        # 收尾引号外面的字不超过这么多个, 才当作残字报出来; 再长多半是正经的半句话


def load_tables(file, headers):
    """从标准文档里读出表头是 headers 里某一种的那些表 -> [(第一格, 第二格), ...]"""
    found, inside = [], False
    with open(file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line.startswith("|"):
                inside = False
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            if tuple(cells[:2]) in headers:
                inside = True                              # 表头, 下面开始是内容
            elif tuple(cells[:2]) in WORD_TABLES + (EXEMPT_TABLE,):
                inside = False                             # 别的表的表头
            elif inside and not set(cells[0]) <= set("-: "):   # 跳过 |---|---| 那一行
                found.append((cells[0], cells[1]))
    return found


def load_words(file):
    """从标准文档里读出词表 -> [(不该出现的写法, 该写成什么), ...]"""
    return load_tables(file, WORD_TABLES)


def load_exempt(file):
    """从标准文档里读出豁免的写法 -> [台词里的一截, ...]"""
    return [piece for piece, _ in load_tables(file, (EXEMPT_TABLE,))]


def has_word(text, word):
    """text 里有没有 word. 英文缩写要整词才算 (GM 算, 但别的英文词里夹着的 GM 不算)."""
    if word.isascii() and word.isalnum():
        return re.search(rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])", text) is not None
    return word in text


def check_line(text, words, exempt=()):
    """查一句台词 -> 问题的清单 (没问题就是空的). exempt 里的写法不查: 那一截先换成 BLANK."""
    for piece in exempt:
        text = text.replace(piece, BLANK)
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


def check_table(ep, words, exempt=()):
    """查一集 -> [(行号, 台词, 问题清单), ...], 只列有问题的行. 行号是这一行在文件里的第几行 (表头是第 1 行)"""
    _, rows = common.read_table(common.script_path(ep))
    common.number_lines(rows)
    result = []
    before = None                                # 前面最近的一行要演的, "续"要拿它来对
    for row in rows:
        text = (row.get("中文") or "").strip()
        wrong = common.kind_problems(row, before) + [w for w in [common.run_problem(row)] if w]   # 各格配不配、"帧"一格: 什么类型的行都查
        if wrong:
            result.append((row["行"], text, wrong))
        if text or row.get("类型") in common.STILL_KINDS:
            before = row
        if not text or row.get("类型") in ("字卡", "整帧"):
            continue
        found = check_line(text, words, exempt)
        if found:
            result.append((row["行"], text, found))
    return result


def timing(ep):
    """--timing: 这一集里"时长"和原片差得多的句子 -> ([(行号, 连着几行, 时长合计, 原片里多久), ...], 核对不了的有几句).
    "时长"是手填的, 多半是照原片估的; 表里的"起""止"记着这一句在原片里从哪到哪, 两边可以对一对.
    一句话连同它后面的"续"行算一句: 几行的"时长"加起来, 和原片里从头一行的"起"到末一行的"止"比,
    差出三成 (而且不止 300 毫秒) 的列出来. 列出来的不一定是错 —— 有意停得比原片久或者短的也在里面, 看一眼即可.
    没填"时长"的句子不看 (播放器按字数算). "起""止"一样的行 (只截了一帧的画面、连续帧) 表里没记它在原片里
    停了多久, 核对不了, 只数个数."""
    _, rows = common.read_table(common.script_path(ep))
    sentences = []
    for row in common.number_lines(rows):
        if row.get("类型") == "续" and sentences:
            sentences[-1].append(row)
        else:
            sentences.append([row])
    listed, blind = [], 0
    for lines in sentences:
        ms = [(row.get("时长") or "").strip() for row in lines]
        if not all(m.isdigit() for m in ms):                  # 没填, 或者只填了一部分: 不看
            continue
        if any((row.get("帧") or "").strip() or not row.get("起") or row.get("起") == row.get("止") for row in lines):
            blind += 1
            continue
        there = (max(common.parse_ts(row["止"]) for row in lines) - min(common.parse_ts(row["起"]) for row in lines)) * 1000
        here = sum(int(m) for m in ms)
        if abs(here - there) > max(OFF * there, OFF_MS):
            listed.append((lines[0]["行"], len(lines), here, round(there)))
    return listed, blind


def basis(ep):
    """这一集手填的"时长"各是照什么填的 -> {"照原": [...], "估": [...], "没记": [...]}, 每一项是 (行号, 时长, 备注).
    看的是"备注"里写没写那两个词 (BY_SOURCE、BY_GUESS; 两个都写了的算估). 给谁用: 日后要统一调节奏,
    照原片填的不用动, 估的才是要重看的; 估的那些, 备注里通常还记着原片是多久. 没填"时长"的行不在里面."""
    _, rows = common.read_table(common.script_path(ep))
    found = {"照原": [], "估": [], "没记": []}
    for row in common.number_lines(rows):
        ms, note = (row.get("时长") or "").strip(), (row.get("备注") or "").strip()
        if ms:
            found["估" if BY_GUESS in note else "照原" if BY_SOURCE in note else "没记"].append((row["行"], ms, note))
    return found


def main():
    args = [a for a in sys.argv[1:] if a != "--timing"]
    if args:
        eps = [common.ep_name(a) for a in args]
    else:
        eps = [os.path.basename(f)[:-len(".csv")] for f in sorted(glob.glob(common.path("script", "ep[0-9][0-9].csv")))]
    if "--timing" in sys.argv[1:]:
        for ep in eps:
            listed, blind = timing(ep)
            print(f'{ep}: {len(listed)} 句的"时长"和原片差得多; 另有 {blind} 句"起""止"一样, 核对不了')
            by = basis(ep)
            sourced = {number for number, _, _ in by["照原"]}
            for number, count, here, there in listed:
                print(f"  第 {number} 行" + (f" (连同后面的续行共 {count} 行)" if count > 1 else "")
                      + f": 时长 {here} 毫秒, 原片里 {there} 毫秒"
                      + (f' —— 备注里写的却是"{BY_SOURCE}"' if number in sourced else ""))
            print(f'  手填"时长"的 {sum(len(v) for v in by.values())} 行: 备注里记着照原片的 {len(by["照原"])} 行, '
                  f'估的 {len(by["估"])} 行, 没记的 {len(by["没记"])} 行')
            for number, ms, note in by["估"]:
                print(f"    估  第 {number} 行: {ms}  {note}")
        return
    words = load_words(common.path(*STANDARD))
    exempt = load_exempt(common.path(*STANDARD))
    if not words:
        sys.exit("没能从 docs/字幕校对标准.md 里读出词表 (表头应是 原来|改成 和 缩写|写成)")

    total = 0
    for ep in eps:
        result = check_table(ep, words, exempt)
        total += len(result)
        print(f"{ep}: {len(result)} 行要看一眼" if result else f"{ep}: 没查出问题")
        for number, text, found in result:
            print(f"  第 {number} 行: {'; '.join(found)}")
            print(f"      {text}")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
