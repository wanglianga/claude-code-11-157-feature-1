"""主编接口：全局稿件与待决轮次、查阅全部报告（含保密栏）、变更责任编辑、签发正式决定。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_roles
from app.models import Decision, Manuscript, ReviewRound, User
from app.schemas import AssignEditorIn, DecisionIn
from app import services
from app.serializers import editor_manuscript_detail, editor_manuscript_list_item

router = APIRouter(prefix="/api/chief", tags=["chief"])
chief_only = require_roles("chief")


@router.get("/editors")
def list_editors(db: Session = Depends(get_db), user: User = Depends(chief_only)):
    editors = db.query(User).filter(User.role == "editor").order_by(User.id).all()
    return {"editors": [
        {"id": u.id, "username": u.username, "display_name": u.display_name,
         "institution": u.institution, "title": u.title, "is_active": u.is_active}
        for u in editors
    ]}


@router.get("/manuscripts")
def list_all(db: Session = Depends(get_db), user: User = Depends(chief_only)):
    ms = db.query(Manuscript).order_by(Manuscript.id.desc()).all()
    return {"manuscripts": [editor_manuscript_list_item(db, m) for m in ms]}


@router.get("/manuscripts/{manuscript_id}")
def get_manuscript(manuscript_id: int, db: Session = Depends(get_db), user: User = Depends(chief_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    return editor_manuscript_detail(db, m)


@router.get("/pending-decisions")
def pending_decisions(db: Session = Depends(get_db), user: User = Depends(chief_only)):
    rounds = db.query(ReviewRound).filter(ReviewRound.status.in_(["recommended", "reports_ready"]))\
        .order_by(ReviewRound.id.desc()).all()
    out = []
    for rnd in rounds:
        m = db.get(Manuscript, rnd.manuscript_id)
        rec = rnd.recommendation if hasattr(rnd, "recommendation") else None
        from app.models import EditorRecommendation
        rec = db.query(EditorRecommendation).filter(EditorRecommendation.round_id == rnd.id).first()
        out.append({
            "round_id": rnd.id,
            "manuscript_id": m.id,
            "code": m.code,
            "title": m.title,
            "seq": rnd.seq,
            "status": rnd.status,
            "recommendation": rec.recommendation if rec else None,
            "recommendation_rationale": rec.rationale if rec else "",
            "formal_report_count": services.valid_formal_reports(db, rnd).__len__(),
        })
    return {"pending": out}


@router.post("/manuscripts/{manuscript_id}/assign-editor")
def assign_editor(manuscript_id: int, body: AssignEditorIn, db: Session = Depends(get_db),
                   user: User = Depends(chief_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    services.reassign_editor(db, m, user, body.editor_id, "主编调整责任编辑")
    return editor_manuscript_detail(db, m)


@router.post("/rounds/{round_id}/decision")
def issue_decision(round_id: int, body: DecisionIn, db: Session = Depends(get_db),
                    user: User = Depends(chief_only)):
    rnd = db.get(ReviewRound, round_id)
    if rnd is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="评审轮不存在")
    d = services.issue_decision(db, rnd, user, body)
    m = db.get(Manuscript, d.manuscript_id)
    return {"ok": True, "decision_id": d.id, "decision": d.decision,
            "manuscript_status": m.status, "manuscript": editor_manuscript_detail(db, m)}
