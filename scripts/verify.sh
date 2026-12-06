#!/usr/bin/env bash
# 一键复跑本题的全部本地验证：后端 pytest + 黄金样例走查 + 署名变更走查 + 前端类型检查/构建。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/backend/.venv/bin/python"
if [ ! -x "$PY" ]; then PY="/opt/python-3.12/bin/python3"; fi
export PATH="/opt/node-22/bin:$PATH"

echo "== [1/4] 后端 pytest（含署名成包协议/并发席位/权限/撤稿/换人/安全隔离） =="
cd "$ROOT/backend"
"$PY" -m pytest tests/ -q

echo
echo "== [2/4] 黄金样例端到端走查（73 项断言，逐日剧本） =="
"$PY" "$ROOT/scripts/walkthrough.py" | tail -6

echo
echo "== [3/4] 署名变更成包协议走查（逐案 6 次 vs 合包 3 次确认） =="
"$PY" "$ROOT/scripts/authorship_walkthrough.py" | tail -8

echo
echo "== [4/4] 前端 TypeScript 严格检查 + 生产构建 =="
cd "$ROOT/frontend"
npm run build

echo
echo "VERIFY_ALL_OK: pytest / walkthrough / authorship / frontend build 全部通过"
