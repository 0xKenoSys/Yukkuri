"""tools/frames/grab_frames.py 和 check_frames.py: 只测"读表、算出该去哪截"和"两张图是不是同一帧"的部分, 不碰视频"""
import contextlib
import io
import os
import unittest

import helper

try:
    import cv2
    import numpy as np
    import grab_frames
    import check_frames
except ImportError:                      # 这台机器没装 opencv, 截图本来也跑不了
    grab_frames = None

try:
    import loop
    loop.pillow()
except (ImportError, SystemExit):        # 没装 opencv 或者 Pillow, 动图做不了
    loop = None

OCR = ["话", "序号", "中文", "图片", "起", "止"]
SCRIPT = ["类型", "中文", "图片", "原话", "原序号", "起", "止"]


def quiet(run, *args):
    """跑一个会往屏幕上打字的函数, 字不要, 只要它返回的东西."""
    with contextlib.redirect_stdout(io.StringIO()):
        return run(*args)


@unittest.skipIf(grab_frames is None, "没装 opencv-python")
class Sources(helper.TempRepo):
    def setUp(self):
        super().setUp()
        self.table("raw/ocr/p01_ocr.csv", OCR, [
            ["p01", "1", "甲", "p01_0001.webp", "00:00:10.000", "00:00:12.000"],
            ["p01", "2", "乙", "p01_0001.webp", "00:00:12.000", "00:00:14.000"],
        ])

    def test_where_each_image_comes_from(self):
        self.table("script/ep01.csv", SCRIPT, [
            # 用 p01_0001 的第一句 (OCR 序号 1) 已经从台词表里删掉了, 剩下的是 OCR 序号 2 这一句:
            # 仍然回 OCR 表里序号 1 的中点去截, 和当初是同一帧
            ["", "乙", "p01_0001.webp", "p01", "2", "00:00:12.000", "00:00:14.000"],
            # 手工补的: 照这一行自己的 原话 / 起 / 止
            ["画面", "", "p01_0002a.webp", "p01", "", "00:00:20.000", "00:00:24.000"],
            # 手工补的, 但出处没填全
            ["画面", "", "p01_0002b.webp", "p01", "", "", ""],
            # 字卡没有图
            ["字卡", "完", "", "", "", "", ""],
        ])
        self.assertEqual(grab_frames.sources("ep01"), {
            "p01_0001.webp": ("p01", 11.0),
            "p01_0002a.webp": ("p01", 22.0),
            "p01_0002b.webp": None,
        })

    def test_loops_come_from_the_same_place(self):
        # 动图的出处和单帧的图是一个规矩, 只是从那一帧起连着取几帧
        self.table("script/ep01.csv", SCRIPT, [
            ["", "甲", "p01_0001_loop.webp", "p01", "1", "00:00:10.000", "00:00:12.000"],
            ["续", "甲", "p01_0001a_loop.webp", "p01", "", "00:00:12.500", "00:00:13.500"],
        ])
        self.assertEqual(grab_frames.sources("ep01"), {
            "p01_0001_loop.webp": ("p01", 11.0),
            "p01_0001a_loop.webp": ("p01", 13.0),
        })

    def test_says_which_rule_gave_the_origin(self):
        # --where: 每张图回哪里截、凭哪一条规矩; 问得到帧率的连第几帧一起说, 动图说连着取几帧
        self.table("script/ep01.csv", SCRIPT, [
            ["", "乙", "p01_0001.webp", "p01", "2", "00:00:12.000", "00:00:14.000"],
            ["画面", "", "p01_0002a.webp", "p01", "", "00:00:20.000", "00:00:24.000"],
            ["画面", "", "p01_0002b.webp", "p01", "", "00:00:30.000", "00:00:30.000"],
            ["续", "乙", "p01_0002c_loop6.webp", "p01", "", "00:00:40.000", "00:00:42.000"],
            ["画面", "", "p01_0002d.webp", "p01", "", "", ""],
        ])
        self.assertEqual(quiet(check_frames.where, "ep01", lambda part: 20.0), [
            "p01_0001.webp: p01 00:00:11.000 第 220 帧  (OCR 表第 1 句的中点)",
            "p01_0002a.webp: p01 00:00:22.000 第 440 帧  (台词表里头一个用它的那一行, 起止的中点)",
            "p01_0002b.webp: p01 00:00:30.000 第 600 帧  (台词表里头一个用它的那一行, 起止填的就是这一帧)",
            "p01_0002c_loop6.webp: p01 00:00:41.000 第 820 帧, 从这一帧起连着取 6 帧  (台词表里头一个用它的那一行, 起止的中点)",
            "p01_0002d.webp: 出处不全 (这一行的 原话 / 起 / 止 没填全)",
        ])
        self.assertIn("p01 00:00:11.000  (", quiet(check_frames.where, "ep01")[0])   # 临时仓库里没有原片: 不说第几帧

    def test_loop_that_runs_past_its_sentence(self):
        # 每秒 20 帧. 动图从出处 (中点) 起连着取; 取到的帧过了出处那一句的"止"两帧以上才报
        self.table("script/ep01.csv", SCRIPT, [
            ["", "甲", "p01_0001_loop.webp", "p01", "1", "00:00:10.000", "00:00:12.000"],        # OCR 第 1 句 10-12 秒: 中点 11, 到止有 20 帧, 取 8 帧
            ["续", "甲", "p01_0001a_loop.webp", "p01", "", "00:00:12.500", "00:00:13.100"],      # 中点 12.8, 到止 6 帧, 取 8 帧: 过了 2 帧, 不报
            ["续", "甲", "p01_0001b_loop.webp", "p01", "", "00:00:14.000", "00:00:14.500"],      # 中点 14.25, 到止 5 帧, 取 8 帧: 过了 3 帧
            ["续", "甲", "p01_0001c_loop16.webp", "p01", "", "00:00:15.000", "00:00:16.000"],    # 中点 15.5, 到止 10 帧, 取 16 帧
            ["续", "甲", "p01_0001d_loop.webp", "p01", "", "00:00:17.000", "00:00:17.000"],      # 起止是同一个时间点: 不查
        ])
        found = check_frames.loops_too_long("ep01", lambda part: 20.0)
        self.assertEqual([line.split(":")[0] for line in found], ["p01_0001b_loop.webp", "p01_0001c_loop16.webp"])
        self.assertIn("只有 5 帧", found[0])
        self.assertIn("_loop10", found[1])
        self.assertEqual(check_frames.loops_too_long("ep01"), [])                # 临时仓库里没有原片

    def test_runs_are_unfolded(self):
        # 连续帧: 表里一行, 每一帧各有各的文件名, 时间从"起"按"帧"里写的间隔往后推
        self.table("script/ep01.csv", SCRIPT + ["时长", "帧"], [
            ["", "甲", "p01_0001a.webp", "p01", "1", "00:00:10.000", "00:00:10.000", "", "3/200/150"],
        ])
        self.assertEqual(grab_frames.sources("ep01"), {
            "p01_0001a.webp": ("p01", 10.0),
            "p01_0001a_02.webp": ("p01", 10.2),
            "p01_0001a_03.webp": ("p01", 10.4),
        })

    def test_cut_at_end(self):
        # 一段连续帧的最后一帧换没换镜头: 前面一直小动, 末了猛地一跳才算
        cut = check_frames.cut_at_end
        self.assertTrue(cut([2, 2, 2, 2, 3, 113]))            # 眼睛变色多取了一帧, 落到大厅上
        self.assertFalse(cut([2, 2, 2, 2, 3]))                # 少取一帧就好了
        self.assertFalse(cut([25, 42, 30, 68]))               # 画面一直在晃: 末一步大, 可前面也大
        self.assertFalse(cut([8, 8, 9, 31]))                  # 跳得不够大
        self.assertFalse(cut([113]))                          # 只有两帧, 没有"前面"可比
        self.assertFalse(cut([]))

    def test_runs_past_cut_needs_the_video(self):
        self.table("script/ep01.csv", SCRIPT + ["时长", "帧"], [
            ["画面", "", "p01_0001a.webp", "p01", "", "00:00:10.000", "00:00:10.000", "", "9/208/208"],
        ])
        self.assertEqual(check_frames.runs_past_cut("ep01"), [])                # 临时仓库里没有原片: 不查, 也不出错

    def test_step_that_is_not_whole_frames(self):
        # 每秒 24 帧的片子里隔 200 毫秒是 4.8 帧: 报出来. 隔 208 (5 帧) 的、问不到帧率的不报
        self.table("script/ep01.csv", SCRIPT + ["时长", "帧"], [
            ["画面", "", "p01_0001a.webp", "p01", "", "00:00:10.000", "00:00:10.000", "", "9/200/200"],
            ["画面", "", "p01_0001b.webp", "p01", "", "00:00:20.000", "00:00:20.000", "", "9/208/208"],
            ["画面", "", "p01_0001c.webp", "p01", "", "00:00:30.000", "00:00:30.000", "", "三帧"],
        ])
        found = check_frames.odd_steps("ep01", lambda part: 24.0)
        self.assertEqual(len(found), 1)
        self.assertIn("第 2 行", found[0])
        self.assertIn("208", found[0])                                        # 顺带说该填多少
        slow = check_frames.odd_steps("ep01", lambda part: 20.0)               # 每秒 20 帧: 200 合 4 帧, 208 不合
        self.assertEqual(len(slow), 1)
        self.assertIn("第 3 行", slow[0])
        self.assertEqual(check_frames.odd_steps("ep01", lambda part: None), [])
        self.assertEqual(check_frames.odd_steps("ep01"), [])                    # 临时仓库里没有原片

    def test_which_rows_share_a_picture(self):
        row = lambda **cells: {**{"类型": "", "中文": "甲", "图片": "p01_0001.webp", "原话": "p01", "原序号": "3", "帧": ""}, **cells}
        self.assertEqual(check_frames.shared(row()), "p01_0003.webp")           # 用着第 1 句的图: 它自己的该叫这个
        for cells in (dict(原序号="1"),                      # 就是它自己的图
                      dict(原序号=""),                       # 手工补的行
                      dict(图片="p01_0001a.webp"),           # 手工补的图
                      dict(图片="p01_0001_loop.webp"),       # 动图
                      dict(图片="p01_0005.webp"),            # 名字里的序号比它自己的还大: 不是按表截时并的
                      dict(类型="续"), dict(类型="整帧"),
                      dict(中文=""),                         # 不演的行
                      dict(原话="p02"), dict(图片="")):
            self.assertIsNone(check_frames.shared(row(**cells)), cells)

    def test_ranges(self):
        self.assertEqual(grab_frames.parse_ranges("41-43, 54"), {41, 42, 43, 54})


@unittest.skipIf(grab_frames is None, "没装 opencv-python")
class Orphans(helper.TempRepo):
    """--orphans: frames/ 里哪一集都没用到的图"""

    def setUp(self):
        super().setUp()
        self.table("script/ep01.csv", SCRIPT + ["帧"], [
            ["", "甲", "p01_0001.webp", "p01", "1", "00:00:10.000", "00:00:12.000", ""],
            ["画面", "", "p01_0001a.webp", "p01", "", "00:00:13.000", "00:00:13.000", "3/200/200"],   # 连续帧: 三帧都算用到
            ["", "乙", "p01_0002_loop.webp", "p01", "2", "00:00:14.000", "00:00:16.000", ""],
        ])
        for name in ("p01_0001.webp", "p01_0001a.webp", "p01_0001a_02.webp", "p01_0001a_03.webp", "p01_0002_loop.webp",
                     "p01_0001b.webp", "p01_0002.webp",                    # 换帧留下的; 改成动图之前的那一张
                     "p02_0001.webp"):                                      # 第 2 话: 还没有哪一集用到
            self.put(f"frames/{name[:3]}/{name}", b"image")

    def files(self, *parts):
        return sorted(os.listdir(os.path.join(self.root, "frames", *parts)))

    def test_lists_without_touching(self):
        self.assertEqual(quiet(check_frames.orphans), {"p01": ["p01_0001b.webp", "p01_0002.webp"]})
        self.assertEqual(len(self.files("p01")), 7)                         # 不加 apply: 一张都不动

    def test_apply_moves_them_aside(self):
        quiet(check_frames.orphans, None, True)
        self.assertEqual(self.files("p01"), ["p01_0001.webp", "p01_0001a.webp", "p01_0001a_02.webp", "p01_0001a_03.webp",
                                             "p01_0002_loop.webp"])
        self.assertEqual(self.files("_unused", "p01"), ["p01_0001b.webp", "p01_0002.webp"])   # 挪开, 不删
        self.assertEqual(self.files("p02"), ["p02_0001.webp"])              # 没有台词表在用的话整个不动
        self.assertEqual(quiet(check_frames.orphans), {})                   # 挪开的不再算在 frames/<话>/ 里

    def test_only_the_parts_asked_for(self):
        self.table("script/ep02.csv", SCRIPT, [["", "丙", "p02_0005.webp", "p02", "5", "00:00:10.000", "00:00:12.000"]])
        self.assertEqual(set(quiet(check_frames.orphans)), {"p01", "p02"})
        self.assertEqual(set(quiet(check_frames.orphans, ["p02"])), {"p02"})


@unittest.skipIf(grab_frames is None, "没装 opencv-python")
class Cropped(helper.TempRepo):
    """--cropped: 要裁掉字幕带的行, 裁了会不会少东西. 图是现画的 (画法同 test_band.py), 照存图的压法存进 frames/"""

    def setUp(self):
        super().setUp()
        import test_band
        boxed = test_band.frame(box=test_band.BLUE)
        pictures = {
            "p01_0001.webp": boxed,                                             # 台词: 框是完整的
            "p01_0002.webp": test_band.frame(box=test_band.BLUE, over=(120, 200)),   # 台词: 一只手伸进了框里
            "p01_0002a.webp": test_band.frame(low=True),                        # 画面: 没有框, 整幅的画
            "p01_0002b.webp": test_band.frame(),                                # 画面: 没有框, 那一截也是空的
            "p01_0002c.webp": self.under(boxed),                                # 画面: 框底下透着密的线条
            "p01_0002d.webp": test_band.frame(low=True),                        # 整帧: 不裁, 不查
            "p01_0002e.webp": test_band.frame(low=True),                        # 画面: 和 0002a 一样, 可是记在豁免表里
        }
        for name, picture in pictures.items():
            grab_frames.save(picture, name, 80)
        self.table("script/ep01.csv", SCRIPT, [
            ["", "“甲”", "p01_0001.webp", "p01", "1", "00:00:10.000", "00:00:12.000"],
            ["", "“乙”", "p01_0002.webp", "p01", "2", "00:00:12.000", "00:00:14.000"],
            ["", "“丙”", "p01_0002.webp", "p01", "3", "00:00:14.000", "00:00:16.000"],     # 共用上一句的图: 只列一次
            ["画面", "", "p01_0002a.webp", "p01", "", "00:00:17.000", "00:00:17.000"],
            ["画面", "", "p01_0002b.webp", "p01", "", "00:00:18.000", "00:00:18.000"],
            ["画面", "", "p01_0002c.webp", "p01", "", "00:00:19.000", "00:00:19.000"],
            ["整帧", "", "p01_0002d.webp", "p01", "", "00:00:20.000", "00:00:20.000"],
            ["画面", "", "p01_0002e.webp", "p01", "", "00:00:21.000", "00:00:21.000"],
            ["画面", "", "p01_0002f.webp", "p01", "", "00:00:22.000", "00:00:22.000"],     # frames/ 里没有这张图: 不查
        ])

    def under(self, frame):
        """框身上画一排细的竖条, 比框身稍亮: 框后面的板子透出来的字."""
        made = frame.copy()
        made[156:196, 20:300:6] = made[156:196, 20:300:6] + 60
        return made

    def test_what_cropping_would_lose(self):
        found = quiet(check_frames.cropped, "ep01", ["p01_0002e.webp"])
        self.assertEqual(found, [("3", "p01_0002.webp", check_frames.ON_BOX),
                                 ("5", "p01_0002a.webp", check_frames.NO_BOX),
                                 ("7", "p01_0002c.webp", check_frames.UNDER_BOX)])

    def test_under_the_box_only_for_stills(self):
        # 带台词的行框上有字, 量不出底下透着什么: 不拿"框里细节多"去报
        dense = self.under(check_frames.first_frame("p01_0001.webp"))
        self.assertEqual(check_frames.lost_by_cropping(dense, "画面"), check_frames.UNDER_BOX)
        self.assertIsNone(check_frames.lost_by_cropping(dense, ""))
        self.assertIsNone(check_frames.lost_by_cropping(dense, "续"))

    def test_exempt_table_is_read_from_the_real_standard(self):
        # 表头写在 check_frames.CROP_TABLE; 文档里得有这张表, 不然记了豁免也读不到
        import check_script
        with open(os.path.join(helper.REPO, *check_script.STANDARD), encoding="utf-8") as f:
            found = "| " + " | ".join(check_frames.CROP_TABLE) + " |" in f.read()
        self.assertTrue(found, "docs/字幕校对标准.md 里没有表头是「裁掉也无妨的图 | 理由」的那张表")


@unittest.skipIf(grab_frames is None, "没装 opencv-python")
class SameFrame(unittest.TestCase):
    """--check 靠这两样认: 现有的图和重截出来的, 是不是同一帧"""

    def frame(self, moved=0):
        """现画一帧: 底上一片斜纹, 中间一个方块. moved 把方块往右挪几个像素 (动作里的下一帧)."""
        y, x = np.mgrid[0:120, 0:160]
        picture = np.zeros((120, 160, 3), np.uint8)
        picture[..., 0] = (x + y) % 256
        picture[40:80, 30 + moved:70 + moved] = (40, 200, 240)
        return picture

    def stored(self, picture):
        """存进 frames/ 再读出来的样子: 压过一遍 webp."""
        _, data = cv2.imencode(".webp", picture, [cv2.IMWRITE_WEBP_QUALITY, 80])
        return cv2.imdecode(data, cv2.IMREAD_COLOR)

    def test_distance(self):
        have = self.stored(self.frame())
        self.assertEqual(check_frames.distance(have, self.frame(), 80), 0)             # 同一帧, 同一个压法
        self.assertGreater(check_frames.distance(have, self.frame(moved=6), 80), 1)    # 动作里的下一帧
        self.assertIsNone(check_frames.distance(None, self.frame(), 80))
        self.assertIsNone(check_frames.distance(have, None, 80))
        self.assertIsNone(check_frames.distance(have[:60], self.frame(), 80))          # 尺寸不一样

    def test_small_change_shows_in_one_block(self):
        # 人物只动了眼和嘴: 整幅平均几乎看不出, 差得最大的那一小块却很明显
        calm, blink = self.frame(), self.frame()
        blink[48:56, 40:52] = (10, 10, 10)                                    # 方块上一小条变黑
        a, b = grab_frames.picture(calm), grab_frames.picture(blink)
        self.assertLess(float(np.abs(a - b).mean()), 4.0)                     # 早先只看这个: 当成同一画面
        self.assertGreater(grab_frames.most_changed(a, b), grab_frames.LIMIT)
        self.assertEqual(grab_frames.most_changed(a, a), 0)
        stored = grab_frames.picture(self.stored(calm))                       # 同一帧压过一遍: 噪点够不上
        self.assertLess(grab_frames.most_changed(a, stored), grab_frames.LIMIT)
        self.assertEqual(grab_frames.picture(calm).shape[0], int(120 * 0.74))  # 只比字幕带以上

    def test_clearly_better(self):
        better = check_frames.clearly_better
        self.assertEqual(better(0.0, {}), 0)                                  # 一模一样, 用不着看别的帧
        self.assertEqual(better(3.1, {-1: 0.0, 1: 4.2}), -1)                  # 表里记晚了一帧
        self.assertEqual(better(2.6, {-1: 3.9, 1: 1.5, 2: 4.0}), 1)           # 换了机器压法不同, 仍然看得出记早了一帧
        self.assertEqual(better(1.9, {-1: 1.88, 1: 1.93, 2: 1.9}), 0)         # 画面没动, 几帧都一样: 不算记错


@unittest.skipIf(loop is None, "没装 opencv-python 或 Pillow")
class Loop(unittest.TestCase):
    """动图: 连着几帧存成一张自己循环的 webp"""

    def frames(self, start=0):
        """现画一段抖动: 方块隔一帧回一次原位, 中间那一帧偏出去. start 是从这一段的第几帧取起."""
        offsets = [0, 5, 0, -4, 0, 6, 0, -3, 0, 2, 0, -6]
        return [SameFrame.frame(None, moved=offsets[start + k]) for k in range(loop.FRAMES)]

    def test_round_trip(self):
        data = loop.encode(self.frames(), 20, 80)
        back = loop.decode(data)
        self.assertEqual(len(back), loop.FRAMES)                                # 一帧不少
        self.assertEqual(back[0].shape, self.frames()[0].shape)
        self.assertGreater(float(np.abs(back[0].astype(int) - back[1]).mean()), 1)   # 帧和帧确实不一样: 存下来的是动的

    def test_distance(self):
        have = loop.decode(loop.encode(self.frames(), 20, 80))
        self.assertEqual(loop.distance(have, self.frames(), 80), 0)             # 同一段, 同一个压法
        self.assertGreater(loop.distance(have, self.frames(start=1), 80), 1)    # 出处记晚了一帧
        self.assertIsNone(loop.distance(have, None, 80))
        self.assertIsNone(loop.distance(have, self.frames()[:4], 80))           # 帧数不一样
        self.assertIsNone(loop.distance(None, self.frames(), 80))

    def test_take_stops_when_the_video_runs_out(self):
        class Cap:                                                              # 只剩 3 帧的片子
            left = 3
            def read(self):
                self.left -= 1
                return (self.left >= 0, "帧")
        self.assertIsNone(loop.take(Cap()))
        self.assertEqual(loop.take(Cap(), 3), ["帧"] * 3)


if __name__ == "__main__":
    unittest.main()
