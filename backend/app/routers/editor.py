"""责任编辑接口：匿名检查、候选核准与回避、邀请/撤回/失效、报告审看与逐份开放、处理建议。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_roles
from app.models import Manuscript, ReviewAssignment, ReviewReport, ReviewRound, ReportSupplement, User
from app.schemas import (
    AnonymityReviewIn,
    InviteIn,
    RecommendationIn,
    ReleaseIn,
)
from app import services
from app.serializers import (
    editor_manuscript_detail,
    editor_manuscript_list_item,
    editor_report_dict,
    assignment_editor_dict,
)
from app.anonymity import scan_manuscript

router = APIRouter(prefix="/api/editor", tags=["editor"])
editor_only = require_roles("editor")


@router.get("/manuscripts")
def list_queue(db: Session = Depends(get_db), user: User = Depends(editor_only)):
    ms = db.query(Manuscript).filter(Manuscript.responsible_editor_id == user.id)\
        .order_by(Manuscript.id.desc()).all()
    return {"manuscripts": [editor_manuscript_list_item(db, m) for m in ms]}


@router.get("/manuscripts/{manuscript_id}")
def get_manuscript(manuscript_id: int, db: Session = Depends(get_db), user: User = Depends(editor_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    services.ensure_editor_owns(m, user)
    return editor_manuscript_detail(db, m)


@router.get("/manuscripts/{manuscript_id}/anonymity-scan")
def anonymity_scan(manuscript_id: int, db: Session = Depends(get_db), user: User = Depends(editor_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    services.ensure_editor_owns(m, user)
    findings = scan_manuscript(db, m)
    return {"findings": [f.to_dict() for f in findings], "clean": not findings}


@router.post("/manuscripts/{manuscript_id}/anonymity-review")
def anonymity_review(manuscript_id: int, body: AnonymityReviewIn,
                      db: Session = Depends(get_db), user: User = Depends(editor_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    return services.review_initial_anonymity(db, m, user, body.decision, body.comment)


@router.get("/manuscripts/{manuscript_id}/candidates")
def candidates(manuscript_id: int, db: Session = Depends(get_db), user: User = Depends(editor_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    services.ensure_editor_owns(m, user)
    return {"candidates": services.candidate_list(db, m)}


@router.post("/rounds/{round_id}/anonymity-review")
def round_anonymity_review(round_id: int, body: AnonymityReviewIn,
                           db: Session = Depends(get_db), user: User = Depends(editor_only)):
    rnd = db.get(ReviewRound, round_id)
    if rnd is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="评审轮不存在")
    return services.review_round_anonymity(db, rnd, user, body.decision, body.comment)


@router.post("/rounds/{round_id}/invitations")
def invite(round_id: int, body: InviteIn, db: Session = Depends(get_db), user: User = Depends(editor_only)):
    rnd = db.get(ReviewRound, round_id)
    if rnd is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="评审轮不存在")
    a = services.send_invitation(db, rnd, user, body.reviewer_id, body.deadline_days, body.note)
    return assignment_editor_dict(db, a)


@router.post("/assignments/{assignment_id}/withdraw")
def withdraw_invitation(assignment_id: int, db: Session = Depends(get_db), user: User = Depends(editor_only)):
    a = db.get(ReviewAssignment, assignment_id)
    if a is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="任务不存在")
    a = services.withdraw_invitation(db, a, user, "责任编辑撤回邀约")
    return assignment_editor_dict(db, a)


@router.post("/assignments/{assignment_id}/invalidate")
def invalidate(assignment_id: int, body: dict, db: Session = Depends(get_db), user: User = Depends(editor_only)):
    a = db.get(ReviewAssignment, assignment_id)
    if a is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="任务不存在")
    reason = (body or {}).get("reason", "审稿人资质或回避问题")
    a = services.invalidate_assignment(db, a, user, reason)
    return assignment_editor_dict(db, a)


@router.post("/rounds/{round_id}/sweep-timeouts")
def sweep(round_id: int, db: Session = Depends(get_db), user: User = Depends(editor_only)):
    rnd = db.get(ReviewRound, round_id)
    if rnd is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="评审轮不存在")
    m = services.get_manuscript_or_404(db, rnd.manuscript_id)
    services.ensure_editor_owns(m, user)
    return {"swept": services.sweep_timeouts(db)}


@router.post("/reports/{report_id}/release")
def release_report(report_id: int, body: ReleaseIn, db: Session = Depends(get_db), user: User = Depends(editor_only)):
    r = db.get(ReviewReport, report_id)
    if r is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="报告不存在")
    r = services.release_report(db, r, user, body.editor_note)
    return editor_report_dict(db, r)


@router.post("/supplements/{supplement_id}/release")
def release_supplement(supplement_id: int, db: Session = Depends(get_db), user: User = Depends(editor_only)):
    s = db.get(ReportSupplement, supplement_id)
    if s is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="补充意见不存在")
    s = services.release_supplement(db, s, user)
    return {"ok": True, "id": s.id, "release_state": s.release_state}


@router.post("/rounds/{round_id}/recommendation")
def recommendation(round_id: int, body: RecommendationIn, db: Session = Depends(get_db),
                    user: User = Depends(editor_only)):
    rnd = db.get(ReviewRound, round_id)
    if rnd is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="评审轮不存在")
    rec = services.set_recommendation(db, rnd, user, body.recommendation, body.rationale)
    return {"ok": True, "recommendation_id": rec.id, "recommendation": rec.recommendation}
