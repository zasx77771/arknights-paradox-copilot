"""Task 2 作业站 HTTP 客户端测试：信封解析、状态码校验、参数编码、get_data。

不真联网——全部用注入的 _opener 假实现。
"""
import json
import unittest
from urllib.parse import parse_qs, urlparse

from arktools.prts.http import http_get_json, get_data, PrtsError, BASE_URL


def fake_opener(payload_bytes, http_status=200, capture=None):
    """返回一个符合 _opener(req, timeout) 签名的假实现。"""

    class R:
        status = http_status

        def read(self):
            return payload_bytes

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _opener(req, timeout=15.0):
        if capture is not None:
            capture.append(req)
        return R()

    return _opener


class TestHttp(unittest.TestCase):
    def test_base_url(self):
        self.assertEqual(BASE_URL, "https://prts.maa.plus")

    def test_ok_envelope(self):
        op = fake_opener(json.dumps({"status_code": 200, "data": [1, 2]}).encode())
        env = http_get_json("https://x/y", {"a": 1}, _opener=op)
        self.assertEqual(env["data"], [1, 2])

    def test_get_data(self):
        env = http_get_json(
            "https://x/y", _opener=fake_opener(json.dumps({"status_code": 200, "data": {"k": 1}}).encode())
        )
        self.assertEqual(get_data(env), {"k": 1})

    def test_non_200_status_code_raises(self):
        op = fake_opener(json.dumps({"status_code": 404, "message": "no"}).encode())
        with self.assertRaises(PrtsError):
            http_get_json("https://x/y", _opener=op)

    def test_http_error_status_raises(self):
        op = fake_opener(json.dumps({"status_code": 200}).encode(), http_status=500)
        with self.assertRaises(PrtsError):
            http_get_json("https://x/y", _opener=op)

    def test_params_encoded_with_doseq(self):
        cap = []
        op = fake_opener(json.dumps({"status_code": 200, "data": []}).encode(), capture=cap)
        http_get_json(
            "https://x/copilot/query",
            {"level_keyword": ["a", "b"], "limit": 50},
            _opener=op,
        )
        self.assertEqual(len(cap), 1)
        q = parse_qs(urlparse(cap[0].full_url).query)
        # doseq=True 时列表应展开成同名多值
        self.assertEqual(q["level_keyword"], ["a", "b"])
        self.assertEqual(q["limit"], ["50"])

    def test_invalid_json_raises(self):
        op = fake_opener(b"not-json")
        with self.assertRaises(PrtsError):
            http_get_json("https://x/y", _opener=op)


if __name__ == "__main__":
    unittest.main()
