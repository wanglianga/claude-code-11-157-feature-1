#!/usr/bin/env python3
"""对正在运行的 uvicorn 服务（真实 HTTP）执行黄金样例剧本。

用法：
  1) 以独立数据库启动服务：
     cd backend && JOURNAL_DB_PATH=data/live_check.db .venv/bin/python -m app.seed --reset
     JOURNAL_DB_PATH=data/live_check.db .venv/bin/python -m uvicorn app.main:app --port 8001
  2) python scripts/live_walkthrough.py http://127.0.0.1:8001
"""
import sys

import httpx

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "backend"))

from app.scenario import run_golden_flow  # noqa: E402


class LiveClient:
    """适配 scenario.Flow 所使用的 TestClient 接口（request/post + Response）。"""

    def __init__(self, base_url: str):
        self._c = httpx.Client(base_url=base_url, timeout=60.0)

    def request(self, method: str, path: str, **kwargs):
        return self._c.request(method, path, **kwargs)

    def post(self, path: str, **kwargs):
        return self._c.post(path, **kwargs)


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001"
    client = LiveClient(base)
    flow = run_golden_flow(client, log=print)
    failed = [c for c in flow.checks if not c["ok"]]
    print(f"\nLIVE HTTP 走查：{len(flow.checks)} 项检查，失败 {len(failed)} 项。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
