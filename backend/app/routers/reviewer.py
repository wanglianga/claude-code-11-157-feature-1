"""审稿人接口：我的邀约/任务、匿名稿阅读、接受/拒绝/退出、报告与补充意见提交。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_roles
from app.models import ReviewAssignment, ReviewReport, User
from app.schemas import AssignmentActionIn, ReportIn, SupplementIn
from app import services
from app.serializers import reviewer_assignment_dict, reviewer_own_report_dict

router = APIRouter(prefix="/api/reviewer", tags=["reviewer"])
reviewer_only = require_roles("reviewer")


@router.get("/assignments")
def list_assignments(db: Session = Depends(get_db), user: User = Depends(reviewer_only)):
    rows = db.query(ReviewAssignment).filter(ReviewAssignment.reviewer_id == user.id)\
        .order_by(ReviewAssignment.id.desc()).all()
    return {"assignments": [reviewer_assignment_dict(db, a) for a in rows]}


@router.get("/assignments/{assignment_id}")
def get_assignment(assignment_id: int, db: Session = Depends(get_db), user: User = Depends(reviewer_only)):
    a = db.get(ReviewAssignment, assignment_id)
    if a is None or a.reviewer_id != user.id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="任务不存在")
    return reviewer_assignment_dict(db, a)


@router.post("/assignments/{assignment_id}/accept")
def accept(assignment_id: int, db: Session = Depends(get_db), user: User = Depends(reviewer_only)):
    a = db.get(ReviewAssignment, assignment_id)
    if a is None or a.reviewer_id != user.id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="任务不存在")
    a, created = services.accept_assignment(db, a, user)
    return {"assignment": reviewer_assignment_dict(db, a), "accepted_new": created}


@router.post("/assignments/{assignment_id}/reject")
def reject(assignment_id: int, body: AssignmentActionIn, db: Session = Depends(get_db),
            user: User = Depends(reviewer_only)):
    a = db.get(ReviewAssignment, assignment_id)
    if a is None or a.reviewer_id != user.id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="任务不存在")
    a = services.reject_assignment(db, a, user, body.reason)
    return reviewer_assignment_dict(db, a)


@router.post("/assignments/{assignment_id}/exit")
def exit_task(assignment_id: int, body: AssignmentActionIn, db: Session = Depends(get_db),
              user: User = Depends(reviewer_only)):
    a = db.get(ReviewAssignment, assignment_id)
    if a is None or a.reviewer_id != user.id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="任务不存在")
    a = services.exit_assignment(db, a, user, body.reason)
    return reviewer_assignment_dict(db, a)


@router.post("/assignments/{assignment_id}/report")
def submit_report(assignment_id: int, body: ReportIn, db: Session = Depends(get_db),
                  user: User = Depends(reviewer_only)):
    a = db.get(ReviewAssignment, assignment_id)
    if a is None or a.reviewer_id != user.id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="任务不存在")
    r = services.submit_report(db, a, user, body)
    return reviewer_own_report_dict(r)


@router.post("/reports/{report_id}/supplements")
def supplement(report_id: int, body: SupplementIn, db: Session = Depends(get_db),
              user: User = Depends(reviewer_only)):
    r = db.get(ReviewReport, report_id)
    if r is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="报告不存在")
    s = services.add_supplement(db, r, user, body)
    return {"ok": True, "supplement_id": s.id, "created_at": s.created_at}


@router.get("/reports/{report_id}")
def get_report(report_id: int, db: Session = Depends(get_db), user: User = Depends(reviewer_only)):
    r = db.get(ReviewReport, report_id)
    if r is None or r.reviewer_id != user.id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="报告不存在")
    return reviewer_own_report_dict(r)
