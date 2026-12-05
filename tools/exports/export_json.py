#!/usr/bin/env python3
"""台词表 -> 播放器用的 JSON, 并把用到的图片收进 dist/img

用法:
    python export_json.py 1          # script/ep01.csv -> dist/data/ep01.json
    python export_json.py            # script/ 下所有 epXX.csv

每次导出还会把 player/ 下的网页文件同步到 dist/, 所以 dist/ 整个就是能直接打开的成品:
    python3 -m http.server -d dist 8000     然后浏览器开 http://localhost:8000

JSON 的形状:
    {"ep": 1, "lines": [{"zh": "...", "en": "...", "img": "ep03_0029.webp", "layer": "", "who": ""}, ...]}
空着的 en / layer / who 不写进去. 图片按文件名取, 播放器到 img/ 下找.
"层"填"字卡"的行是黑底白字的字卡(同人声明、署名), 不配图, 中文里用 ｜ 换行.
dist/img 里没有任何一集用到的图片会被删掉.
"层"填"画面"的行没有台词, 只放一张图停一下(原片里没有字幕的动作画面).
其余"中文"为空的行跳过(在表里把一句的中文清空, 就等于删掉这一句).
"""
import csv
import glob
import hashlib
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEYS = [("zh", "中文"), ("en", "英文"), ("img", "图片"), ("layer", "层"), ("who", "说话人")]


def find_image(name):
    hits = glob.glob(os.path.join(ROOT, "frames", "*", name))
    return hits[0] if hits else None


def export(table):
    ep = int(re.search(r"ep(\d+)\.csv$", table).group(1))
    img_dir = os.path.join(ROOT, "dist", "img")
    data_dir = os.path.join(ROOT, "dist", "data")
    os.makedirs(img_dir, exist_ok=True)
    os.makedirs(data_dir, exist_ok=True)

    lines, images, problems = [], set(), []
    with open(table, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            zh = (row.get("中文") or "").strip()
            still = (row.get("层") or "").strip() == "画面"      # 没有台词、只放一张图的行
            if not zh and not still:
                continue
            line = {k: (row.get(col) or "").strip() for k, col in KEYS}
            card = line["layer"] == "字卡"
            if card:
                line["zh"] = line["zh"].replace("｜", "\n")     # 字卡里用 ｜ 表示换行
            line = {k: v for k, v in line.items() if v or k == "zh" or (k == "img" and not card)}
            if card:
                pass
            elif not line["img"]:
                problems.append(f"序号 {row.get('序号')}: 没有图片")
            else:
                images.add(line["img"])
            lines.append(line)

    copied = size = 0
    for name in sorted(images):
        src = find_image(name)
        if not src:
            problems.append(f"找不到图片 {name}")
            continue
        dst = os.path.join(img_dir, name)
        if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
            shutil.copyfile(src, dst)
            copied += 1
        size += os.path.getsize(src)

    out = os.path.join(data_dir, f"ep{ep:02d}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"ep": ep, "lines": lines}, f, ensure_ascii=False, separators=(",", ":"))

    print(f"{os.path.relpath(out, ROOT)}: {len(lines)} 句, {os.path.getsize(out) / 1024:.0f} KB; "
          f"图片 {len(images)} 张, {size / 1e6:.1f} MB (本次复制 {copied} 张)")
    for p in problems:
        print("  !", p)


def sync_player():
    """player/ 下非空的文件抄到 dist/.
    index.html 里给 player.js / style.css 的地址挂上内容指纹 (?v=xxxx), 并把指纹交给播放器去取台词:
    内容一变地址就变, 浏览器不会再拿旧文件配新数据."""
    src_dir, dst_dir = os.path.join(ROOT, "player"), os.path.join(ROOT, "dist")
    names = [n for n in sorted(os.listdir(src_dir))
             if not n.startswith(".") and os.path.getsize(os.path.join(src_dir, n)) > 0]
    h = hashlib.sha1()
    for path in [os.path.join(src_dir, n) for n in names] + sorted(glob.glob(os.path.join(dst_dir, "data", "*.json"))):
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
            with open(os.path.join(dst_dir, n), "w", encoding="utf-8") as f:
                f.write(html)
        else:
            shutil.copyfile(os.path.join(src_dir, n), os.path.join(dst_dir, n))
    print("player -> dist:", ", ".join(names), f"(版本 {build})")


def prune_images():
    """删掉 dist/img 里没有任何一集引用的图片"""
    used = set()
    for path in glob.glob(os.path.join(ROOT, "dist", "data", "ep*.json")):
        with open(path, encoding="utf-8") as f:
            used.update(l["img"] for l in json.load(f)["lines"] if l.get("img"))
    img_dir = os.path.join(ROOT, "dist", "img")
    extra = [n for n in sorted(os.listdir(img_dir)) if n not in used and not n.startswith(".")]
    removed = 0
    for n in extra:
        try:
            os.remove(os.path.join(img_dir, n)); removed += 1
        except OSError:
            pass
    if extra:
        print(f"dist/img: 多余 {len(extra)} 张, 已删 {removed} 张")


def main():
    if len(sys.argv) > 1:
        tables = [os.path.join(ROOT, "script", f"ep{int(a):02d}.csv") for a in sys.argv[1:]]
    else:
        tables = sorted(glob.glob(os.path.join(ROOT, "script", "ep[0-9][0-9].csv")))
    for t in tables:
        export(t)
    prune_images()
    sync_player()


if __name__ == "__main__":
    main()
