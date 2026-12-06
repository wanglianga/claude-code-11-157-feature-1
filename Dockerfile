# 学术期刊投稿与编务平台 —— 一键镜像（React+TS 构建 → FastAPI+SQLite 单进程托管）
# 构建上下文为仓库根目录：docker compose up --build

# ---------- 阶段 1：构建前端 ----------
FROM node:22-alpine AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm config set registry https://registry.npmmirror.com \
    && npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- 阶段 2：后端运行时 ----------
FROM python:3.12-slim AS api
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
    JOURNAL_DB_PATH=/data/journal.db \
    FRONTEND_DIST=/app/frontend-dist
WORKDIR /app/backend

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
# 前端构建产物交给 FastAPI 同源托管（HashRouter，无需 SPA 回退规则）
COPY --from=web /app/frontend/dist /app/frontend-dist

RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8000

# 启动时 main.py 会自动建表并在空库写入虚构样例账号与 J2026-001 样例稿
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
