"""跨角色时间线的服务端脱敏。

作者不得通过任何接口获得审稿人真实身份或给编辑的保密内容；
审稿人不得通过时间线获得作者实名/机构。编务角色（编辑/主编）可见完整运营时间线。
注意：这是“接口输出层”的强制过滤，核心保密字段在各业务序列化器中根本不输出。
"""
from sqlalchemy.orm import Session

from app.models import User
from app.serializers import event_dict


def _tokens_for(db: Session, roles: list[str]) -> list[str]:
    users = db.query(User).filter(User.role.in_(roles)).all()
    tokens: set[str] = set()
    for u in users:
        if u.display_name and len(u.display_name) >= 2:
            tokens.add(u.display_name)
        if u.institution:
            for part in u.institution.replace("，", "、").replace(",", "、").split("、"):
                if len(part) >= 3:
                    tokens.add(part)
    return sorted(tokens, key=len, reverse=True)


def scrub(text: str, tokens: list[str], replacement: str = "***") -> str:
    if not text:
        return text
    out = text
    for t in tokens:
        out = out.replace(t, replacement)
    return out


def masked_event_dicts(db: Session, events, role: str) -> list[dict]:
    dicts = [event_dict(e) for e in events]
    if role == "author":
        # 作者视角：隐藏审稿人真实姓名/机构，统一为“匿名审稿人”
        tokens = _tokens_for(db, ["reviewer"])
        for d in dicts:
            if d.get("role") == "reviewer":
                d["actor_name"] = "匿名审稿人"
            d["title"] = scrub(d["title"], tokens, "匿名审稿人")
            d["detail"] = scrub(d["detail"], tokens, "匿名审稿人")
    elif role == "reviewer":
        # 审稿人视角：隐藏作者实名/机构
        tokens = _tokens_for(db, ["author"])
        for d in dicts:
            if d.get("role") == "author":
                d["actor_name"] = "投稿作者"
            d["title"] = scrub(d["title"], tokens, "投稿作者")
            d["detail"] = scrub(d["detail"], tokens, "投稿作者")
    return dicts
