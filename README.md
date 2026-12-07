# 馒馒来妖梦 · 精剪版

《馒馒来妖梦与看明白就很恐怖的克苏鲁神话》的手机网页版播放器，以及把原片做成它的一套工具。同人作品，非盈利。

## 目录

```
script/                    台词表 —— 内容唯一的源头
  ep01.csv                   每集一张
  cards.csv                  开头、结尾的字卡
player/                    播放器 —— 播放器唯一的源头
  index.html  style.css  player.js
tools/                     只在本机跑的脚本
  common.py                  各脚本共用的: 路径、命名、时间、读写表、字幕带位置
  fetch_video.sh             从 B 站取原片
  ocr/ocr_subs.py            原片硬字幕 -> OCR 表
  frames/grab_frames.py      截图
  exports/merge_script.py    起一张新的台词表
  ocr/band_sheets.py         校对用: 出字幕带拼图
  check_script.py            校对用: 台词表自查
  exports/export_json.py     台词表 -> 成品
  preview.py                 本地实时预览
tests/                     测试
deploy/publish.sh          发布到线上
docs/字幕校对标准.md        OCR 字幕怎么改、哪些不改
raw/video/                 原片              (不进仓库)
raw/ocr/                   OCR 表
frames/                    截图              (不进仓库, 可照台词表重建)
dist/                      成品, 生成出来的   (不进仓库, 不手改)
```

## 集与话

两个词分开用，两套名字各管各的：

| | 是什么 | 名字 | 出现在 |
|---|---|---|---|
| **集** | 成品里的一段，读者看到的 | `ep02` | `script/ep02.csv`、`dist/data/ep02.json`、地址里的 `#ep02` |
| **话** | 原片里的一段，下载来的 | `p03`；一话分成几个 P 时 `p04-1` | `raw/video/p04-1.mp4`、`raw/ocr/p04-1_ocr.csv`、`frames/p04-1/p04-1_0075.webp` |

一集可以由几话里的若干段拼成（第 1 集 = `p03` 的一段接 `p02` 的一段），所以集号和话号对不上是正常的。

## 数据怎么流

```
B 站
   │ fetch_video.sh
   ▼
原片 raw/video/pNN.mp4
   │ ocr_subs.py
   ▼
OCR 表 raw/ocr/pNN_ocr.csv ──grab_frames.py──▶ 截图 frames/pNN/
   │ merge_script.py (只在起一集时用一次)
   ▼
台词表 script/epNN.csv   ◀── 删句、校对、改措辞都在这里
字卡   script/cards.csv
   │ export_json.py                    player/ ──┐
   ▼                                             ▼
成品 dist/  (data/*.json + img/ + 播放器三个文件)
   │ preview.py (本地看)   /   deploy/publish.sh (上线)
```

只往下流，不往回流：`dist/` 和 `deploy/<站点名>/` 里的东西都是生成的，改了也会在下一次导出时被盖掉。

## 常用命令

都在仓库根目录下执行。

| 要做的事 | 命令 |
|---|---|
| 本地实时预览 | `python3 tools/preview.py`，然后开 `http://localhost:8000` |
| 发布到线上 | `deploy/publish.sh youmu` |
| 只导出，不预览不发布 | `python3 tools/exports/export_json.py` |
| 台词表自查 | `python3 tools/check_script.py`（只查某一集：后面加集号） |
| 跑测试 | `python3 -m unittest discover -s tests` |

预览开着的时候，`script/` 或 `player/` 里的文件一保存，会自动重新导出，页面自己刷新。

## 台词表的约定

表和代码之间的全部约定都在这一节。改约定时，先改这里，再改 `export_json.py` 和 `player.js`。

### script/epNN.csv

一行是一句。导出按行的先后，从上往下演。

| 列 | 填什么 | 导出时 |
|---|---|---|
| 集 | 这是第几集 | 不看（集数以文件名为准） |
| 序号 | 这一集内从 1 数的行号，指认某一行用 | 不看 |
| 类型 | 留空、`字卡`、`画面`、`整帧` 四者之一，见下 | 变成 JSON 的 `type` |
| 层 | `桌边` 或 `故事`（尚未启用） | 变成 `layer`，播放器目前不用 |
| 说话人 | 谁在说（尚未启用） | 变成 `who`，播放器目前不显示 |
| 中文 | 台词 | 变成 `zh` |
| 英文 | 英文台词（尚未启用） | 变成 `en` |
| 图片 | `frames/` 下的文件名，不带目录。多句可以填同一张 | 变成 `img`，图抄进 `dist/img/` |
| 音频 | 尚未启用 | 不看 |
| 时长 | 这一句停多久，毫秒。空着（或者表里没有这一列）就照下面「类型」一节的规矩算 | 变成 `ms` |
| 原话、原序号、起、止、字色 | 这一句的出处：原片哪一话（填话的名字，如 `p04-1`）、OCR 表里的第几句、起止时间、字幕颜色 | 不看；`band_sheets.py` 和 `grab_frames.py --fill` 靠它们回原片找画面 |

三条规则：

- **「中文」留空的行不演。** 想临时拿掉一句又不想删行，清空它的中文即可。（「画面」行本来就没有台词，除外。）
- **图片可以共用。** 画面没变的相邻几句填同一个文件名。
- **除字卡外，每一行都该有图片。** 没填的，导出时会在末尾用 `!` 列出来。

### 「类型」的四种取值

| 类型 | 屏幕上 | 停多久（1× 速度） |
|---|---|---|
| 留空 | 普通台词：上图下字 | 600 毫秒 + 每字 90 毫秒 |
| `字卡` | 黑底白字、居中，不配图。「中文」里用 `｜` 换行 | 同上，但至少 4 秒 |
| `画面` | 只放图，没有字。给原片里没有字幕的动作画面用 | 2 秒 |
| `整帧` | 只放图，没有字，但图不裁，连字幕带那一截一起露出来。给骰子板这类字就在图里的画面用。「中文」里可以留着板上文字的抄录，不显示 | 2 秒 |

时长写在 `player/player.js` 的 `dwell()` 里，都会除以速度档。哪一句要另外的时长，在「时长」一列填毫秒数，这一句就照填的算（同样除以速度档）。

相邻两句的「中文」一模一样时（几个人先后说同一句话），换句之间字会先灭 150 毫秒，再连图带字一起亮，看得出是新的一句。这是播放器自己判断的，表里不用标。

### script/cards.csv

属于整部作品、不属于某一集的字卡。

| 列 | 填什么 |
|---|---|
| 位置 | `开头` 或 `结尾` |
| 中文 | 字卡的文字，用 `｜` 换行 |
| 英文 | 尚未启用 |

导出时，「开头」的并到第一集最前面，「结尾」的并到最后一集最后面；同一位置有多张，按表里的先后。以后加了新的一集，结尾的字卡自动挪到新的最后一集。

## 成品的形状

```
dist/
  index.html  style.css  player.js
  data/index.json     {"episodes": ["ep01", "ep02", ...]}
  data/epNN.json      {"lines": [{"zh": "…", "img": "p03_0029.webp"}, {"zh": "", "img": "…", "type": "still"}, …]}
  img/                只有用到的图
```

- 一句里可能有的键：`zh`、`en`、`img`、`type`（`card`、`still` 或 `full`）、`ms`、`layer`、`who`。空着的不写。
- 播放器先取 `index.json`，再按清单一集一集取；一集演完自动接下一集。
- `index.html` 里引用 `player.js`、`style.css` 的地址，以及播放器取 JSON 的地址，后面都挂着一个 `?v=xxxxxxxx`。这是全部内容算出来的指纹：内容一变它就变，浏览器不会拿旧的播放器去配新的数据。

### 播放器里的句号 ≠ 表里的序号

播放器左下角的「57 / 208」数的是成品里的句子：字卡算一句，「中文」留空的行不算。所以它和表里的「序号」可能差几位。地址末尾的 `#57` 用的是播放器的数。

地址末尾可以写：`#57`（这一集第 57 句）、`#ep02`（那一集开头）、`#ep02-57`。

## 做新的一集

下面以「第 3 集取自第 5 话」为例。话的名字自己起，照 `p05`、`p05-1` 的样子。

1. 取片：`tools/fetch_video.sh p05 BV号 第几P`，得到 `raw/video/p05.mp4`。要在自己电脑的终端里跑。
2. 识别字幕：`python3 tools/ocr/ocr_subs.py p05`，得到 `raw/ocr/p05_ocr.csv`。
3. 读 OCR 表，定下要哪几段序号。
4. 截图：`python3 tools/frames/grab_frames.py p05 10-120`。
5. 起台词表：`python3 tools/exports/merge_script.py 3 p05:10-120`，得到 `script/ep03.csv`。几段、几话拼在一起就接着往后写：`... 3 p05:10-60 p05:75-120 p06:3-88`。
6. 校对「中文」列：`python3 tools/ocr/band_sheets.py 3` 出拼图，照 `docs/字幕校对标准.md` 对着改；改完 `python3 tools/check_script.py 3` 自查。
7. `python3 tools/preview.py`，边看边在表里删句、改句。
8. `deploy/publish.sh youmu` 上线。

第 2、4、6 步的拼图需要 `opencv-python`；第 2 步另需 `rapidocr_onnxruntime`。

### 手工补一行

OCR 漏掉的句子、原片里没有字幕的画面，表里没有，要手工补：

1. 截图：`python3 tools/frames/grab_frames.py p03 --at 00:09:11 --name p03_0166a`。文件名的惯例是前一句的图片名后面加一个字母。
2. 在台词表里插一行：「图片」填 `p03_0166a.webp`，「原话」填 `p03`，「起」「止」填这个画面在原片里的起止时间，「原序号」留空。有台词就填「中文」；没有台词的画面，「类型」填 `画面`。

「原话」「起」「止」三格就是这张图的出处，不能空：`--fill` 重建截图时，手工补的图截在「起」「止」的正中。

### 截图丢了

`frames/` 不进仓库。丢了或者换了电脑：`python3 tools/frames/grab_frames.py --fill 2`，照第 2 集的台词表把缺的图补回来（原片要在 `raw/video/` 里）。

## 几条规矩

1. 内容只在 `script/` 里改，播放器只在 `player/` 里改。
2. 加一集是加数据，不是加代码。代码里出现「只为某一集写的判断」，就是该停下来想一想的信号。
3. 表与代码的约定只写在本文件「台词表的约定」一节。
4. 一次性的脚本和备份文件用完就删，git 历史里留着。
5. 小步提交，提交前看差异。
6. 改了 `tools/` 里的代码，跑一遍测试：`python3 -m unittest discover -s tests`。

## 已知的不足

- `deploy/publish.sh` 里内嵌了一份 sitegen 流水线的副本。sitegen 那边日后有改动，这里不会跟着变。
- 原片（`raw/video/`）只在本机，没有备份。`frames/` 可以照台词表重建，但前提是原片还在。
- 「层」「说话人」「英文」「音频」四列还没有被播放器用上。
- 「画面」的 2 秒、字卡的 4 秒是全局的，不能逐行指定。
- 播放时屏幕常亮只在 https 或 localhost 下有效，手机走局域网地址预览时不生效。
- 离线缓存尚未做。
- `tools/fetch_video.sh` 里的取法是 2026 年 12 月试出来的，依赖 B 站当时的情况，哪天不通了要重新试。
- 测试只管 `tools/` 下的 Python 脚本。播放器（`player/player.js`）和两个 shell 脚本没有自动测试，仍靠预览时肉眼看。
