"""动图: 原片里连着的几帧, 存成一张自己循环播放的 webp

给"画面里有一处一直在抖"的镜头用 (第四集龙崎的头像). 抖的那几帧是原片的真帧, 包在一个文件里,
浏览器自己轮着放: 播放器、台词表的列、导出脚本都不用知道它是动图.

不单独跑. 在台词表里把那一行的"图片"改个名, 扩展名前面加 _loop:
    p06_0023.webp -> p06_0023_loop.webp
再跑 grab_frames.py --fill <集>: 它见到 _loop 的名字, 就到这里来取帧、存图. check_frames.py --check 也认得.

取哪几帧: 出处的规矩和单帧的图一样 (见 grab_frames.py 开头), 从那一帧起连着取 FRAMES 帧.
所以从出处那一帧往后的 FRAMES 帧里, 除了在抖的那一处, 画面不能换; 换了, 循环到头会跳一下.

要装 Pillow (opencv 存不了这种图).
"""
import io

import cv2
import numpy as np

import common

# 一张动图几帧. 各话帧率不一样: 每秒 20 帧的 (p01-p06) 8 帧是 0.4 秒, 每秒 24 帧的 (p07 起) 是 0.33 秒.
# 存的时候每帧停多久照原片真的帧率算 (encode), 这里只管取几帧.
# 原片的抖法是隔一帧回一次原位, 所以帧数取双数, 循环的首尾才接得上.
FRAMES = 8


def count(name):
    """这张动图取几帧. 名字里 _loop 后面写了数的照它 (p06_0236_loop6.webp -> 6), 没写的是 FRAMES.
    要另写帧数的情形: 画面里的动作是有固定周期的 (跑步时一上一下), 帧数得是周期的整数倍, 循环的首尾才接得上."""
    m = common.FRAME.fullmatch(name)
    digits = m.group(4)[len("_loop"):] if m and m.group(4) else ""
    return int(digits) if digits else FRAMES


def pillow():
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit("动图要用 Pillow: pip install Pillow")
    return Image


def take(cap, count=FRAMES):
    """从 cap 现在停的位置起, 连着取 count 帧; 有一帧读不到就返回 None."""
    frames = []
    for _ in range(count):
        ok, frame = cap.read()
        if not ok:
            return None
        frames.append(frame)
    return frames


def encode(frames, fps, quality):
    """几帧 -> 一张循环播放的 webp (字节). 每帧停 1000 / fps 毫秒, 和原片一样快."""
    Image = pillow()
    pictures = [Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)) for f in frames]
    out = io.BytesIO()
    pictures[0].save(out, "WEBP", save_all=True, append_images=pictures[1:],
                     duration=round(1000 / fps), loop=0, quality=quality, method=6)
    return out.getvalue()


def decode(source):
    """一张动图 (文件名, 或者字节) -> 它的每一帧."""
    Image = pillow()
    picture = Image.open(io.BytesIO(source) if isinstance(source, bytes) else source)
    frames = []
    for k in range(getattr(picture, "n_frames", 1)):
        picture.seek(k)
        frames.append(cv2.cvtColor(np.array(picture.convert("RGB")), cv2.COLOR_RGB2BGR))
    return frames


def save(frames, name, fps, quality):
    file = common.frame_path(name)
    with open(file, "wb") as f:
        f.write(encode(frames, fps, quality))
    return file


def distance(have, frames, quality):
    """现成的动图和原片里连着的几帧差多少 (平均每个像素); 比不了返回 None.
    和 check_frames.distance 是一个道理: 刚取出来的几帧先照同样的压法压一遍再比, 同一段、同一台机器上是 0."""
    if not have or not frames or len(have) != len(frames) or have[0].shape != frames[0].shape:
        return None
    again = decode(encode(frames, 20, quality))          # 每帧停多久不影响画面, 随便给一个
    return float(np.mean([np.abs(a.astype(np.int16) - b.astype(np.int16)).mean() for a, b in zip(have, again)]))
