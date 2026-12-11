"""paths.resolve_base_dir 的离线单测：frozen/源码两种基准目录解析。"""
import os
import unittest

from arktools.paths import resolve_base_dir


class TestResolveBaseDir(unittest.TestCase):
    def test_frozen_returns_executable_dir(self):
        # 打包后（frozen=True）：基准目录 = 可执行文件所在目录
        got = resolve_base_dir(True, r"C:\apps\x.exe", r"C:\x\arktools\paths.py")
        self.assertEqual(got, os.path.dirname(r"C:\apps\x.exe"))
        self.assertEqual(got, r"C:\apps")

    def test_source_returns_repo_root(self):
        # 源码运行（frozen=False）：基准目录 = 仓库根 = dirname(dirname(package_file))
        pkg_file = r"C:\repo\arktools\paths.py"
        got = resolve_base_dir(False, r"C:\py\python.exe", pkg_file)
        self.assertEqual(got, os.path.dirname(os.path.dirname(pkg_file)))
        self.assertEqual(got, r"C:\repo")


if __name__ == "__main__":
    unittest.main()
