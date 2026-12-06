"""通讯作者接口：投稿、匿名补正、查看逐份开放意见、准备稿、逐点回复与正式返修、撤稿。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import current_user, require_roles
from app.models import Decision, Manuscript, RevisionPackage, User
from app.schemas import (
    AnonymityFixIn,
    ManuscriptCreateIn,
    PrepDraftIn,
    ResponsesSaveIn,
    RevisionSubmitIn,
    WithdrawIn,
)
from app import services
from app.serializers import (
    author_manuscript_detail,
    author_manuscript_list_item,
    prep_draft_dict,
    revision_package_author_dict,
)

router = APIRouter(prefix="/api/author", tags=["author"])
author_only = require_roles("author")


@router.get("/manuscripts")
def list_my_manuscripts(db: Session = Depends(get_db), user: User = Depends(author_only)):
    ms = db.query(Manuscript).filter(Manuscript.author_id == user.id).order_by(Manuscript.id.desc()).all()
    items = []
    for m in ms:
        pkg = db.query(RevisionPackage).filter(RevisionPackage.manuscript_id == m.id).order_by(RevisionPackage.id.desc()).first()
        latest = db.query(Decision).filter(Decision.manuscript_id == m.id).order_by(Decision.id.desc()).first()
        items.append(author_manuscript_list_item(m, pkg, latest))
    return {"manuscripts": items}


@router.post("/manuscripts")
def create_manuscript(body: ManuscriptCreateIn, db: Session = Depends(get_db), user: User = Depends(author_only)):
    m = services.create_manuscript(db, user, body)
    return author_manuscript_detail(db, m)


@router.get("/manuscripts/{manuscript_id}")
def get_manuscript(manuscript_id: int, db: Session = Depends(get_db), user: User = Depends(author_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    services.ensure_author_owns(m, user)
    return author_manuscript_detail(db, m)


@router.post("/manuscripts/{manuscript_id}/anonymity-fix")
def anonymity_fix(manuscript_id: int, body: AnonymityFixIn, db: Session = Depends(get_db),
                   user: User = Depends(author_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    services.save_anonymity_fix(db, m, user, body.content, body.figures, body.note)
    return author_manuscript_detail(db, m)


@router.post("/manuscripts/{manuscript_id}/round-anonymity-fix")
def round_anonymity_fix(manuscript_id: int, body: AnonymityFixIn, db: Session = Depends(get_db),
                        user: User = Depends(author_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    services.author_fix_round_content(db, m, user, body.content, body.figures)
    return author_manuscript_detail(db, m)


@router.post("/manuscripts/{manuscript_id}/withdraw")
def withdraw(manuscript_id: int, body: WithdrawIn, db: Session = Depends(get_db),
              user: User = Depends(author_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    services.withdraw_manuscript(db, m, user, body.reason)
    return author_manuscript_detail(db, m)


# ---------------- 准备稿（可随时保存，不能正式提交） ----------------

@router.post("/manuscripts/{manuscript_id}/prep-drafts")
def create_prep(manuscript_id: int, body: PrepDraftIn, db: Session = Depends(get_db),
                 user: User = Depends(author_only)):
    m = services.get_manuscript_or_404(db, manuscript_id)
    d = services.upsert_prep_draft(db, m, user, body)
    return prep_draft_dict(d)


@router.put("/prep-drafts/{draft_id}")
def update_prep(draft_id: int, body: PrepDraftIn, db: Session = Depends(get_db),
                 user: User = Depends(author_only)):
    from app.models import PrepDraft
    d = db.get(PrepDraft, draft_id)
    if d is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="准备稿不存在")
    m = services.get_manuscript_or_404(db, d.manuscript_id)
    d = services.upsert_prep_draft(db, m, user, body, draft_id=d.id)
    return prep_draft_dict(d)


# ---------------- 正式返修：逐点回复保存 / 提交 ----------------

@router.put("/revision-packages/{package_id}/responses")
def save_responses(package_id: int, body: ResponsesSaveIn, db: Session = Depends(get_db),
                    user: User = Depends(author_only)):
    pkg = services.save_responses(db, package_id, user, body.responses)
    return revision_package_author_dict(db, pkg)


@router.post("/revision-packages/{package_id}/submit")
def submit_revision(package_id: int, body: RevisionSubmitIn, db: Session = Depends(get_db),
                    user: User = Depends(author_only)):
    pkg = services.submit_revision(db, package_id, user, body)
    return revision_package_author_dict(db, pkg)
