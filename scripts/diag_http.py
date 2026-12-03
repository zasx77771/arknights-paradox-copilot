"""诊断 HTTP：对比无 UA / 有 UA 访问 prts.maa.plus。"""
import urllib.request


def get(url, ua=None):
    headers = {"Accept": "application/json"}
    if ua:
        headers["User-Agent"] = ua
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read(200)
            return r.status, body[:160]
    except Exception as e:  # noqa: BLE001
        return "ERR", repr(e)


def main():
    lvl = "https://prts.maa.plus/arknights/level/v2?lite=true"
    qry = "https://prts.maa.plus/copilot/query?level_keyword=mem_judge_1&order_by=hot&limit=5&page=1"
    for name, url in (("level", lvl), ("query", qry)):
        print(f"[{name}] no-UA ->", get(url))
        print(f"[{name}] UA    ->", get(url, "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"))


if __name__ == "__main__":
    main()
