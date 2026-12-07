"""测试共用: 让测试找得到 tools/ 下的脚本; 再给一个临时的空仓库, 测试在里面随便写文件.

跑全部测试 (在仓库根目录下):
    python3 -m unittest discover -s tests
"""
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ("", "exports", "frames", "ocr"):
    sys.path.insert(0, os.path.join(REPO, "tools", sub))

import common


class TempRepo(unittest.TestCase):
    """每条测试开一个临时目录当仓库 (common.ROOT 指过去), 跑完删掉, 再指回真仓库."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self._real_root = common.ROOT
        common.ROOT = self.root

    def tearDown(self):
        common.ROOT = self._real_root
        shutil.rmtree(self.root)

    def put(self, relpath, content=""):
        """在临时仓库里写一个文件."""
        file = os.path.join(self.root, relpath)
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, "wb" if isinstance(content, bytes) else "w") as f:
            f.write(content)
        return file

    def table(self, relpath, fields, rows):
        """在临时仓库里写一张表. rows 是一行行的值, 顺序同 fields."""
        file = os.path.join(self.root, relpath)
        os.makedirs(os.path.dirname(file), exist_ok=True)
        common.write_table(file, fields, [dict(zip(fields, r)) for r in rows])
        return file
