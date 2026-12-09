"""player/: 把播放器放进真的浏览器里, 像读者那样点一遍

这一个文件要另外装东西才跑; 没装就整个跳过, 不算失败:
    pip install playwright
    playwright install chromium        机器上本来就有 Chrome 的话, 这一步可以不做

做法: 临时搭一个两集的小仓库 (表现写, 图是现画的色块), 用真的导出脚本导出成品, 起一个本机网站,
拿不带窗口的浏览器打开, 点、拖、看屏幕上的字和图. 所以它连"表 -> 导出 -> 播放器"这一路的约定一起验了.
页面里的钟由测试来拨 (clock.run_for), "停多久"这一类不用真的等.
"""
import contextlib
import functools
import http.server
import io
import os
import shutil
import struct
import tempfile
import threading
import time
import unittest
import zlib

import helper
import common
import export_json
import merge_script

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def png(rgb, width=640, height=480):
    """现画一张纯色的图 (4:3, 和原片一样). 文件名照截图的规矩叫 .webp, 浏览器是看内容认格式的, 不碍事."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    row = b"\x00" + bytes(rgb) * width
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def line(text="", image="", kind="", ms="", frames=""):
    """台词表里的一行, 只填测试关心的几格. frames 是"帧"一格 (连续帧); 填了它, 出处那几格也得填上."""
    cells = dict.fromkeys(merge_script.COLUMNS, "")
    cells.update(类型=kind, 中文=text, 图片=image, 时长=ms, 帧=frames)
    if frames:
        cells.update(原话=image[:3], 起="00:00:01.000", 止="00:00:01.000")
    return cells


# 第一集导出来是 8 句 (最前面多一张开头的字卡, 中文留空的那一行不演), 下面各条测试里说的"第几句"都照这个数:
#   1 字卡   2 第一句   3 啊恰—   4 啊恰—   5 画面   6 整帧   7 画面 (时长 120, 连续帧)   8 第一集最后一句
EP01 = [
    line("第一句", "p01_0001.webp"),
    line("啊恰—", "p01_0001.webp"),
    line("啊恰—", "p01_0003.webp"),                    # 字和上一句一模一样
    line("", "p01_0003a.webp", kind="画面"),
    line("板上的字", "p01_0005.webp", kind="整帧"),
    line("", "p01_0005a.webp", kind="画面", ms="120", frames="连"),     # 手工一帧一行写的连续帧 (这里只有一帧)
    line("", "p01_0006.webp"),                         # 中文留空: 不演
    line("第一集最后一句", "p01_0007.webp"),
]
# 第二集导出来是 4 句:   1 第二集第一句   2 整帧   3 整帧   4 第二集最后一句
EP02 = [
    line("第二集第一句", "p02_0001.webp"),
    line("板一", "p02_0002.webp", kind="整帧"),
    line("板二", "p02_0003.webp", kind="整帧"),        # 两块板挨着
    line("第二集最后一句", "p02_0003.webp"),
]
# 第三集导出来是 8 句. 表里只有四行, 中间两行各是一段连续帧 ("帧"一格填了的), 导出时展开:
#   1 前一句   2 3 4 边走边说 (带台词的一段, 三帧; 最后一帧多停一会儿)   5 6 画面 (紧挨着的另一段, 两帧)
#   7 后一句   8 字卡 (结尾)
EP03 = [
    line("前一句", "p03_0001.webp"),
    line("边走边说", "p03_0002a.webp", ms="300", frames="3/100/100"),
    line("", "p03_0004a.webp", kind="画面", frames="2/100/100"),
    line("后一句", "p03_0005.webp"),
]
CARDS = [["开头", "片名｜精剪版", ""], ["结尾", "完", ""]]


def build_site(root):
    """在 root 下搭一个小仓库, 导出成品, 返回 dist/ 的路径."""
    def put(relpath, data):
        file = os.path.join(root, relpath)
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, "wb") as f:
            f.write(data)

    for ep, rows in (("ep01", EP01), ("ep02", EP02), ("ep03", EP03)):
        for n, row in enumerate(common.unfold(rows)):          # 连续帧: 每一帧都要有图
            if row["图片"]:
                put(os.path.join("frames", row["图片"][:3], row["图片"]), png((40 * n % 256, 90, 160)))
        os.makedirs(os.path.join(root, "script"), exist_ok=True)
        common.write_table(os.path.join(root, "script", ep + ".csv"), merge_script.COLUMNS, rows)
    common.write_table(os.path.join(root, "script", "cards.csv"), ["位置", "中文", "英文"],
                       [dict(zip(["位置", "中文", "英文"], card)) for card in CARDS])
    shutil.copytree(os.path.join(helper.REPO, "player"), os.path.join(root, "player"))

    real_root, common.ROOT = common.ROOT, root                 # 让导出脚本以为 root 就是仓库
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            problems = export_json.export_all()
    finally:
        common.ROOT = real_root
    assert problems == [], problems
    return os.path.join(root, "dist")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipIf(sync_playwright is None, "没装 playwright, 播放器的测试跳过")
class Player(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp()
        cls.server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(Quiet, directory=build_site(cls.root)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/"
        cls.playwright = sync_playwright().start()
        cls.browser = None
        for how in ({}, {"channel": "chrome"}):                # 先找 playwright 自己装的, 再找机器上的 Chrome
            try:
                cls.browser = cls.playwright.chromium.launch(**how)
                break
            except Exception:
                pass
        if cls.browser is None:
            cls.tearDownClass()
            raise unittest.SkipTest("找不到能用的浏览器, 播放器的测试跳过")

    @classmethod
    def tearDownClass(cls):
        if cls.browser:
            cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.root)

    def setUp(self):
        # 每条测试一个全新的读者: 手机大小的屏幕, 浏览器里什么都没记过
        self.context = self.browser.new_context(viewport={"width": 390, "height": 844})
        self.page = self.context.new_page()
        self.page.clock.install(time=0)
        self.page.clock.pause_at(1000)                         # 钟停住; 往后只有 wait() 才走

    def tearDown(self):
        self.context.close()

    # ---- 像读者那样做的几件事 ----

    def open(self, where="", at=None):
        """打开播放器. where 是地址末尾的 #…; at 是等到屏幕上出现的句号, 如 "2 / 8"."""
        self.page.goto(self.url + where)
        self.until(lambda: self.count() == (at or "1 / 8"), "台词没有出来")

    def tap(self, where):
        """点屏幕的 左 / 中 / 右."""
        box = self.page.locator("#screen").bounding_box()
        self.page.mouse.click(box["x"] + box["width"] * {"左": 0.15, "中": 0.5, "右": 0.85}[where], box["y"] + 100)

    def wait(self, ms):
        """把页面里的钟往前拨这么多毫秒."""
        self.page.clock.run_for(ms)

    def drag_seek(self, n, release):
        """把进度条拖到第 n 句. release=False 是还按着没松手."""
        self.page.evaluate(
            """([n, release]) => {
                const seek = document.getElementById('seek');
                seek.value = n;
                seek.dispatchEvent(new Event(release ? 'change' : 'input', { bubbles: true }));
            }""", [n, release])

    # ---- 屏幕上现在是什么 ----

    def text(self):
        return self.page.text_content("#text")

    def count(self):
        return self.page.text_content("#count")

    def hint(self):
        return self.page.text_content("#hint")

    def image(self):
        """已经取到、显示在台上的图. 新图还在路上的时候报空 (屏幕上其实还留着旧图, 只是浏览器不肯说是哪张)."""
        return self.page.evaluate("""() => {
            const img = document.getElementById('img');
            return img.complete && img.naturalWidth ? img.currentSrc.split('/').pop() : '';
        }""")

    def has(self, name):
        """#screen 上有没有这个 class: card / full."""
        return name in (self.page.get_attribute("#screen", "class") or "").split()

    def stage_shape(self):
        """台子的 高 / 宽."""
        box = self.page.locator("#stage").bounding_box()
        return box["height"] / box["width"]

    def until(self, check, what):
        """等到 check() 成立. 取台词、取图走的是真的网络, 要等一等; 两秒还不成就算失败."""
        deadline = time.time() + 2
        while time.time() < deadline:
            if check():
                return
            time.sleep(0.02)
        self.fail(what)

    # ---- 测试 ----

    def test_opens_with_the_title_card(self):
        self.open()
        self.assertEqual(self.text(), "片名\n精剪版")
        self.assertTrue(self.has("card"))
        self.assertEqual(self.page.text_content("#tocBtn"), "第 1 集")
        self.assertEqual(self.page.text_content("#speed"), "1×")

    def test_tap_right_and_left(self):
        self.open()
        self.tap("右")
        self.assertEqual((self.count(), self.text()), ("2 / 8", "第一句"))
        self.assertFalse(self.has("card"))
        self.until(lambda: self.image() == "p01_0001.webp", "图没有换上来")
        self.tap("左")
        self.assertEqual(self.count(), "1 / 8")
        self.tap("左")                                         # 已经是整部的第一句, 再往左点不动
        self.assertEqual(self.count(), "1 / 8")

    def test_walks_on_by_itself(self):
        """普通台词停 600 毫秒 + 每字 90 毫秒; 字卡至少 4 秒"""
        self.open()
        self.wait(3999)
        self.assertEqual(self.count(), "1 / 8")
        self.wait(1)
        self.assertEqual(self.count(), "2 / 8")                # "第一句" 三个字: 600 + 3 × 90 = 870
        self.wait(869)
        self.assertEqual(self.count(), "2 / 8")
        self.wait(1)
        self.assertEqual(self.count(), "3 / 8")

    def test_tap_right_just_after_it_walked_on(self):
        """自己刚走到新的一句, 250 毫秒以内点右侧不算数 (手指落下之前闹钟先到了点; 不然刚出来的这一句一闪而过).
        过了这一会儿照常; 连着手点不受影响; 点左侧不在此列; 暂停着的时候也不在此列"""
        self.open("#2", "2 / 8")
        self.wait(870)                                         # 自己走到第 3 句
        self.assertEqual(self.count(), "3 / 8")
        self.tap("右")
        self.assertEqual(self.count(), "3 / 8")
        self.wait(249)
        self.tap("右")
        self.assertEqual(self.count(), "3 / 8")
        self.wait(1)
        self.tap("右")
        self.assertEqual(self.count(), "4 / 8")
        self.tap("右")                                         # 手点之后紧接着再点: 照走
        self.assertEqual(self.count(), "5 / 8")
        self.wait(2000)                                        # 自己走到第 6 句
        self.assertEqual(self.count(), "6 / 8")
        self.tap("左")                                         # 往回点: 照走
        self.assertEqual(self.count(), "5 / 8")
        self.wait(2000)
        self.assertEqual(self.count(), "6 / 8")
        self.tap("中")                                         # 暂停了再点右侧: 照走
        self.tap("右")
        self.assertEqual(self.count(), "7 / 8")

    def test_tap_right_inside_a_run_always_counts(self):
        """一段连续帧当中, 帧自己走一下不算"走到新的一句": 紧接着点右侧, 剩下的照样跳过.
        (帧一两百毫秒就走一下, 要是也挡 250 毫秒, 段里就永远点不动.) 自己走出这一段, 才又算"""
        self.open("#ep03-2", "2 / 8")
        self.wait(100)                                         # 段里自己走了一帧
        self.assertEqual(self.count(), "3 / 8")
        self.tap("右")
        self.assertEqual(self.count(), "5 / 8")                # 落到后一段的头一帧
        self.wait(200)                                         # 后一段两帧演完, 自己走到"后一句"
        self.assertEqual((self.count(), self.text()), ("7 / 8", "后一句"))
        self.tap("右")
        self.assertEqual(self.count(), "7 / 8")
        self.wait(250)
        self.tap("右")
        self.assertEqual(self.count(), "8 / 8")

    def test_fetches_the_rest_of_a_run_ahead(self):
        """往后先取 8 张图; 取满时正落在一段连续帧当中, 就把这一段取完, 不停在半当中; 段后面的不多取.
        现成的三集里没有够长的一段, 所以这一条不经过导出脚本, 直接喂给播放器一集 (格式见 player.js 开头)"""
        frames = ["r%02d.webp" % n for n in range(20)]
        lines = ([{"zh": "前一句", "img": "a.webp"}]
                 + [{"zh": "", "type": "still", "img": f, "ms": 100, "run": 1} for f in frames]
                 + [{"zh": "后一句", "img": "z.webp"}, {"zh": "再后一句", "img": "y.webp"}])
        asked = []

        def picture(route):
            asked.append(route.request.url.split("/")[-1])
            route.fulfill(body=png((90, 90, 90)), content_type="image/png")

        self.page.route("**/data/ep01.json*", lambda route: route.fulfill(json={"lines": lines}))
        self.page.route("**/img/*", picture)
        self.open(at="1 / 23")
        # asked 是浏览器来要图时才记的, 而"来要"这个消息要等测试去问页面一句才收得到: 所以每回都顺带问一下句号
        self.until(lambda: self.count() == "1 / 23" and len(asked) >= 21, "这一段的图没有取全")
        time.sleep(0.2)                                        # 真的等一会儿: 不该再多取
        self.assertEqual(self.count(), "1 / 23")
        self.assertEqual(sorted(asked), ["a.webp"] + frames)

    def test_finger_on_the_picture(self):
        """手指落在图上, 算是点在台子上: 图自己不接手指 (按久了不弹"存储图像", 也拖不走); 连点两下不当成双击放大"""
        self.open("#2", "2 / 8")
        self.until(lambda: self.image() == "p01_0001.webp", "图没有出来")
        box = self.page.locator("#img").bounding_box()
        hit = self.page.evaluate("([x, y]) => document.elementFromPoint(x, y).id",
                                 [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
        self.assertEqual(hit, "stage")
        self.assertEqual(self.page.evaluate("getComputedStyle(document.body).touchAction"), "manipulation")

    def test_same_words_blink(self):
        """相邻两句的字一模一样: 换句之间字先灭 150 毫秒, 再连图带字一起亮"""
        self.open("#3", "3 / 8")
        self.until(lambda: self.image() == "p01_0001.webp", "图没有出来")
        self.tap("右")
        self.assertEqual((self.count(), self.text()), ("4 / 8", ""))
        self.wait(149)
        self.assertEqual(self.text(), "")
        self.assertEqual(self.image(), "p01_0001.webp")        # 字灭着的时候, 图还是上一句的
        self.wait(1)
        self.assertEqual(self.text(), "啊恰—")
        self.until(lambda: self.image() == "p01_0003.webp", "图没有跟着换")

    def test_still_keeps_the_subtitle_band_cropped(self):
        self.open("#5", "5 / 8")
        self.until(lambda: self.image() == "p01_0003a.webp", "图没有出来")
        self.assertEqual(self.text(), "")
        self.assertFalse(self.has("full"))
        self.assertAlmostEqual(self.stage_shape(), 0.75 * common.BAND_TOP, places=2)
        self.wait(1999)                                        # 只放图的停 2 秒
        self.assertEqual(self.count(), "5 / 8")
        self.wait(1)
        self.assertEqual(self.count(), "6 / 8")

    def test_full_shows_the_whole_frame_and_no_text(self):
        self.open("#6", "6 / 8")
        self.until(lambda: self.has("full"), "整帧没有露出来")
        self.assertEqual(self.image(), "p01_0005.webp")
        self.assertEqual(self.text(), "")                      # 表里抄的"板上的字"不显示
        self.assertAlmostEqual(self.stage_shape(), 0.75, places=2)
        self.tap("右")                                         # 离开整帧这一句, 裁切立刻收回去
        self.assertFalse(self.has("full"))

    def test_full_waits_for_its_own_image(self):
        """整帧那一句的图还没取到的时候, 台上是上一句的图: 这时候不能放开裁切, 不然露出来的是旧图的硬字幕"""
        held = []
        self.page.route("**/img/p01_0005.webp", lambda route: held.append(route))     # 把这张图扣住不放
        try:
            self.open("#5", "5 / 8")
            self.until(lambda: self.image() == "p01_0003a.webp", "图没有出来")
            self.tap("右")
            self.assertEqual(self.count(), "6 / 8")
            time.sleep(0.2)                                    # 真的等一会儿: 图被扣着, 等多久都不该露
            self.assertEqual(self.image(), "")
            self.assertFalse(self.has("full"))
            self.assertAlmostEqual(self.stage_shape(), 0.75 * common.BAND_TOP, places=2)
        finally:
            for route in held:                                 # 放行
                route.continue_()
        self.until(lambda: self.has("full"), "图到了之后整帧没有露出来")
        self.assertEqual(self.image(), "p01_0005.webp")

    def test_two_full_frames_in_a_row(self):
        """两块整帧挨着: 后一块的图还没到的时候, 台上是前一块, 接着露着, 不缩回去再弹开"""
        held = []
        self.page.route("**/img/p02_0003.webp", lambda route: held.append(route))
        try:
            self.open("#ep02-2", "2 / 4")
            self.until(lambda: self.has("full"), "前一块没有露出来")
            self.tap("右")
            self.assertEqual(self.count(), "3 / 4")
            time.sleep(0.2)
            self.assertTrue(self.has("full"))
            self.assertAlmostEqual(self.stage_shape(), 0.75, places=2)
        finally:
            for route in held:
                route.continue_()
        self.until(lambda: self.image() == "p02_0003.webp", "后一块的图没有换上来")
        self.assertTrue(self.has("full"))
        self.tap("右")                                         # 下一句是普通台词, 用的还是这张图: 裁回去
        self.assertEqual(self.text(), "第二集最后一句")
        self.assertFalse(self.has("full"))

    def test_duration_column(self):
        """表里"时长"一列填了的, 照它停; 同样除以速度档"""
        self.open("#7", "7 / 8")
        self.wait(119)
        self.assertEqual(self.count(), "7 / 8")
        self.wait(1)
        self.assertEqual(self.count(), "8 / 8")
        self.drag_seek(7, release=True)                        # 点左侧退不到这一帧上 (见下一条), 用进度条回去
        self.assertEqual(self.count(), "7 / 8")
        for label in ("1.5×", "2×"):
            self.page.click("#speed")
            self.assertEqual(self.page.text_content("#speed"), label)
        self.wait(59)                                          # 2×: 120 / 2 = 60
        self.assertEqual(self.count(), "7 / 8")
        self.wait(1)
        self.assertEqual(self.count(), "8 / 8")

    def test_taps_step_over_a_run_of_frames(self):
        """连续帧 (这里是手工一帧一行写的那种: "帧"一格填"连"的行) 手点的时候当成一整段:
        刚看完往回点, 从头重放; 正放着往回点, 整段退过去; 正放着往后点, 剩下的跳过"""
        self.open("#8", "8 / 8")
        self.tap("左")                                         # 第 7 句是 120 毫秒的一帧: 回到这一段的开头重放
        self.assertEqual(self.count(), "7 / 8")
        self.wait(120)                                         # 放完, 自己走回第 8 句
        self.assertEqual(self.count(), "8 / 8")
        self.tap("左")
        self.assertEqual(self.count(), "7 / 8")
        self.tap("左")                                         # 正放着再往回点: 整段退过去, 落到它前面那一句
        self.assertEqual(self.count(), "6 / 8")
        self.tap("右")                                         # 从前一句点进来: 走到这一段的第一帧, 动作照常放
        self.assertEqual(self.count(), "7 / 8")
        self.tap("右")                                         # 正放着: 剩下的跳过
        self.assertEqual(self.count(), "8 / 8")

    def test_paused_taps_go_frame_by_frame(self):
        """暂停着的时候不跳, 一帧一帧走"""
        self.open("#8", "8 / 8")
        self.tap("中")
        self.tap("左")
        self.assertEqual(self.count(), "7 / 8")
        self.wait(60_000)
        self.assertEqual(self.count(), "7 / 8")
        self.tap("左")
        self.assertEqual(self.count(), "6 / 8")

    def test_run_with_words_plays_through(self):
        """带台词的连续帧 (表里一行, "帧"一格填了): 字从头到尾留着不灭, 底下的图一帧一帧换;
        每帧停"帧"里写的毫秒数, 最后一帧停表里"时长"填的"""
        self.open("#ep03-2", "2 / 8")
        self.assertEqual(self.text(), "边走边说")
        self.until(lambda: self.image() == "p03_0002a.webp", "第一帧的图没有出来")
        self.wait(100)
        self.assertEqual((self.count(), self.text()), ("3 / 8", "边走边说"))   # 换了一帧, 字没有灭
        self.until(lambda: self.image() == "p03_0002a_02.webp", "第二帧的图没有换上来")
        self.wait(100)
        self.assertEqual((self.count(), self.text()), ("4 / 8", "边走边说"))
        self.wait(299)                                         # 最后一帧: 300 毫秒
        self.assertEqual(self.count(), "4 / 8")
        self.wait(1)
        self.assertEqual((self.count(), self.text()), ("5 / 8", ""))           # 接着是另一段, 只放图
        self.wait(200)
        self.assertEqual((self.count(), self.text()), ("7 / 8", "后一句"))

    def test_taps_around_two_runs_side_by_side(self):
        """两段连续帧挨着 (2-4 带台词, 5-6 只放图), 手点的时候各算各的一段"""
        self.open("#ep03-7", "7 / 8")
        self.tap("左")                                         # 刚看完后一段: 从它的头一帧重放
        self.assertEqual(self.count(), "5 / 8")
        self.tap("左")                                         # 正放着: 退过这一段. 前面挨着的是另一段, 从那一段的头放起
        self.assertEqual((self.count(), self.text()), ("2 / 8", "边走边说"))
        self.wait(100)
        self.assertEqual(self.count(), "3 / 8")
        self.tap("左")                                         # 正放着带台词的一段 (不管在第几帧): 落到它前面那一句
        self.assertEqual((self.count(), self.text()), ("1 / 8", "前一句"))
        self.tap("右")                                         # 从前一句点进来: 走到头一帧, 照常放
        self.assertEqual(self.count(), "2 / 8")
        self.tap("右")                                         # 正放着: 这一段剩下的跳过, 落到后一段的头一帧
        self.assertEqual(self.count(), "5 / 8")
        self.tap("右")
        self.assertEqual((self.count(), self.text()), ("7 / 8", "后一句"))

    def test_paused_taps_inside_a_run_with_words(self):
        """暂停着的时候, 带台词的一段也是一帧一帧走"""
        self.open("#ep03-4", "4 / 8")
        self.tap("中")
        self.tap("左")
        self.assertEqual((self.count(), self.text()), ("3 / 8", "边走边说"))
        self.tap("左")
        self.assertEqual(self.count(), "2 / 8")
        self.tap("右")
        self.tap("右")
        self.tap("右")
        self.assertEqual(self.count(), "5 / 8")

    def test_pause(self):
        self.open("#2", "2 / 8")
        self.tap("中")
        self.assertEqual(self.hint(), "暂停 · 点中间继续")
        self.wait(60_000)
        self.assertEqual(self.count(), "2 / 8")
        self.tap("中")
        self.assertEqual(self.hint(), "")
        self.wait(870)                                         # 接着走, 这一句从头计时
        self.assertEqual(self.count(), "3 / 8")

    def test_seek_bar(self):
        """拖着的时候只预览字和句号, 图不换, 也不往下走; 松手才跳过去"""
        self.open("#2", "2 / 8")
        self.until(lambda: self.image() == "p01_0001.webp", "图没有出来")
        self.drag_seek(8, release=False)
        self.assertEqual((self.count(), self.text()), ("8 / 8", "第一集最后一句"))
        self.wait(60_000)
        self.assertEqual(self.image(), "p01_0001.webp")
        self.drag_seek(8, release=True)
        self.until(lambda: self.image() == "p01_0007.webp", "松手之后图没有换")
        self.assertEqual((self.count(), self.text()), ("8 / 8", "第一集最后一句"))
        self.assertEqual(self.page.input_value("#seek"), "8")

    def test_seek_back_to_where_it_was(self):
        self.open("#2", "2 / 8")
        self.drag_seek(5, release=False)
        self.assertEqual(self.count(), "5 / 8")
        self.drag_seek(2, release=False)                       # 拖回原处: 恢复原样, 接着走
        self.assertEqual((self.count(), self.text()), ("2 / 8", "第一句"))
        self.wait(870)
        self.assertEqual(self.count(), "3 / 8")

    def test_table_of_contents(self):
        self.open("#2", "2 / 8")
        self.page.click("#tocBtn")
        self.assertTrue(self.page.is_visible("#toc"))
        self.assertEqual(self.page.locator("#toc button").all_text_contents(), ["第 1 集", "第 2 集", "第 3 集"])
        self.wait(60_000)                                      # 目录开着的时候不往下走
        self.assertEqual(self.count(), "2 / 8")
        self.page.keyboard.press("Escape")
        self.assertFalse(self.page.is_visible("#toc"))
        self.page.click("#tocBtn")
        self.page.click("#toc button:nth-child(2)")
        self.until(lambda: self.count() == "1 / 4", "没有换到第二集")
        self.assertFalse(self.page.is_visible("#toc"))
        self.assertEqual(self.text(), "第二集第一句")
        self.assertEqual(self.page.text_content("#tocBtn"), "第 2 集")

    def test_next_episode_follows(self):
        self.open("#8", "8 / 8")
        self.wait(600 + 7 * 90)
        self.until(lambda: self.count() == "1 / 4", "第一集演完没有接第二集")
        self.assertEqual(self.text(), "第二集第一句")
        self.tap("左")                                         # 退回上一集的最后一句
        self.until(lambda: self.count() == "8 / 8", "没有退回第一集")

    def test_back_into_an_episode_that_ends_with_a_run(self):
        """上一集以一段连续帧收尾 (第六集结尾开门的那道光): 从下一集点左侧退回去, 要落在那一段的头一帧.
        落在最后一帧上的话, 它停一两百毫秒就自己走回下一集, 怎么点也退不回去.
        小仓库里没有这样收尾的一集, 这里把第三集截掉末两句 (剩 1 前一句, 2 3 4 一段, 5 6 一段), 清单改成第三集、第二集."""
        def index(route):
            reply = route.fetch()
            route.fulfill(response=reply, json=dict(reply.json(), episodes=["ep03", "ep02"]))

        def cut(route):
            reply = route.fetch()
            data = reply.json()
            route.fulfill(response=reply, json=dict(data, lines=data["lines"][:6]))

        self.page.route("**/data/index.json*", index)
        self.page.route("**/data/ep03.json*", cut)
        self.open("#ep02", "1 / 4")
        self.tap("左")
        self.until(lambda: self.count() == "5 / 6", "退回上一集, 没有落在结尾那一段连续帧的头一帧")
        self.tap("左")                                         # 再点一下: 这一段前面的那一句也是一段, 落在它的头一帧
        self.until(lambda: self.count() == "2 / 6", "在上一集结尾的连续帧里再往回点, 没有退动")

    def test_stops_at_the_end_and_starts_over(self):
        self.open("#ep03-8", "8 / 8")
        self.assertEqual(self.text(), "完")
        self.assertTrue(self.has("card"))
        self.wait(60_000)                                      # 整部的最后一句: 停在这里
        self.assertEqual(self.count(), "8 / 8")
        self.tap("中")                                         # 再点一下, 从头来
        self.until(lambda: self.count() == "1 / 8", "没有回到开头")
        self.assertEqual(self.page.text_content("#tocBtn"), "第 1 集")

    def test_remembers_where_you_were(self):
        self.open("#ep02-4", "4 / 4")
        self.page.click("#speed")
        self.page.goto("about:blank")
        self.open(at="4 / 4")                                  # 地址里什么都不写: 回到上次那一集的那一句
        self.assertEqual(self.text(), "第二集最后一句")
        self.assertEqual(self.page.text_content("#speed"), "1.5×")

    def test_keyboard(self):
        self.open("#2", "2 / 8")
        self.page.keyboard.press("ArrowRight")
        self.assertEqual(self.count(), "3 / 8")
        self.page.keyboard.press("ArrowLeft")
        self.assertEqual(self.count(), "2 / 8")
        self.page.keyboard.press("Space")
        self.assertEqual(self.hint(), "暂停 · 点中间继续")


if __name__ == "__main__":
    unittest.main()
