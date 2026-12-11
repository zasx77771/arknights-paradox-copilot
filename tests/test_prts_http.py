"""Task 2 作业站 HTTP 客户端测试：信封解析、状态码校验、参数编码、get_data。

不真联网——全部用注入的 _opener 假实现。
"""
import json
import unittest
from unittest import mock
from urllib.error import URLError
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


class TestHttpRetry(unittest.TestCase):
    """URLError（含包裹的 SSL 错误）应瞬时重试，最多 _retries 次；HTTPError 不重试。"""

    @staticmethod
    def _ok_response(payload_bytes):
        class R:
            status = 200

            def read(self):
                return payload_bytes

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        return R()

    def test_url_error_retried_then_succeeds(self):
        payload = json.dumps({"status_code": 200, "data": [1]}).encode()
        calls = {"n": 0}

        def flaky(req, timeout=15.0):
            calls["n"] += 1
            if calls["n"] <= 2:
                raise URLError("SSL UNEXPECTED_EOF")
            return self._ok_response(payload)

        with mock.patch("arktools.prts.http.time.sleep") as sleeper:
            env = http_get_json("https://x/y", _opener=flaky, _retries=2)

        self.assertEqual(env["data"], [1])
        self.assertEqual(calls["n"], 3)  # 2 次失败 + 1 次成功
        self.assertEqual(sleeper.call_count, 2)  # 两次重试之间各 sleep 一次

    def test_url_error_exhausted_raises_prts_error(self):
        calls = {"n": 0}

        def always_fail(req, timeout=15.0):
            calls["n"] += 1
            raise URLError("boom")

        with mock.patch("arktools.prts.http.time.sleep"):
            with self.assertRaises(PrtsError):
                http_get_json("https://x/y", _opener=always_fail, _retries=1)

        self.assertEqual(calls["n"], 2)  # 总尝试 _retries + 1

    def test_http_error_not_retried(self):
        from urllib.error import HTTPError

        calls = {"n": 0}

        def http_err(req, timeout=15.0):
            calls["n"] += 1
            raise HTTPError("https://x/y", 503, "busy", None, None)

        with mock.patch("arktools.prts.http.time.sleep") as sleeper:
            with self.assertRaises(PrtsError):
                http_get_json("https://x/y", _opener=http_err, _retries=2)

        self.assertEqual(calls["n"], 1)  # HTTPError 不重试
        self.assertEqual(sleeper.call_count, 0)


if __name__ == "__main__":
    unittest.main()
