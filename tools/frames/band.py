"""字幕带那一截 (画面最下面的四分之一) 里有什么: 有没有字幕框, 框上压没压着东西, 没框的话那一截是不是空的

不单独跑, 给别的脚本借:
    gaps.py              空当里的画面该补成"画面"还是"整帧"
    missed.py            空当里的帧带不带字幕框 (带框才谈得上漏了台词)
    check_frames.py      --cropped: 要裁掉字幕带的行, 裁了会不会少东西

认框不认颜色, 认框的上沿. 字幕框是一条半透明的色带, 各话颜色不一样 (p03、p05 青, p07、p11 蓝, p08、p09 紫),
同一话里从左到右还有深浅, 所以颜色靠不住 —— 早先 gaps.py 照 p09 的紫色量过一组数, 到 p07、p11 上一帧都认不出.
各话都有的是框顶上那条横贯画面的亮线: 就在 common.BAND_TOP 那一行或它下面一两行, 一个像素高, 比紧挨着它下面的框身亮出一截;
框后面是黑是白它都在. 所以问的是"这条亮线露出来多少" (top_line).

数是量出来的 (2026-12, 前十一集台词表用到的 2665 张图, 都是 512x384):
    带台词的 2257 张        亮线露出来的占 0.94 以上
    手、板子压在框上的      0.70 到 0.91 (第十一集伸进框里的黑手 0.82, 压着框的 HP 板 0.74; 第三集压着框的分镜 0.91)
    板子把框挡掉一半的      0.3 到 0.6
    没有框的                0.3 以下 (骰子板、整幅的画面、黑场)
所以 0.6 以上算有框 (BOX), 0.92 以上算上沿完整 (WHOLE).
没有框的时候那一截里有没有东西, 看细节 (detail): 空场景、渐变的底、黑场是 0; 整幅的画面 0.025 以上 (最低的是第四集一帧淡入到一半的人脸).
有框、框里没有字的时候, 细节多半也是 0 (框后面的空场景被抹平了); 框底下透着板子上的字、密的线条的在 0.06 以上.
"""
import cv2
import numpy as np

import common

LINE = 12         # 亮线比它下面的框身亮出这么多 (灰度), 这一列才算露着亮线
BOX = 0.6         # 亮线露出来的占到这么多, 算有字幕框
WHOLE = 0.92      # 占到这么多, 算框的上沿是完整的; 有框却不到这个数, 是有不透明的东西压在框上
EDGE = 6          # 量细节时四边各让开几个像素 (框的描边、画面的黑边)
STEP = 6          # 抹平之后左右相邻两点亮度差出这么多, 算一处细节 (压缩的噪点在 3 以下)
BUSY = 0.02       # 没有框时, 字幕带里细节占到这么多, 算那一截里有画面
DENSE = 0.06      # 有框时, 框里细节占到这么多, 算框底下透着字或密的线条

# 字幕带那一截是哪一种 (what 的四种回答)
BOXED = "有框"            # 有字幕框, 上沿完整: 裁掉只少了框和框后面那一点
COVERED = "框被压着"      # 有字幕框, 上沿缺了一截: 有不透明的东西 (手、板子) 压在框上, 裁掉就把它切断了
PICTURE = "没框有画"      # 没有字幕框, 那一截是画面的一部分 (骰子板、整幅的画): 裁掉就少了四分之一
EMPTY = "没框也没画"      # 没有字幕框, 那一截里也没有东西 (黑的、一片渐变): 裁不裁一样


def top_line(frame, band_top=common.BAND_TOP):
    """字幕框上沿那条亮线露出来多少 (占画面宽度的比例, 0 到 1). 亮线在哪一行各话差一行, 所以连着看三行, 取露得最多的."""
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.int16)
    top = int(grey.shape[0] * band_top)
    return max(float((grey[row] - grey[row + 2:row + 5].mean(axis=0) > LINE).mean()) for row in range(top, top + 3))


def has_box(frame, band_top=common.BAND_TOP):
    """这一帧上有没有字幕框."""
    return top_line(frame, band_top) >= BOX


def detail(frame, band_top=common.BAND_TOP):
    """字幕带那一截里有多少细节 (0 到 1): 轻轻抹一遍之后, 左右相邻两点亮度差得多的点占多少.
    空的底是 0; 有画面、有字就不是. 框里的字幕也算细节, 所以带台词的帧这个数没有用."""
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
    band = grey[int(grey.shape[0] * band_top) + EDGE:grey.shape[0] - EDGE, EDGE:grey.shape[1] - EDGE]
    return float((np.abs(np.diff(cv2.GaussianBlur(band, (5, 5), 0), axis=1)) > STEP).mean())


def what(frame, band_top=common.BAND_TOP):
    """字幕带那一截是哪一种: BOXED / COVERED / PICTURE / EMPTY."""
    line = top_line(frame, band_top)
    if line >= WHOLE:
        return BOXED
    if line >= BOX:
        return COVERED
    return PICTURE if detail(frame, band_top) >= BUSY else EMPTY


def needs_whole(frame, band_top=common.BAND_TOP):
    """这一帧裁掉字幕带会不会少东西 (会 = 该用"整帧"). 只认得出两种: 没有框、那一截是画面的; 有东西压在框上的.
    透过框看得见的东西 (人物的下半身、框后面的板子) 要不要露全, 这里判断不了 —— 每一句台词的框后面都有人."""
    return what(frame, band_top) in (COVERED, PICTURE)
