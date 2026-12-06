#!/usr/bin/env bash
# 一键复跑本题的全部本地验证：后端 pytest + 黄金样例走查 + 前端类型检查/构建。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/backend/.venv/bin/python"
if [ ! -x "$PY" ]; then PY="/opt/python-3.12/bin/python3"; fi
export PATH="/opt/node-22/bin:$PATH"

echo "== [1/3] 后端 pytest（13 个用例：并发席位/权限/撤稿/换人/安全隔离等） =="
cd "$ROOT/backend"
"$PY" -m pytest tests/ -q

echo
echo "== [2/3] 黄金样例端到端走查（73 项断言，逐日剧本） =="
"$PY" "$ROOT/scripts/walkthrough.py" | tail -6

echo
echo "== [3/3] 前端 TypeScript 严格检查 + 生产构建 =="
cd "$ROOT/frontend"
npm run build

echo
echo "VERIFY_ALL_OK: pytest / walkthrough / frontend build 全部通过"
