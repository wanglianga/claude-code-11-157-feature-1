"""可推进的模拟日历。

所有业务时间戳都取自这里，保证样例剧本中“第2日意见 / 第3日试改 / 第5日决定”
的可见时间可被确定性地复现与核验。推进日历时会触发邀约超时清扫。
"""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.constants import SIM_BASE_ISO
from app.models import SimState, TimelineEvent

_FMT = "%Y-%m-%d %H:%M"


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


def to_iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def base_time() -> datetime:
    return parse_iso(SIM_BASE_ISO)


def get_clock(db: Session) -> datetime:
    row = db.get(SimState, 1)
    if row is None:
        row = SimState(id=1, current_at=SIM_BASE_ISO)
        db.add(row)
        db.commit()
        return base_time()
    return parse_iso(row.current_at)


def set_clock(db: Session, dt: datetime) -> datetime:
    dt = dt.replace(microsecond=0)
    row = db.get(SimState, 1)
    if row is None:
        row = SimState(id=1, current_at=to_iso(dt))
        db.add(row)
    else:
        row.current_at = to_iso(dt)
    db.commit()
    return dt


def now(db: Session) -> datetime:
    return get_clock(db)


def day_index(dt: datetime) -> int:
    """相对故事起点的“模拟第 N 日”，起点当天为第 1 日。"""
    return (dt.date() - base_time().date()).days + 1


def fmt_dt(dt: datetime) -> str:
    return dt.strftime(_FMT)


def clock_payload(db: Session) -> dict:
    dt = get_clock(db)
    return {
        "current_at": to_iso(dt),
        "display": f"{dt.strftime('%Y-%m-%d %H:%M')}（模拟第 {day_index(dt)} 日）",
        "day_index": day_index(dt),
        "base_at": SIM_BASE_ISO,
        "weekday": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][dt.weekday()],
    }


def advance_clock(db: Session, days: int = 0, hours: int = 0, to: str | None = None) -> dict:
    current = get_clock(db)
    if to:
        target = parse_iso(to)
        if target < current:
            raise ValueError("模拟日历只能向前推进，不能回退（如需重看样例请重置演示数据）")
    else:
        target = current + timedelta(days=days, hours=hours)
    set_clock(db, target)

    # 推进后执行超时清扫（延迟导入避免循环依赖）
    from app.services import sweep_timeouts
    swept = sweep_timeouts(db, target)

    add_event(
        db,
        type="clock_advance",
        title=f"日历推进至模拟第 {day_index(target)} 日",
        detail=f"当前模拟时间 {fmt_dt(target)}" + (f"；自动处理超时邀约 {swept} 份" if swept else ""),
    )
    db.commit()
    payload = clock_payload(db)
    payload["swept_timeouts"] = swept
    return payload


def add_event(
    db: Session,
    *,
    type: str,
    title: str,
    detail: str = "",
    actor_id: int | None = None,
    actor_name: str = "",
    role: str = "",
    manuscript_id: int | None = None,
    round_id: int | None = None,
    at: datetime | None = None,
    commit: bool = False,
) -> TimelineEvent:
    dt = at or get_clock(db)
    ev = TimelineEvent(
        at=to_iso(dt),
        day_index=day_index(dt),
        type=type,
        title=title,
        detail=detail,
        actor_id=actor_id,
        actor_name=actor_name,
        role=role,
        manuscript_id=manuscript_id,
        round_id=round_id,
    )
    db.add(ev)
    if commit:
        db.commit()
    return ev


def list_events(db: Session, manuscript_id: int | None = None, limit: int = 200) -> list[TimelineEvent]:
    q = db.query(TimelineEvent)
    if manuscript_id is not None:
        q = q.filter(TimelineEvent.manuscript_id == manuscript_id)
    return q.order_by(TimelineEvent.id.desc()).limit(limit).all()
