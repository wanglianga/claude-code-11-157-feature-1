"""FastAPI 应用入口：API 路由、统一业务错误处理、前端静态托管。"""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.database import init_db
from app.routers import author, auth, authorship as authorship_router, chief, demo, editor, reviewer
from app.services import WorkflowError

app = FastAPI(
    title="学术期刊投稿与编务平台（本地虚构演示）",
    description=(
        "供通讯作者、责任编辑、审稿人、主编操作的投稿与编务系统。"
        "FastAPI + SQLite 持久化，React + TypeScript 界面；数据均为虚构，"
        "不连接邮箱或论文数据库，不做自动学术评价。"
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup():
    init_db()
    # 空库（如首次容器启动）自动写入本地虚构样例；已有数据则幂等跳过
    from app.database import SessionLocal
    from app.seed import seed_all
    db = SessionLocal()
    try:
        seed_all(db)
    finally:
        db.close()


@app.exception_handler(WorkflowError)
async def workflow_error_handler(_: Request, exc: WorkflowError):
    return JSONResponse(status_code=exc.status, content={"detail": exc.message})


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": "请求参数校验失败", "errors": exc.errors()})


@app.get("/api/health")
def health():
    return {"ok": True, "service": "journal-platform", "mode": "local-fictional"}


app.include_router(auth.router)
app.include_router(demo.router)
app.include_router(author.router)
app.include_router(authorship_router.router)
app.include_router(editor.router)
app.include_router(reviewer.router)
app.include_router(chief.router)


# 生产/容器形态：由同一进程托管 React 构建产物（HashRouter，任意路径均可）
_dist = Path(config.FRONTEND_DIST)
if _dist.exists() and (_dist / "index.html").exists():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="frontend")
