"""演示控制台：可推进模拟日历、事件时间线（按角色脱敏）、重置虚构样例数据。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import clock
from app.database import get_db
from app.deps import current_user
from app.models import User
from app.schemas import ClockAdvanceIn, ResetIn
from app.visibility import masked_event_dicts

router = APIRouter(prefix="/api/demo", tags=["demo"])


def _events_payload(db: Session, user: User, manuscript_id: int | None = None, limit: int = 120):
    events = clock.list_events(db, manuscript_id=manuscript_id, limit=limit)
    return masked_event_dicts(db, events, user.role)


@router.get("/clock")
def get_clock(db: Session = Depends(get_db), user: User = Depends(current_user)):
    payload = clock.clock_payload(db)
    payload["events"] = _events_payload(db, user)
    return payload


@router.post("/clock/advance")
def advance(body: ClockAdvanceIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    try:
        payload = clock.advance_clock(db, days=body.days, hours=body.hours, to=body.to)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    payload["events"] = _events_payload(db, user)
    return payload


@router.get("/events")
def events(manuscript_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"events": _events_payload(db, user, manuscript_id=manuscript_id, limit=300)}


@router.post("/reset")
def reset(body: ResetIn, db: Session = Depends(get_db), _: User = Depends(current_user)):
    if not body.confirm:
        raise HTTPException(status_code=400, detail="重置需要 confirm=true")
    from app.seed import reset_demo
    reset_demo()
    return {"ok": True, "clock": clock.clock_payload(db)}
