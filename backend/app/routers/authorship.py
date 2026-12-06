"""署名变更接口：申请、收集窗合并、确认包发出、身份邀请、确认/拒绝、核查批准、撤回、交接。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import current_user, require_roles
from app.models import AuthorChangePackage, AuthorChangeRequest, Manuscript, RevisionHandoff, User
from app.schemas import (
    AuthorChangeRequestIn,
    HandoffSubmitIn,
    PackageApproveIn,
    PackageIssueIn,
    PackageRevertIn,
    PersonActionIn,
    SignatureActionIn,
    SignatureRejectIn,
)
from app import authorship
from app.models import AuthorApproval

router = APIRouter(prefix="/api/authorship", tags=["authorship"])


def _get_ms(db: Session, mid: int) -> Manuscript:
    m = db.get(Manuscript, mid)
    if m is None:
        raise HTTPException(status_code=404, detail="稿件不存在")
    return m


def _get_pkg(db: Session, pid: int) -> AuthorChangePackage:
    p = db.get(AuthorChangePackage, pid)
    if p is None:
        raise HTTPException(status_code=404, detail="确认包不存在")
    return p


def _get_req(db: Session, rid: int) -> AuthorChangeRequest:
    r = db.get(AuthorChangeRequest, rid)
    if r is None:
        raise HTTPException(status_code=404, detail="署名变更申请不存在")
    return r


# ---------------------------------------------------------------- 公共读取

@router.get("/manuscripts/{mid}")
def get_view(mid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    m = _get_ms(db, mid)
    # 作者（含被移出前仍可查看自己历史者）与编务角色均可读取本视图；
    # 但被移出名单的非投稿作者不应从变更待办推知作者侧材料。
    if user.role in ("editor", "chief"):
        if user.role == "editor":
            authorship.ensure_editor(db, m, user)
    elif user.role == "author":
        if m.author_id != user.id and not authorship.is_current_author(db, m, user):
            raise HTTPException(status_code=403, detail="仅当前正式作者或投稿人可读取署名视图")
    else:
        raise HTTPException(status_code=403, detail="当前角色无权读取署名视图")
    return authorship.manuscript_authorship_view(db, m)


@router.get("/manuscripts/{mid}/preview-bundle")
def preview_bundle(mid: int, db: Session = Depends(get_db), user: User = Depends(require_roles("editor"))):
    m = _get_ms(db, mid)
    authorship.ensure_editor(db, m, user)
    return authorship.preview_bundle(db, m)


# ---------------------------------------------------------------- 申请（作者）

@router.post("/manuscripts/{mid}/requests")
def create_request(mid: int, body: AuthorChangeRequestIn, db: Session = Depends(get_db),
                   user: User = Depends(require_roles("author"))):
    m = _get_ms(db, mid)
    req = authorship.create_request(db, mid, user, body.kind, body)
    return authorship._request_dict(db, req)


@router.post("/requests/{rid}/submit")
def submit_request(rid: int, db: Session = Depends(get_db), user: User = Depends(require_roles("author"))):
    req = _get_req(db, rid)
    req = authorship.submit_request(db, req, user)
    return authorship._request_dict(db, req)


@router.post("/requests/{rid}/withdraw")
def withdraw_request(rid: int, body: SignatureActionIn, db: Session = Depends(get_db),
                     user: User = Depends(require_roles("author"))):
    req = _get_req(db, rid)
    req = authorship.withdraw_request(db, req, user, body.note)
    return authorship._request_dict(db, req)


# ---------------------------------------------------------------- 编辑：发出确认包

@router.post("/manuscripts/{mid}/packages/issue")
def issue_collected(mid: int, body: PackageIssueIn, db: Session = Depends(get_db),
                    user: User = Depends(require_roles("editor"))):
    m = _get_ms(db, mid)
    pkg = authorship.issue_collected(db, m, user, body.note)
    return authorship._pkg_dict(db, pkg)


@router.post("/manuscripts/{mid}/packages/issue-now")
def issue_now(mid: int, body: PackageIssueIn, db: Session = Depends(get_db),
              user: User = Depends(require_roles("editor"))):
    m = _get_ms(db, mid)
    if body.request_id is None:
        raise HTTPException(status_code=400, detail="请指定要立即发出的申请 request_id")
    pkg = authorship.issue_now(db, m, user, body.request_id, body.note)
    return authorship._pkg_dict(db, pkg)


@router.post("/packages/{pid}/invite")
def invite_person(pid: int, body: PersonActionIn, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("editor"))):
    pkg = _get_pkg(db, pid)
    sig = authorship.invite_person(db, pkg, user, body.person_key)
    return authorship._sig_dict(db, sig)


@router.post("/packages/{pid}/mark-left")
def mark_left(pid: int, body: PersonActionIn, db: Session = Depends(get_db),
              user: User = Depends(require_roles("editor"))):
    pkg = _get_pkg(db, pid)
    sig = authorship.mark_left(db, pkg, user, body.person_key, body.reason)
    return authorship._sig_dict(db, sig)


@router.post("/packages/{pid}/check")
def check_contributions(pid: int, body: SignatureActionIn, db: Session = Depends(get_db),
                        user: User = Depends(require_roles("editor"))):
    pkg = _get_pkg(db, pid)
    return authorship.check_contributions(db, pkg, user, body.note)


@router.post("/packages/{pid}/approve")
def approve(pid: int, body: PackageApproveIn, db: Session = Depends(get_db),
            user: User = Depends(require_roles("editor"))):
    pkg = _get_pkg(db, pid)
    ap = authorship.approve_package(db, pkg, user, body.note, restart_review=body.restart_review)
    return {"approval": _approval_dict(db, ap), "package": authorship._pkg_dict(db, pkg)}


@router.post("/packages/{pid}/revert")
def revert(pid: int, body: PackageRevertIn, db: Session = Depends(get_db),
           user: User = Depends(require_roles("editor"))):
    pkg = _get_pkg(db, pid)
    return authorship.revert_package(db, pkg, user, body.reason)


def _approval_dict(db, ap: AuthorApproval) -> dict:
    import json
    return {
        "id": ap.id, "status": ap.status,
        "authors": json.loads(ap.authors_json or "[]"),
        "corresponding_user_id": ap.corresponding_user_id,
        "approved_at": ap.approved_at,
    }


# ---------------------------------------------------------------- 确认 / 拒绝（作者本人）

@router.get("/my-pending")
def my_pending(db: Session = Depends(get_db), user: User = Depends(require_roles("author"))):
    sigs = authorship.pending_signatures_for_user(db, user)
    rows = []
    for s in sigs:
        pkg = db.get(AuthorChangePackage, s.package_id)
        m = db.get(Manuscript, pkg.manuscript_id)
        rows.append({
            "signature": authorship._sig_dict(db, s),
            "package": authorship._pkg_dict(db, pkg),
            "manuscript": {"id": m.id, "code": m.code, "title": m.title},
        })
    return {"pending": rows}


@router.post("/packages/{pid}/confirm")
def confirm(pid: int, body: SignatureActionIn, db: Session = Depends(get_db),
            user: User = Depends(require_roles("author"))):
    pkg = _get_pkg(db, pid)
    res = authorship.confirm(db, pkg, user, body.note)
    return {"package": authorship._pkg_dict(db, pkg),
            "signature_status": res["signature"].status if res.get("signature") else "",
            "all_confirmed": res["all_confirmed"]}


@router.post("/packages/{pid}/reject")
def reject(pid: int, body: SignatureRejectIn, db: Session = Depends(get_db),
           user: User = Depends(require_roles("author"))):
    pkg = _get_pkg(db, pid)
    res = authorship.reject(db, pkg, user, body.reason)
    return {"package": authorship._pkg_dict(db, pkg), "all_confirmed": res["all_confirmed"]}


@router.post("/packages/{pid}/acknowledge-left")
def acknowledge_left(pid: int, body: SignatureActionIn, db: Session = Depends(get_db),
                     user: User = Depends(require_roles("author"))):
    pkg = _get_pkg(db, pid)
    sig = authorship._sig_for_user(pkg, user)
    if sig is None:
        raise HTTPException(status_code=403, detail="您不在本确认包范围内")
    authorship.acknowledge_left(db, sig, user, body.note)
    return authorship._sig_dict(db, sig)


# ---------------------------------------------------------------- 返修草稿交接

@router.post("/handoffs/{hid}/submit")
def handoff_submit(hid: int, body: HandoffSubmitIn, db: Session = Depends(get_db),
                   user: User = Depends(require_roles("author"))):
    h = db.get(RevisionHandoff, hid)
    if h is None:
        raise HTTPException(status_code=404, detail="交接单不存在")
    h = authorship.handover_submit(db, h, user, body.memo)
    return {"ok": True, "status": h.status, "handed_at": h.handed_at}
