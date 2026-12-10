# 馒馒来妖梦 · 掌上精剪版

《馒馒来妖梦与看明白就很恐怖的克苏鲁神话》的手机网页读本：把原作 32 话的跑团实况剪成一条直线，打开就演，一句一句自己往下走。

A fan-made, non-profit mobile web reader that condenses Kafka Asagiri's Call of Cthulhu replay series *Yukkuri Youmu to Hontou wa Kowai Cthulhu Shinwa* into a tap-through, auto-playing digest.

👉 **https://youmu.tekelili.dev**

---

## 🎲 这是什么

- 原作是朝雾卡夫卡 2012–2013 年在 niconico 连载的克苏鲁神话 TRPG 实况，全 32 话
- 本项目只删不增：不改编、不加戏，高光台词一字不动
- 画面取自原片截帧，上图下字；手机竖屏为主
- 目前已上线 7 集，照连载的方式往后出

## ▶️ 怎么看

| 操作 | 效果 |
|---|---|
| 点屏幕中间 | 暂停 / 继续 |
| 点右侧、左侧 | 下一句 / 上一句 |
| 拖进度条 | 在本集内跳转 |
| 点「第 N 集」 | 打开目录，换集 |
| 点速度档 | 0.75× / 1× / 1.5× / 2× 轮换 |

电脑上：`Space` 暂停，`←` `→` 跳句，`Esc` 收起目录。

- **打开即播**：没有标题画面，没有新手引导
- **记得进度**：速度档、看到哪一集、每集停在第几句，都存在读者自己的浏览器里
- **可以指路**：地址末尾写 `#ep02-57`，直接落到第 2 集第 57 句
- **演出还原**：字卡、无字画面、骰子板整帧、连续帧动作，各有各的停留时间

## 🧱 怎么做出来的

```
B 站原片 ──▶ 硬字幕 OCR ──▶ 台词表 (CSV) ──▶ JSON + 截图 ──▶ 播放器
```

- **台词表是唯一的源头**：一行一句，删句、校对、改措辞都在表里做
- **播放器**：HTML + CSS + 原生 JS，三个文件，不用框架，不用现成引擎
- **工具链**：Python 脚本负责 OCR、截帧、自查、导出
- **部署**：纯静态站点，托管于 Cloudflare Pages

```
script/     台词表，每集一张 CSV
player/     播放器 (index.html / style.css / player.js)
tools/      取片、OCR、截帧、校对、导出、本地预览
tests/      测试
deploy/     发布脚本
docs/       开发手册、字幕校对标准
```

## 🛠️ 本地运行

```bash
python3 tools/preview.py                  # 本地预览，开 http://localhost:8000
python3 -m unittest discover -s tests     # 跑测试
```

原片与截图体积大，不在仓库里；预览需要本机备有这两样。

## 🗺️ 尚未做的

- 英文版（中文定稿后再配）
- 声音
- 离线缓存

## 📜 声明

同人作品，非盈利。

- 原作：朝雾卡夫卡
- 中文字幕：吃了鼠标果实的键盘侠（bilibili）
- 制作：魯嵯離侘

故事、台词与画面的权利属于原作者及各角色的原主。本仓库的代码未附带开源许可。
