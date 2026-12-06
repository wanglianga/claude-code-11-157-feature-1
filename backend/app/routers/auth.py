"""认证：本地虚构账号登录，签发不透明会话令牌。"""
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app import clock
from app.database import get_db
from app.deps import current_user
from app.models import SessionToken, User
from app.schemas import LoginIn
from app.security import new_token, verify_password
from app.serializers import user_public

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username.strip()).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误（本地虚构账号见 README）")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已停用")
    token = new_token()
    db.add(SessionToken(token=token, user_id=user.id, created_at=clock.to_iso(clock.now(db))))
    db.commit()
    return {"token": token, "user": user_public(user)}


@router.post("/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    token = (authorization or "").removeprefix("Bearer ").strip()
    if token:
        row = db.get(SessionToken, token)
        if row:
            db.delete(row)
            db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"user": user_public(user)}
