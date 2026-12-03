"""Task 4 作业检索测试：命中校验（防静默全量）、短码解析、详情字符串 content 解析。"""
import json
import pathlib
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

import arktools.prts.copilot_repo as repo
from arktools.prts.http import PrtsError

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text("utf-8"))


class TestCopilotRepo(unittest.TestCase):
    def test_match_filters_out_wrong_stage(self):
        summ = _load("copilot_query_sample.json")["data"]["data"]
        with mock.patch.object(repo, "query_copilots", return_value=summ):
            cid = repo.first_matching_copilot_id("mem_demkni_1")
            self.assertEqual(cid, 111335)

    def test_match_returns_none_when_no_stage_name_matches(self):
        # 全是别的关卡的作业：必须判为未命中，而不是把第一条当结果（防静默全量）
        summ = _load("copilot_query_sample.json")["data"]["data"]
        with mock.patch.object(repo, "query_copilots", return_value=summ):
            self.assertIsNone(repo.first_matching_copilot_id("mem_demkni_99"))

    def test_shortcode(self):
        self.assertEqual(repo.parse_shortcode("prts://s123"), ("operation-set", 123))
        self.assertEqual(repo.parse_shortcode("prts://123"), ("operation", 123))
        self.assertEqual(repo.parse_shortcode("maa://123"), ("legacy", 123))
        with self.assertRaises(ValueError):
            repo.parse_shortcode("http://x")

    def test_shortcode_invalid_number(self):
        with self.assertRaises(ValueError):
            repo.parse_shortcode("prts://sabc")
        with self.assertRaises(ValueError):
            repo.parse_shortcode("maa://")

    def test_get_copilot_parses_string_content(self):
        env = _load("copilot_detail_sample.json")
        with mock.patch.object(repo, "http_get_json", return_value=env):
            obj = repo.get_copilot(111335)
            self.assertIn("actions", obj)
            self.assertEqual(obj["stage_name"], "mem_demkni_1")

    def test_get_copilot_non_string_content_raises(self):
        env = {"status_code": 200, "data": {"content": {"already": "dict"}}}
        with mock.patch.object(repo, "http_get_json", return_value=env):
            with self.assertRaises(PrtsError):
                repo.get_copilot(1)

    def test_get_copilot_bad_json_raises(self):
        env = {"status_code": 200, "data": {"content": "not-json"}}
        with mock.patch.object(repo, "http_get_json", return_value=env):
            with self.assertRaises(PrtsError):
                repo.get_copilot(1)

    def test_query_copilots_params_and_path(self):
        env = _load("copilot_query_sample.json")
        captured = {}

        class R:
            status = 200

            def __init__(self, payload):
                self._p = payload

            def read(self):
                return self._p

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_client(req, timeout=15.0):
            captured["url"] = req.full_url
            return R(json.dumps(env).encode())

        rows = repo.query_copilots("mem_demkni_1", client=fake_client)
        self.assertEqual(len(rows), 2)
        u = urlparse(captured["url"])
        self.assertTrue(u.path.endswith("/copilot/query"))
        q = parse_qs(u.query)
        self.assertEqual(q["level_keyword"], ["mem_demkni_1"])
        self.assertEqual(q["order_by"], ["hot"])
        self.assertEqual(q["limit"], ["50"])
        self.assertEqual(q["page"], ["1"])


if __name__ == "__main__":
    unittest.main()
