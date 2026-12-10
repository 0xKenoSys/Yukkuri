#!/usr/bin/env python3
"""台词表 -> 成品 (dist/)

用法:
    python3 tools/exports/export_json.py

每次都导出全部, 没有参数:
    script/epNN.csv   -> dist/data/epNN.json    每集一份台词
    script/cards.csv  -> 开头的字卡并进第一集最前, 结尾的字卡并进最后一集最后
                      -> dist/data/index.json   集数清单, 播放器靠它知道有哪几集
    frames/           -> dist/img/              只收用到的图, 没人用的删掉
    player/           -> dist/                  播放器文件, 地址挂上内容指纹

表里各列怎么填、填了之后播放器怎么表现, 见 docs/开发手册.md 的"台词表的约定".
连续帧 (一个动作拆出来的几十帧) 在表里可以只写一行, 这里展开; 哪几句是一段也在这里标好 (mark_runs).
"""
import glob
import hashlib
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common

# 表里"类型"一列的写法 -> JSON 里 type 的值. 播放器只认右边这几个.
TYPES = {"": None, "字卡": "card", "画面": "still", "整帧": "full", "续": "cont"}
NO_TEXT = common.STILL_KINDS             # 这两种只放图, 屏幕上没有字
CARD_SLOTS = ("开头", "结尾")


def read_rows(path):
    """读表, 顺手把每一格两头的空白去掉."""
    _, rows = common.read_table(path)
    return [{k: (v or "").strip() for k, v in row.items() if k} for row in rows]


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


def to_line(row, where, problems):
    """表里的一行 -> JSON 里的一句. 返回 None 表示这一行不进成品."""
    kind = row.get("类型", "")
    if kind not in TYPES:
        problems.append(f'{where}: "类型"填了不认识的"{kind}", 当作普通台词')
        kind = ""
    zh, en = row.get("中文", ""), row.get("英文", "")
    zh, en = zh.replace("｜", "\n"), en.replace("｜", "\n")     # ｜ 表示换行: 字卡分行, 两个人同时说的话一人一行
    if kind == "整帧":                       # 整帧的字就在图里 (骰子板之类); 表里的"中文"只是抄录, 不显示
        zh = en = ""
    if not zh and kind not in NO_TEXT:       # 中文留空 = 这一行不演 (只放图的两种本来就没有字, 除外)
        return None

    line = {"zh": zh}
    if en:
        line["en"] = en
    if TYPES[kind]:
        line["type"] = TYPES[kind]
    if kind != "字卡":                       # 字卡不配图, 其余每句都该有图
        if row.get("图片"):
            line["img"] = row["图片"]
        else:
            problems.append(f"{where}: 没有图片")
    ms = row.get("时长", "")                # 这一句停多久 (毫秒); 空着就由播放器照老规矩算
    if ms:
        if ms.isdigit() and int(ms) > 0:
            line["ms"] = int(ms)
        else:
            problems.append(f'{where}: "时长"要填毫秒数 (正整数), 填的是"{ms}", 没有采用')
    if row.get("层"):
        line["layer"] = row["层"]
    if row.get("说话人"):
        line["who"] = row["说话人"]
    return line


def group_of(row):
    """这一行 (已经过了 unfold) 在哪一段连续帧里: 返回那一段的记号; 不在段里返回 None. 记号怎么用见 mark_runs."""
    if row.get("段"):                                            # "帧"填了三个数的行展开来的
        return row["段"]
    if row.get("帧") == common.ONE_OF_RUN and not common.run_problem(row):
        return common.ONE_OF_RUN                                 # 手工一帧一行写的
    return None


def mark_runs(lines, groups):
    """给连续帧标上是哪一段: 同一段的句子, "run" 填同一个数 (这一集里从 1 数起); 不在段里的不填.
    播放器靠它知道读者手点左右时哪几句要当成一整段跳 —— 它自己不猜.
    lines 是这一集的句子; groups[k] 是第 k 句的记号: 挨着的、记号相同的句子是一段, None 是不在段里. 记号有两种:
        表里一行"帧"填了三个数的      那一行展开出来的所有帧同一个记号 (unfold 给的), 带台词的第一帧也在内
        手工一帧一行写、"帧"填"连"的   记号就是"连": 挨在一起的"连"是一段
    两段挨着也分得开, 只要其中一段是展开来的."""
    number, last = 0, None
    for line, group in zip(lines, groups):
        if group is not None:
            if group != last:
                number += 1
            line["run"] = number
        last = group


def load_cards(problems):
    """script/cards.csv -> {"开头": [句, ...], "结尾": [句, ...]}"""
    cards = {slot: [] for slot in CARD_SLOTS}
    path = common.path("script", "cards.csv")
    if not os.path.exists(path):
        return cards
    for n, row in enumerate(read_rows(path), 1):
        where = f"cards.csv 第 {n} 张"
        slot = row.get("位置", "")
        if slot not in cards:
            problems.append(f'{where}: "位置"只能填 开头 / 结尾, 填的是"{slot}"')
            continue
        line = to_line({**row, "类型": "字卡"}, where, problems)
        if line:
            cards[slot].append(line)
    return cards


def sync_images(used, problems):
    """dist/img 里只留用到的图: 缺的从 frames/ 抄来, 多的删掉."""
    img_dir = common.path("dist", "img")
    os.makedirs(img_dir, exist_ok=True)
    copied = size = 0
    for name in sorted(used):
        found = glob.glob(common.path("frames", "*", name))
        if not found:
            problems.append(f"找不到图片 {name}")
            continue
        src, dst = found[0], os.path.join(img_dir, name)
        if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
            shutil.copyfile(src, dst)
            copied += 1
        size += os.path.getsize(src)
    removed, stuck = 0, []
    for name in sorted(os.listdir(img_dir)):
        if name not in used and not name.startswith("."):
            try:
                os.remove(os.path.join(img_dir, name))
                removed += 1
            except OSError:                  # 系统不让删 (文件夹只读、文件被占着): 不停下, 但要说出来
                stuck.append(name)
    if stuck:
        problems.append(f"dist/img 里有 {len(stuck)} 张用不上的图没删掉 (系统不让删), 如 {stuck[0]}; 成品里多着这几张")
    print(f"图片: {len(used)} 张, {size / 1e6:.1f} MB (新抄 {copied} 张, 删掉 {removed} 张)")


def sync_player():
    """player/ 下的文件抄到 dist/.
    index.html 里给 player.js / style.css 的地址挂上内容指纹 (?v=xxxx), 并把指纹交给播放器去取台词:
    内容一变地址就变, 浏览器不会再拿旧文件配新数据."""
    src_dir = common.path("player")
    names = [n for n in sorted(os.listdir(src_dir)) if not n.startswith(".")]
    h = hashlib.sha1()
    for path in [os.path.join(src_dir, n) for n in names] + sorted(glob.glob(common.path("dist", "data", "*.json"))):
        with open(path, "rb") as f:
            h.update(f.read())
    build = h.hexdigest()[:8]
    for n in names:
        if n == "index.html":
            with open(os.path.join(src_dir, n), encoding="utf-8") as f:
                html = f.read()
            html = html.replace('href="style.css"', f'href="style.css?v={build}"')
            html = html.replace('<script src="player.js"></script>',
                                f'<script>window.BUILD="{build}"</script>\n<script src="player.js?v={build}"></script>')
            with open(common.path("dist", n), "w", encoding="utf-8") as f:
                f.write(html)
        else:
            shutil.copyfile(os.path.join(src_dir, n), common.path("dist", n))
    print("播放器:", ", ".join(names), f"(版本 {build})")


def export_all():
    """导出全部, 返回发现的问题 (每条一句话)."""
    problems = []
    data_dir = common.path("dist", "data")
    os.makedirs(data_dir, exist_ok=True)

    tables = sorted(glob.glob(common.path("script", "ep[0-9][0-9].csv")))
    cards = load_cards(problems)
    episodes, used_images = [], set()
    for k, table in enumerate(tables):
        ep = os.path.basename(table)[:-len(".csv")]                 # ep01
        lines, groups = [], []
        rows = common.number_lines(read_rows(table))
        for row in rows:
            wrong = common.run_problem(row)
            if wrong:
                problems.append(f"{ep} 第 {row['行']} 行: {wrong}; 这一行没有当成连续帧")
        for row in common.unfold(rows):          # "帧"填了三个数的行在这里展开成一帧一行
            line = to_line(row, f"{ep} 第 {row['行']} 行", problems)
            if line:
                lines.append(line)
                groups.append(group_of(row))
        mark_runs(lines, groups)
        if k == 0:
            lines = cards["开头"] + lines
        if k == len(tables) - 1:
            lines = lines + cards["结尾"]
        write_json(os.path.join(data_dir, ep + ".json"), {"lines": lines})
        used_images.update(line["img"] for line in lines if "img" in line)
        episodes.append(ep)
        print(f"{ep}: {len(lines)} 句")

    write_json(os.path.join(data_dir, "index.json"), {"episodes": episodes})
    for path in glob.glob(os.path.join(data_dir, "*.json")):       # 表已经不在了的集, 成品里也撤掉
        if os.path.basename(path)[:-len(".json")] not in episodes + ["index"]:
            os.remove(path)

    sync_images(used_images, problems)
    sync_player()
    return problems


def main():
    if len(sys.argv) > 1:
        print("(现在每次都导出全部, 多写的参数不起作用)")
    for p in export_all():
        print("  !", p)


if __name__ == "__main__":
    main()
