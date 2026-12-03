"""Task 3 关卡字典测试：突袭标记、悖论按干员查、未命中返回 None。"""
import json
import pathlib
import unittest

from arktools.prts.level_catalog import parse_levels, LevelCatalog, load_catalog
from arktools.domain.models import Stage

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text("utf-8"))


class TestLevelCatalog(unittest.TestCase):
    def setUp(self):
        self.fx = _load_fixture("levels_sample.json")
        self.cat = LevelCatalog(parse_levels(self.fx["data"]))

    def test_raid_flag(self):
        self.assertTrue(self.cat.find("main_06-07#f#").is_raid)
        self.assertFalse(self.cat.find("main_06-07").is_raid)

    def test_paradox_flag(self):
        self.assertTrue(self.cat.find("mem_demkni_1").is_paradox)
        self.assertFalse(self.cat.find("main_06-07").is_paradox)

    def test_paradox_for_operator(self):
        s = self.cat.paradox_for_operator("塞雷娅")
        self.assertIsNotNone(s)
        self.assertEqual(s.stage_id, "mem_demkni_1")
        self.assertIsNone(self.cat.paradox_for_operator("不存在干员"))

    def test_find_unknown_returns_none(self):
        self.assertIsNone(self.cat.find("no_such_stage"))

    def test_stage_defaults_and_fields(self):
        s = self.cat.find("main_06-07")
        self.assertIsInstance(s, Stage)
        self.assertEqual(s.cat_one, "主题曲")
        self.assertEqual(s.cat_two, "第六章")
        self.assertEqual(s.name, "局部坏死")
        self.assertIsNone(s.width)
        self.assertIsNone(s.height)

    def test_parse_levels_optional_width_height(self):
        rows = [
            {
                "level_id": "x",
                "stage_id": "x",
                "cat_one": "c",
                "cat_two": "",
                "cat_three": "",
                "name": "n",
                "width": 13,
                "height": 8,
            }
        ]
        st = parse_levels(rows)[0]
        self.assertEqual(st.width, 13)
        self.assertEqual(st.height, 8)

    def test_load_catalog_uses_http(self):
        # 注入 client 作为 _opener，load_catalog 走 GET /arknights/level
        payload = json.dumps(self.fx).encode()

        class R:
            status = 200

            def read(self):
                return payload

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        captured = {}

        def fake_client(req, timeout=15.0):
            captured["url"] = req.full_url
            return R()

        cat = load_catalog(client=fake_client)
        self.assertTrue(captured["url"].endswith("/arknights/level"))
        self.assertIsNotNone(cat.find("mem_demkni_1"))


if __name__ == "__main__":
    unittest.main()
