"""核心工作流服务：所有业务规则与状态流转在此实现，路由层只做鉴权与参数编排。"""
import json
import threading
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock as clock_mod
from app.anonymity import scan_manuscript, scan_text
from app.constants import (
    ASG_ACCEPTED,
    ASG_CLOSED_FULL,
    ASG_PENDING,
    ASG_REJECTED,
    ASG_SUBMITTED,
    ASG_TIMEOUT,
    ASG_WITHDRAWN,
    DEC_ACCEPT,
    DEC_MAJOR,
    DEC_MINOR,
    DEC_REJECT,
    FORMAL_ASG_STATUSES,
    INVITATION_DEADLINE_DAYS,
    MS_ACCEPTED,
    MS_ANONYMITY_FIX,
    MS_REJECTED,
    MS_REVISION,
    MS_REVIEWING,
    MS_SUBMITTED,
    MS_WITHDRAWN,
    REL_RELEASED,
    REL_UNRELEASED,
    RND_ANON_CHECK,
    RND_CLOSED_WITHDRAWN,
    RND_DECIDED,
    RND_RECOMMENDED,
    RND_RECRUITING,
    RND_REPORTS_READY,
    RND_REVIEWING,
    RES_CHANGED,
    RES_DRAFT,
    RES_NOT_ADOPTED,
    ROLE_EDITOR,
    ROLE_REVIEWER,
)
from app.models import (
    ChiefRequirement,
    ContentEditLog,
    Decision,
    EditorAssignmentLog,
    EditorRecommendation,
    Manuscript,
    ManuscriptVersion,
    PointResponse,
    PrepDraft,
    PrepDraftVersion,
    RecusalEntry,
    ReportSupplement,
    ReviewAssignment,
    ReviewPoint,
    ReviewReport,
    ReviewRound,
    RevisionPackage,
    RevisionRequirement,
    User,
)
from app.serializers import loads_json
from app.errors import WorkflowError

# 每轮一把进程内锁，串行化“计数→占席”，配合数据库部分唯一索引兜底跨进程/双提交
_ROUND_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def round_lock(round_id: int) -> threading.Lock:
    with _LOCKS_GUARD:
        if round_id not in _ROUND_LOCKS:
            _ROUND_LOCKS[round_id] = threading.Lock()
        return _ROUND_LOCKS[round_id]


def iso_now(db: Session) -> str:
    return clock_mod.to_iso(clock_mod.now(db))


def event(db: Session, **kw):
    return clock_mod.add_event(db, **kw)


# ---------------------------------------------------------------- 账号/稿件

def create_manuscript(db: Session, user: User, data) -> Manuscript:
    now = iso_now(db)
    count = db.query(Manuscript).count()
    m = Manuscript(
        code=f"J2026-{count + 1:03d}",
        title=data.title.strip(),
        direction=data.direction.strip(),
        abstract=data.abstract or "",
        author_id=user.id,
        author_real_name=(data.author_real_name or user.display_name).strip(),
        author_institution=(data.author_institution or user.institution).strip(),
        corresponding_email=(data.corresponding_email or "").strip(),
        status=MS_SUBMITTED,
        current_content=data.content,
        figures_json=json.dumps(data.figures or [], ensure_ascii=False),
        created_at=now,
        updated_at=now,
    )
    db.add(m)
    db.flush()
    event(db, type="submit", title=f"作者投稿 {m.code}",
          detail=f"《{m.title}》；研究方向：{m.direction}；实名作者：{m.author_real_name}（{m.author_institution}）",
          actor_id=user.id, actor_name=user.display_name, role=user.role, manuscript_id=m.id)
    db.commit()
    return m


def get_manuscript_or_404(db: Session, manuscript_id: int) -> Manuscript:
    m = db.get(Manuscript, manuscript_id)
    if m is None:
        raise WorkflowError("稿件不存在", 404)
    return m


def ensure_author_owns(m: Manuscript, user: User) -> None:
    if m.author_id != user.id:
        raise WorkflowError("只能操作本人投稿的稿件", 403)


def ensure_author_side(db: Session, m: Manuscript, user: User) -> None:
    """署名变更后仍有效的作者身份校验：被移出名单者不再取得后续作者区材料。
    以“当前已批准名单”为准（含投稿人本人）；仅当稿件尚无正式快照时回退到投稿人。"""
    from app import authorship
    if user.role != "author":
        raise WorkflowError("仅作者账号可访问作者区材料", 403)
    if authorship.is_current_author(db, m, user):
        return
    raise WorkflowError(
        "您已不在该稿件当前正式作者名单，不能再取得后续作者区材料；"
        "旧下载链接须以当前批准名单重新核验身份权限", 403,
    )


def ensure_editor_owns(m: Manuscript, user: User) -> None:
    if user.role != ROLE_EDITOR:
        raise WorkflowError("仅责任编辑可执行该操作", 403)
    if m.responsible_editor_id != user.id:
        raise WorkflowError("您不是该稿件当前的责任编辑，无权操作（责任编辑可能已变更）", 403)


# ---------------------------------------------------------------- 匿名检查 / 补正

def store_findings(m: Manuscript, findings) -> None:
    m.anonymity_findings = json.dumps([f.to_dict() for f in findings], ensure_ascii=False)


def save_anonymity_fix(db: Session, m: Manuscript, user: User, content: str, figures, note: str) -> Manuscript:
    ensure_author_owns(m, user)
    if m.status not in (MS_SUBMITTED, MS_ANONYMITY_FIX):
        raise WorkflowError("当前状态不允许匿名补正（评审已启动或已决定）", 409)
    now = iso_now(db)
    m.current_content = content
    if figures is not None:
        m.figures_json = json.dumps(figures, ensure_ascii=False)
    m.status = MS_SUBMITTED  # 补正后重新进入待检查
    m.updated_at = now
    db.add(ContentEditLog(
        manuscript_id=m.id, actor_id=user.id, kind="anonymity_fix",
        note=note or "作者按匿名检查意见删除身份残留并重新提交",
        content_snapshot=content, at=now,
    ))
    event(db, type="anonymity_fix", title="作者提交匿名补正",
          detail=note or "已清除正文与图表清单中的实名/机构/联系方式残留",
          actor_id=user.id, actor_name=user.display_name, role=user.role, manuscript_id=m.id)
    db.commit()
    return m


def review_initial_anonymity(db: Session, m: Manuscript, editor: User, decision: str, comment: str) -> dict:
    ensure_editor_owns(m, editor)
    if m.status not in (MS_SUBMITTED, MS_ANONYMITY_FIX):
        raise WorkflowError(f"稿件当前状态（{m.status}）不能进行首轮匿名检查", 409)
    findings = scan_manuscript(db, m)
    now = iso_now(db)
    m.anonymity_checked_at = now
    if decision == "return":
        store_findings(m, findings)
        m.status = MS_ANONYMITY_FIX
        event(db, type="anonymity_return", title="责任编辑退回匿名材料补正",
              detail=f"发现 {len(findings)} 处疑似身份夹带；{comment}".strip("；"),
              actor_id=editor.id, actor_name=editor.display_name, role=editor.role, manuscript_id=m.id)
        db.commit()
        return {"action": "return", "findings": [f.to_dict() for f in findings]}

    # pass：必须确实干净
    if findings:
        store_findings(m, findings)
        db.commit()
        raise WorkflowError(
            f"匿名材料仍有 {len(findings)} 处身份夹带，不能通过检查，请先退回作者补正", 400
        )
    store_findings(m, [])
    version = ManuscriptVersion(
        manuscript_id=m.id, version_no=1, label="首轮匿名稿 V1",
        content=m.current_content, figures_json=m.figures_json,
        change_summary="投稿匿名正文（经责任编辑匿名检查通过后锁定）",
        created_by_id=m.author_id, created_at=now,
    )
    db.add(version)
    db.flush()
    rnd = ReviewRound(
        manuscript_id=m.id, seq=1, version_id=version.id,
        status=RND_RECRUITING, anonymity_passed=True, created_at=now,
    )
    db.add(rnd)
    m.status = MS_REVIEWING
    m.updated_at = now
    event(db, type="anonymity_pass", title="匿名检查通过，启动第 1 轮评审",
          detail=f"已锁定不可变匿名稿 {version.label}（版本#{version.id}），进入候选核准与邀稿",
          actor_id=editor.id, actor_name=editor.display_name, role=editor.role,
          manuscript_id=m.id, round_id=rnd.id)
    db.commit()
    return {"action": "pass", "version_id": version.id, "round_id": rnd.id}


def review_round_anonymity(db: Session, rnd: ReviewRound, editor: User, decision: str, comment: str) -> dict:
    m = get_manuscript_or_404(db, rnd.manuscript_id)
    ensure_editor_owns(m, editor)
    if rnd.status != RND_ANON_CHECK or rnd.anonymity_passed:
        raise WorkflowError("该轮匿名检查已完成或当前不可检查", 409)
    version = db.get(ManuscriptVersion, rnd.version_id)
    findings = scan_text_version(db, version)
    now = iso_now(db)
    m.anonymity_checked_at = now
    if decision == "return":
        m.status = MS_ANONYMITY_FIX
        store_findings(m, findings)
        event(db, type="anonymity_return", title=f"第 {rnd.seq} 轮新稿匿名检查退回补正",
              detail=f"发现 {len(findings)} 处疑似身份夹带；{comment}".strip("；"),
              actor_id=editor.id, actor_name=editor.display_name, role=editor.role,
              manuscript_id=m.id, round_id=rnd.id)
        db.commit()
        return {"action": "return", "findings": [f.to_dict() for f in findings]}
    if findings:
        store_findings(m, findings)
        db.commit()
        raise WorkflowError(f"新稿仍有 {len(findings)} 处身份夹带，不能启动该轮评审", 400)
    rnd.anonymity_passed = True
    rnd.status = RND_RECRUITING
    m.status = MS_REVIEWING
    store_findings(m, [])
    event(db, type="anonymity_pass", title=f"第 {rnd.seq} 轮新稿匿名检查通过",
          detail=f"锁定新稿版本 {version.label}，可核准候选并发邀请",
          actor_id=editor.id, actor_name=editor.display_name, role=editor.role,
          manuscript_id=m.id, round_id=rnd.id)
    db.commit()
    return {"action": "pass", "round_id": rnd.id}


def scan_text_version(db: Session, version: ManuscriptVersion):
    from app.anonymity import collect_identity_tokens, scan_text
    users = db.query(User).all()
    tokens = collect_identity_tokens(users)
    findings = scan_text(version.content or "", tokens)
    for fig in loads_json(version.figures_json, []):
        blob = f"{fig.get('label','')} {fig.get('title','')} {fig.get('caption','')}"
        for f in scan_text(blob, tokens):
            f.snippet = f"图表 {fig.get('label','')}：{f.snippet}"
            findings.append(f)
    return findings


def author_fix_round_content(db: Session, m: Manuscript, user: User, content: str, figures) -> Manuscript:
    """新一轮匿名检查被退回后，作者提交修正稿并把轮次绑定到新的不可变版本。"""
    ensure_author_owns(m, user)
    rnd = db.query(ReviewRound).filter(
        ReviewRound.manuscript_id == m.id, ReviewRound.status == RND_ANON_CHECK
    ).order_by(ReviewRound.seq.desc()).first()
    if rnd is None:
        raise WorkflowError("当前没有待匿名补正的新一轮", 409)
    now = iso_now(db)
    version_no = len(m.versions) + 1
    version = ManuscriptVersion(
        manuscript_id=m.id, version_no=version_no,
        label=f"返修修正稿 V{version_no}", content=content,
        figures_json=json.dumps(figures or [], ensure_ascii=False),
        change_summary="按新一轮匿名检查意见清除身份残留", created_by_id=m.author_id, created_at=now,
    )
    db.add(version)
    db.flush()
    rnd.version_id = version.id
    m.current_content = content
    m.figures_json = json.dumps(figures or [], ensure_ascii=False) if figures is not None else m.figures_json
    m.status = MS_ANONYMITY_FIX
    db.add(ContentEditLog(manuscript_id=m.id, actor_id=user.id, kind="revision_anonymity_fix",
                          note="新一轮匿名补正", content_snapshot=content, at=now))
    event(db, type="anonymity_fix", title=f"作者提交第 {rnd.seq} 轮匿名补正稿",
          detail=f"新快照 {version.label} 已绑定该轮", actor_id=user.id,
          actor_name=user.display_name, role=user.role, manuscript_id=m.id, round_id=rnd.id)
    db.commit()
    return m


# ---------------------------------------------------------------- 回避 / 候选 / 邀请

def recusal_matches(recusals: list[RecusalEntry], reviewer: User) -> RecusalEntry | None:
    for e in recusals:
        if e.reviewer_id and e.reviewer_id == reviewer.id:
            return e
        if e.name and e.name == reviewer.display_name:
            return e
        if e.institution and reviewer.institution:
            # 机构名包含匹配（虚构机构名互不相同，足够确定性）
            if e.institution in reviewer.institution or reviewer.institution in e.institution:
                return e
    return None


def _bigrams(s: str) -> set[str]:
    return {s[i:i + 2] for i in range(max(0, len(s) - 1))}


def direction_match(direction: str, expertise: list[str]) -> tuple[bool, str | None]:
    """专业资格匹配：精确/子串重合，或中文二元组至少 2 个重合（如“可视化评估”↔“信息可视化”）。"""
    d_bg = _bigrams(direction)
    for d in expertise:
        if not d:
            continue
        if d in direction or direction in d:
            return True, d
        if len(d_bg & _bigrams(d)) >= 2:
            return True, d
    return False, None


def candidate_list(db: Session, m: Manuscript) -> list[dict]:
    reviewers = db.query(User).filter(User.role == ROLE_REVIEWER, User.is_active.is_(True)).order_by(User.id).all()
    recusals = db.query(RecusalEntry).filter(RecusalEntry.manuscript_id == m.id).all()
    out = []
    for u in reviewers:
        expertise = loads_json(u.expertise, [])
        qualified, matched_dir = direction_match(m.direction, expertise)
        rec = recusal_matches(recusals, u)
        out.append({
            "reviewer": {
                "id": u.id, "username": u.username, "display_name": u.display_name,
                "institution": u.institution, "title": u.title, "expertise": expertise,
            },
            "qualified": qualified,
            "matched_directions": [matched_dir] if matched_dir else [],
            "recused": rec is not None,
            "recusal_reason": rec.reason if rec else "",
            "recusal_name": rec.name if rec else "",
        })
    return out


def send_invitation(db: Session, rnd: ReviewRound, editor: User, reviewer_id: int,
                    deadline_days: int | None, note: str) -> ReviewAssignment:
    m = get_manuscript_or_404(db, rnd.manuscript_id)
    ensure_editor_owns(m, editor)
    if m.status == MS_WITHDRAWN or rnd.status == RND_CLOSED_WITHDRAWN:
        raise WorkflowError("稿件已撤稿，不能再发邀请", 409)
    if not rnd.anonymity_passed or rnd.status == RND_ANON_CHECK:
        raise WorkflowError("匿名材料检查未通过，不能启动评审邀请", 409)
    if rnd.status not in (RND_RECRUITING, RND_REVIEWING):
        raise WorkflowError(f"该轮当前状态（{rnd.status}）不能新发邀请", 409)

    reviewer = db.get(User, reviewer_id)
    if reviewer is None or reviewer.role != ROLE_REVIEWER or not reviewer.is_active:
        raise WorkflowError("审稿人账号不存在或已停用", 404)

    recusals = db.query(RecusalEntry).filter(RecusalEntry.manuscript_id == m.id).all()
    rec = recusal_matches(recusals, reviewer)
    if rec is not None:
        raise WorkflowError(
            f"审稿人 {reviewer.display_name} 命中作者申报回避表（{rec.name}：{rec.reason}），不能邀请", 403
        )

    formal_count = db.query(ReviewAssignment).filter(
        ReviewAssignment.round_id == rnd.id,
        ReviewAssignment.status.in_(FORMAL_ASG_STATUSES),
    ).count()
    if formal_count >= 2:
        raise WorkflowError("本轮两个正式席位均已占据，不能再发邀请", 409)

    days = deadline_days or INVITATION_DEADLINE_DAYS
    now_dt = clock_mod.now(db)
    now = clock_mod.to_iso(now_dt)
    deadline = clock_mod.to_iso(now_dt + timedelta(days=days))

    a = db.query(ReviewAssignment).filter(
        ReviewAssignment.round_id == rnd.id, ReviewAssignment.reviewer_id == reviewer_id
    ).first()
    if a is not None:
        if a.status == ASG_PENDING:
            raise WorkflowError("已向该审稿人发出邀请，尚待回复，请勿重复发送", 409)
        if a.status in FORMAL_ASG_STATUSES:
            raise WorkflowError("该审稿人已是本轮正式任务成员", 409)
        # 终态（拒绝/超时/撤回/满席关闭）的同一记录重新启用为新邀约
        a.status = ASG_PENDING
        a.slot_no = None
        a.invited_at = now
        a.deadline_at = deadline
        a.responded_at = None
        a.accepted_at = None
        a.submitted_at = None
        a.closed_at = None
        a.withdraw_by = ""
        a.reason = ""
        a.invitation_note = note or ""
        action_title = "重新发出评审邀请"
    else:
        a = ReviewAssignment(
            round_id=rnd.id, reviewer_id=reviewer_id, status=ASG_PENDING,
            invited_at=now, deadline_at=deadline, invitation_note=note or "",
        )
        db.add(a)
        action_title = "发出评审邀请"
    db.flush()
    event(db, type="invite", title=action_title,
          detail=f"向 {reviewer.display_name}（{reviewer.institution}）发出第 {rnd.seq} 轮邀请，回复截止 {deadline[:10]}",
          actor_id=editor.id, actor_name=editor.display_name, role=editor.role,
          manuscript_id=m.id, round_id=rnd.id)
    db.commit()
    db.refresh(a)
    return a


def withdraw_invitation(db: Session, a: ReviewAssignment, editor: User, reason: str) -> ReviewAssignment:
    m = get_manuscript_or_404(db, a.round.manuscript_id)
    ensure_editor_owns(m, editor)
    if a.status != ASG_PENDING:
        raise WorkflowError("仅待回复的邀约可以撤回", 409)
    a.status = ASG_WITHDRAWN
    a.closed_at = iso_now(db)
    a.withdraw_by = "editor"
    a.reason = reason or "责任编辑撤回邀约"
    event(db, type="invite_withdraw", title="责任编辑撤回邀约",
          detail=f"审稿人 {db.get(User, a.reviewer_id).display_name} 的待回复邀约已撤回；{a.reason}",
          actor_id=editor.id, actor_name=editor.display_name, role=editor.role,
          manuscript_id=m.id, round_id=a.round_id)
    db.commit()
    return a


# ---------------------------------------------------------------- 审稿人应答（原子席位）

def accept_assignment(db: Session, a: ReviewAssignment, reviewer: User) -> tuple[ReviewAssignment, bool]:
    if a.reviewer_id != reviewer.id:
        raise WorkflowError("这不是分配给您的评审任务", 403)
    rnd = a.round
    with round_lock(rnd.id):
        db.refresh(a)
        if a.status in FORMAL_ASG_STATUSES:
            return a, False  # 重复接受：幂等返回，绝不新建任务
        if a.status != ASG_PENDING:
            label = a.status
            raise WorkflowError(f"邀约当前状态为“{label}”，不能接受", 409)

        formal = db.query(ReviewAssignment).filter(
            ReviewAssignment.round_id == rnd.id,
            ReviewAssignment.status.in_(FORMAL_ASG_STATUSES),
        ).all()
        if any(x.reviewer_id == reviewer.id for x in formal):
            return a, False
        if len(formal) >= 2:
            a.status = ASG_CLOSED_FULL
            a.closed_at = iso_now(db)
            a.reason = "最后一席已被其他审稿人获得，本次接受未形成正式任务"
            event(db, type="seat_closed_full", title="最后一席争夺落败",
                  detail=f"审稿人 {reviewer.display_name} 接受时两轮席位已满，邀约自动关闭，未生成第三份任务",
                  actor_id=reviewer.id, actor_name=reviewer.display_name, role=reviewer.role,
                  round_id=rnd.id)
            db.commit()
            raise WorkflowError("本轮两个评审席位已满，您的接受未能登记为正式任务", 409)

        used = {x.slot_no for x in formal if x.slot_no}
        slot = 1 if 1 not in used else 2
        now = iso_now(db)
        try:
            a.status = ASG_ACCEPTED
            a.slot_no = slot
            a.responded_at = now
            a.accepted_at = now
            if rnd.status == RND_RECRUITING:
                rnd.status = RND_REVIEWING
            event(db, type="accept", title=f"审稿人接受邀请，占据第 {slot} 席",
                  detail=f"{reviewer.display_name} 已接受第 {rnd.seq} 轮评审任务（席位 {slot}）",
                  actor_id=reviewer.id, actor_name=reviewer.display_name, role=reviewer.role,
                  round_id=rnd.id, manuscript_id=rnd.manuscript_id)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise WorkflowError("席位已被并发请求占用，本次接受未形成正式任务", 409)
        db.refresh(a)
        return a, True


def reject_assignment(db: Session, a: ReviewAssignment, reviewer: User, reason: str) -> ReviewAssignment:
    if a.reviewer_id != reviewer.id:
        raise WorkflowError("这不是分配给您的评审任务", 403)
    if a.status != ASG_PENDING:
        raise WorkflowError("仅待回复的邀约可以拒绝", 409)
    a.status = ASG_REJECTED
    a.responded_at = iso_now(db)
    a.closed_at = a.responded_at
    a.reason = reason or "审稿人拒绝邀请"
    event(db, type="reject", title="审稿人拒绝邀请",
          detail=f"{reviewer.display_name} 拒绝第 {a.round.seq} 轮邀请；可由责任编辑补邀新人",
          actor_id=reviewer.id, actor_name=reviewer.display_name, role=reviewer.role,
          round_id=a.round_id, manuscript_id=a.round.manuscript_id)
    db.commit()
    return a


def exit_assignment(db: Session, a: ReviewAssignment, reviewer: User, reason: str) -> ReviewAssignment:
    if a.reviewer_id != reviewer.id:
        raise WorkflowError("这不是分配给您的评审任务", 403)
    if a.status != ASG_ACCEPTED:
        raise WorkflowError("仅“已接受且尚未提交报告”的任务可以退出；已提交报告请联系责任编辑处理", 409)
    a.status = ASG_WITHDRAWN
    a.closed_at = iso_now(db)
    a.withdraw_by = "reviewer"
    a.reason = reason or "已接受审稿人退出"
    rnd = a.round
    event(db, type="reviewer_exit", title="已接受审稿人退出，空出评审席位",
          detail=f"{reviewer.display_name} 退出第 {rnd.seq} 轮任务（原席位 {a.slot_no} 释放），责任编辑可补空席",
          actor_id=reviewer.id, actor_name=reviewer.display_name, role=reviewer.role,
          round_id=rnd.id, manuscript_id=rnd.manuscript_id)
    db.commit()
    return a


# ---------------------------------------------------------------- 报告 / 补充 / 发放

def submit_report(db: Session, a: ReviewAssignment, reviewer: User, payload) -> ReviewReport:
    if a.reviewer_id != reviewer.id:
        raise WorkflowError("这不是分配给您的评审任务", 403)
    rnd = a.round
    m = get_manuscript_or_404(db, rnd.manuscript_id)
    now_dt = clock_mod.now(db)
    now = clock_mod.to_iso(now_dt)

    if a.report is not None:
        raise WorkflowError("报告原件已提交且不可覆写；如需补充意见请使用“补充意见”，另留记录", 409)

    points_in = [p for p in (payload.points or []) if (p.get("content") or "").strip()]
    if not (payload.public_summary or "").strip() or not points_in:
        raise WorkflowError("请填写可公开的总体意见，并至少逐条填写一条意见", 400)
    rec = (payload.reviewer_recommendation or "").strip()
    if rec and rec not in ("accept", DEC_MINOR, DEC_MAJOR, DEC_REJECT):
        raise WorkflowError("审稿建议取值无效", 400)

    # 任务已关闭（审稿人接受后退出 / 撤稿联动关闭）后的晚交：明确归属，记为非正规材料
    if a.status == ASG_WITHDRAWN or m.status == MS_WITHDRAWN or rnd.status == RND_CLOSED_WITHDRAWN:
        attribution = (
            f"该任务于 {a.closed_at or now} 关闭（{a.withdraw_by or '系统'}：{a.reason or '任务关闭'}）。"
            f"审稿人 {reviewer.display_name} 于 {now} 晚交本报告；归属第 {rnd.seq} 轮、"
            f"原稿版本#{rnd.version_id}，不计入本轮两份有效报告，不触发编辑建议与主编决定。"
        )
        report = ReviewReport(
            assignment_id=a.id, round_id=rnd.id, version_id=rnd.version_id, reviewer_id=reviewer.id,
            kind="late", formal=False,
            confidential_note=payload.confidential_note or "",
            reviewer_recommendation=rec,
            public_summary=payload.public_summary.strip(),
            release_state=REL_UNRELEASED, late_attribution=attribution, submitted_at=now,
        )
        db.add(report)
        db.flush()
        for i, p in enumerate(points_in, start=1):
            db.add(ReviewPoint(report_id=report.id, code=(p.get("code") or f"P{i}"),
                               content=p["content"].strip(), sort_order=i))
        event(db, type="late_report", title="已关闭任务的晚交报告（非正规）",
              detail=attribution, actor_id=reviewer.id, actor_name=reviewer.display_name,
              role=reviewer.role, round_id=rnd.id, manuscript_id=m.id)
        db.commit()
        db.refresh(report)
        return report

    if a.status != ASG_ACCEPTED:
        raise WorkflowError(f"邀约当前状态为“{a.status}”，不能提交报告（请先接受邀请）", 409)

    report = ReviewReport(
        assignment_id=a.id, round_id=rnd.id, version_id=rnd.version_id, reviewer_id=reviewer.id,
        kind="original", formal=True,
        confidential_note=payload.confidential_note or "",
        reviewer_recommendation=rec,
        public_summary=payload.public_summary.strip(),
        release_state=REL_UNRELEASED, submitted_at=now,
    )
    db.add(report)
    db.flush()
    for i, p in enumerate(points_in, start=1):
        db.add(ReviewPoint(report_id=report.id, code=(p.get("code") or f"P{i}"),
                           content=p["content"].strip(), sort_order=i))
    a.status = ASG_SUBMITTED
    a.submitted_at = now

    formal_count = db.query(ReviewReport).filter(
        ReviewReport.round_id == rnd.id, ReviewReport.formal.is_(True), ReviewReport.kind == "original"
    ).count()
    if formal_count >= 2:
        rnd.status = RND_REPORTS_READY
    elif rnd.status == RND_RECRUITING:
        rnd.status = RND_REVIEWING
    event(db, type="report_submit", title=f"审稿人提交第 {rnd.seq} 轮报告（{len(points_in)} 条意见）",
          detail="报告原件已归档且不可覆写，等待责任编辑审看后单独开放",
          actor_id=reviewer.id, actor_name=reviewer.display_name, role=reviewer.role,
          round_id=rnd.id, manuscript_id=m.id)
    db.commit()
    db.refresh(report)
    return report


def add_supplement(db: Session, report: ReviewReport, reviewer: User, payload) -> ReportSupplement:
    if report.reviewer_id != reviewer.id:
        raise WorkflowError("只能对本人提交的报告补充意见", 403)
    if not (payload.public_text or "").strip() and not (payload.confidential_note or "").strip():
        raise WorkflowError("补充意见内容不能为空", 400)
    s = ReportSupplement(
        report_id=report.id, public_text=(payload.public_text or "").strip(),
        confidential_note=(payload.confidential_note or "").strip(),
        release_state=REL_UNRELEASED, created_at=iso_now(db),
    )
    db.add(s)
    event(db, type="supplement", title="审稿人补充意见（另留记录）",
          detail="补充意见作为独立记录保存，不覆写原报告；经编辑审看后单独开放",
          actor_id=reviewer.id, actor_name=reviewer.display_name, role=reviewer.role,
          round_id=report.round_id, manuscript_id=db.get(ReviewRound, report.round_id).manuscript_id)
    db.commit()
    db.refresh(s)
    return s


def release_report(db: Session, report: ReviewReport, editor: User, note: str) -> ReviewReport:
    rnd = db.get(ReviewRound, report.round_id)
    m = get_manuscript_or_404(db, rnd.manuscript_id)
    ensure_editor_owns(m, editor)
    if m.status == MS_WITHDRAWN:
        raise WorkflowError("稿件已撤稿，不能再开放新的意见", 409)
    if not report.formal:
        raise WorkflowError("该报告不是本轮有效正式报告，不能作为正式意见开放给作者", 400)
    report.release_state = REL_RELEASED
    report.released_at = iso_now(db)
    if note:
        report.editor_review_note = note
    event(db, type="report_release", title="责任编辑审看并单独开放一份报告",
          detail=f"已向作者开放 {reviewer_alias(report)} 的可公开意见（{len(report.points)} 条）；保密栏仍仅编辑/主编可见",
          actor_id=editor.id, actor_name=editor.display_name, role=editor.role,
          round_id=rnd.id, manuscript_id=m.id)
    db.commit()
    db.refresh(report)
    return report


def release_supplement(db: Session, supp: ReportSupplement, editor: User) -> ReportSupplement:
    report = db.get(ReviewReport, supp.report_id)
    rnd = db.get(ReviewRound, report.round_id)
    m = get_manuscript_or_404(db, rnd.manuscript_id)
    ensure_editor_owns(m, editor)
    if not report.formal:
        raise WorkflowError("非正规报告的补充材料不能按正式意见开放", 400)
    supp.release_state = REL_RELEASED
    supp.released_at = iso_now(db)
    event(db, type="supplement_release", title="责任编辑审看并开放补充意见",
          actor_id=editor.id, actor_name=editor.display_name, role=editor.role,
          round_id=rnd.id, manuscript_id=m.id)
    db.commit()
    db.refresh(supp)
    return supp


def reviewer_alias(report: ReviewReport) -> str:
    a = report.assignment
    if a and a.slot_no in (1, 2):
        return "审稿人 A" if a.slot_no == 1 else "审稿人 B"
    return "审稿人"


def invalidate_assignment(db: Session, a: ReviewAssignment, editor: User, reason: str) -> ReviewAssignment:
    rnd = a.round
    m = get_manuscript_or_404(db, rnd.manuscript_id)
    ensure_editor_owns(m, editor)
    decision = db.query(Decision).filter(Decision.round_id == rnd.id).first()
    if decision is not None:
        raise WorkflowError("主编决定已发出，不能再失效该轮任务", 409)
    if a.status != ASG_SUBMITTED or a.report is None:
        raise WorkflowError("仅已提交报告的正式任务可以标记失效", 409)
    now = iso_now(db)
    a.status = ASG_WITHDRAWN
    a.closed_at = now
    a.withdraw_by = "editor"
    a.reason = f"编辑标记任务失效：{reason}"
    r = a.report
    r.formal = False
    r.invalidated_reason = reason or "审稿人资质/回避问题，报告不再作为正式要求"
    r.invalidated_at = now
    # 已开放的内容保持 released（不宣称远程收回），作者侧 DTO 带效力说明
    formal_count = db.query(ReviewReport).filter(
        ReviewReport.round_id == rnd.id, ReviewReport.formal.is_(True), ReviewReport.kind == "original"
    ).count()
    if formal_count < 2:
        rnd.status = RND_RECRUITING
    event(db, type="report_invalidate", title="责任编辑标记已交报告失效并释放席位",
          detail=f"原因：{r.invalidated_reason}；若该意见此前已开放给作者，保留原文与可见范围并标注不再作为正式要求",
          actor_id=editor.id, actor_name=editor.display_name, role=editor.role,
          round_id=rnd.id, manuscript_id=m.id)
    db.commit()
    return a


# ---------------------------------------------------------------- 超时清扫

def sweep_timeouts(db: Session, at_dt=None) -> int:
    at_dt = at_dt or clock_mod.now(db)
    at_iso = clock_mod.to_iso(at_dt)
    pending = db.query(ReviewAssignment).filter(
        ReviewAssignment.status == ASG_PENDING,
        ReviewAssignment.deadline_at <= at_iso,
    ).all()
    count = 0
    for a in pending:
        a.status = ASG_TIMEOUT
        a.closed_at = at_iso
        a.reason = "超过回复时限未应答，系统自动超时处理"
        rnd = a.round
        event(db, type="timeout", title="邀约超时未回复",
              detail=f"审稿人 {db.get(User, a.reviewer_id).display_name} 的邀请于 {a.deadline_at} 到期",
              round_id=rnd.id, manuscript_id=rnd.manuscript_id)
        count += 1
    if count:
        db.commit()
    return count


# ---------------------------------------------------------------- 编辑建议 / 主编决定

def valid_formal_reports(db: Session, rnd: ReviewRound) -> list[ReviewReport]:
    return [r for r in rnd.reports if r.formal and r.kind == "original" and r.assignment
            and r.assignment.status == ASG_SUBMITTED]


def set_recommendation(db: Session, rnd: ReviewRound, editor: User, recommendation: str, rationale: str):
    m = get_manuscript_or_404(db, rnd.manuscript_id)
    ensure_editor_owns(m, editor)
    reports = valid_formal_reports(db, rnd)
    if len(reports) < 2:
        raise WorkflowError(f"本轮仅有 {len(reports)} 份有效报告，须两份齐备后才能提出建议", 409)
    if recommendation not in ("accept", "revise", "reject"):
        raise WorkflowError("建议取值无效", 400)
    now = iso_now(db)
    rec = db.query(EditorRecommendation).filter(EditorRecommendation.round_id == rnd.id).first()
    if rec is None:
        rec = EditorRecommendation(round_id=rnd.id, editor_id=editor.id, created_at=now)
        db.add(rec)
    rec.recommendation = recommendation
    rec.rationale = rationale
    rec.editor_id = editor.id
    rec.updated_at = now
    rnd.status = RND_RECOMMENDED
    rec_label = {"accept": "接收", "revise": "返修", "reject": "拒稿"}[recommendation]
    event(db, type="recommendation", title="责任编辑提出处理建议",
          detail=f"建议：{rec_label}；两份有效报告已齐备，等待主编确认（不按票数自动判发表）",
          actor_id=editor.id, actor_name=editor.display_name, role=editor.role,
          round_id=rnd.id, manuscript_id=m.id)
    db.commit()
    return rec


def issue_decision(db: Session, rnd: ReviewRound, chief: User, payload) -> Decision:
    m = get_manuscript_or_404(db, rnd.manuscript_id)
    rec = db.query(EditorRecommendation).filter(EditorRecommendation.round_id == rnd.id).first()
    if rec is None:
        raise WorkflowError("责任编辑尚未提出建议，主编不能直接发决定", 409)
    if db.query(Decision).filter(Decision.round_id == rnd.id).first() is not None:
        raise WorkflowError("该轮决定已发出，不能重复签发", 409)
    reports = valid_formal_reports(db, rnd)
    if len(reports) < 2:
        raise WorkflowError("两份有效报告不齐，不能签发决定", 409)

    now = iso_now(db)
    decision = Decision(
        manuscript_id=m.id, round_id=rnd.id, chief_id=chief.id,
        decision=payload.decision, letter=payload.letter.strip(), issued_at=now,
    )
    db.add(decision)
    db.flush()
    for i, text in enumerate([t.strip() for t in payload.requirements if t.strip()], start=1):
        db.add(ChiefRequirement(decision_id=decision.id, content=text, sort_order=i))

    if payload.decision in (DEC_MINOR, DEC_MAJOR):
        pkg = RevisionPackage(
            manuscript_id=m.id, source_round_id=rnd.id, decision_id=decision.id,
            status="draft", created_at=now,
        )
        db.add(pkg)
        db.flush()
        order = 0
        # 快照两份有效报告的全部公开条目（旧报告保留对原稿版本的引用）
        for r in sorted(reports, key=lambda x: x.id):
            alias = reviewer_alias(r)
            for p in sorted(r.points, key=lambda x: x.sort_order):
                order += 1
                db.add(RevisionRequirement(
                    package_id=pkg.id, source_type="point",
                    source_ref=f"report:{r.id}:point:{p.id}",
                    label=f"{alias} · 意见 {p.code}",
                    content=p.content, report_id=r.id, point_id=p.id, sort_order=order,
                ))
        for i, text in enumerate([t.strip() for t in payload.requirements if t.strip()], start=1):
            order += 1
            db.add(RevisionRequirement(
                package_id=pkg.id, source_type="chief", source_ref=f"chief:{decision.id}:req:{i}",
                label="主编最终要求", content=text, chief_requirement_id=None, sort_order=order,
            ))
        m.status = MS_REVISION
    elif payload.decision == DEC_ACCEPT:
        m.status = MS_ACCEPTED
    else:
        m.status = MS_REJECTED

    rnd.status = RND_DECIDED
    event(db, type="decision", title=f"主编签发决定：{payload.decision}",
          detail="主编独立确认后发出正式决定（不按意见票数自动判定）；决定信与最终要求已对作者开放",
          actor_id=chief.id, actor_name=chief.display_name, role=chief.role,
          round_id=rnd.id, manuscript_id=m.id)
    db.commit()
    db.refresh(decision)
    return decision


# ---------------------------------------------------------------- 准备稿 / 逐点回复 / 正式返修

def upsert_prep_draft(db: Session, m: Manuscript, user: User, payload, draft_id: int | None = None) -> PrepDraft:
    from app import authorship
    if user.role != "author" or not (m.author_id == user.id or authorship.is_current_author(db, m, user)):
        raise WorkflowError("只有当前正式作者可保存准备稿", 403)
    now = iso_now(db)
    if draft_id:
        d = db.get(PrepDraft, draft_id)
        if d is None or d.manuscript_id != m.id or d.author_id != user.id:
            raise WorkflowError("准备稿不存在", 404)
        d.title = payload.title or d.title
        d.body = payload.body
        d.linked_refs = json.dumps(payload.linked_refs or [], ensure_ascii=False)
        d.updated_at = now
    else:
        d = PrepDraft(
            manuscript_id=m.id, author_id=user.id,
            title=payload.title or "准备稿", body=payload.body,
            linked_refs=json.dumps(payload.linked_refs or [], ensure_ascii=False),
            created_at=now, updated_at=now,
        )
        db.add(d)
        db.flush()
    db.add(PrepDraftVersion(draft_id=d.id, body=payload.body, note=payload.note or "保存准备稿", at=now))
    event(db, type="prep_save", title=f"作者保存准备稿《{d.title}》",
          detail=(payload.note or "试改/整理答复（非正式提交，不产生新版本与新轮）"),
          actor_id=user.id, actor_name=user.display_name, role=user.role, manuscript_id=m.id)
    db.commit()
    db.refresh(d)
    return d


def _get_own_package(db: Session, package_id: int, user: User) -> RevisionPackage:
    from app import authorship
    pkg = db.get(RevisionPackage, package_id)
    if pkg is None:
        raise WorkflowError("返修包不存在", 404)
    m = get_manuscript_or_404(db, pkg.manuscript_id)
    if not authorship.can_act_on_revision(db, m, user, pkg):
        raise WorkflowError(
            "返修办理人须为当前通讯作者或已交接的接收人；旧通讯作者如已不在名单则不能再办理", 403,
        )
    if pkg.status != "draft":
        raise WorkflowError("返修包已正式提交，回复已归档", 409)
    return pkg


def save_responses(db: Session, package_id: int, user: User, items) -> RevisionPackage:
    pkg = _get_own_package(db, package_id, user)
    req_ids = {r.id for r in pkg.requirements}
    now = iso_now(db)
    for item in items:
        if item.requirement_id not in req_ids:
            raise WorkflowError(f"回复条目 {item.requirement_id} 不属于本返修包", 400)
        if item.resolution not in (RES_DRAFT, RES_CHANGED, RES_NOT_ADOPTED):
            raise WorkflowError("处理方式取值无效", 400)
        resp = db.query(PointResponse).filter(
            PointResponse.package_id == pkg.id,
            PointResponse.requirement_id == item.requirement_id,
        ).first()
        if resp is None:
            req = db.get(RevisionRequirement, item.requirement_id)
            resp = PointResponse(package_id=pkg.id, requirement_id=item.requirement_id,
                                 reply=item.reply, resolution=item.resolution,
                                 change_location=item.change_location, updated_at=now)
            db.add(resp)
        else:
            resp.reply = item.reply
            resp.resolution = item.resolution
            resp.change_location = item.change_location
            resp.updated_at = now
    event(db, type="response_save", title="作者保存逐点回复草稿",
          detail="未补齐的回复可保存但不能正式提交", actor_id=user.id,
          actor_name=user.display_name, role=user.role, manuscript_id=pkg.manuscript_id)
    db.commit()
    return pkg


def package_completeness(pkg: RevisionPackage) -> list[RevisionRequirement]:
    """返回未满足提交条件的要求条目。"""
    resp_by_req = {r.requirement_id: r for r in pkg.responses}
    bad = []
    for req in pkg.requirements:
        resp = resp_by_req.get(req.id)
        if resp is None or not resp.reply.strip():
            bad.append(req)
            continue
        if resp.resolution == RES_CHANGED and not resp.change_location.strip():
            bad.append(req)
        elif resp.resolution == RES_DRAFT:
            bad.append(req)
    return bad


def submit_revision(db: Session, package_id: int, user: User, payload) -> RevisionPackage:
    pkg = _get_own_package(db, package_id, user)
    bad = package_completeness(pkg)
    if bad:
        labels = "；".join(f"#{r.id} {r.label}" for r in bad[:8])
        raise WorkflowError(f"逐点回复尚未补齐或缺少已改位置，不能提交：{labels}", 400)

    # 新稿同样强制匿名扫描（服务端）
    m = get_manuscript_or_404(db, pkg.manuscript_id)
    tokens = _identity_tokens(db)
    findings = scan_text(payload.content, tokens)
    for fig in payload.figures or []:
        blob = f"{fig.get('label','')} {fig.get('title','')} {fig.get('caption','')}"
        findings += scan_text(blob, tokens)
    if findings:
        raise WorkflowError(f"返修新稿检出 {len(findings)} 处身份夹带，必须清除后再提交", 400)

    now = iso_now(db)
    version_no = len(m.versions) + 1
    version = ManuscriptVersion(
        manuscript_id=m.id, version_no=version_no, label=f"返修新稿 V{version_no}",
        content=payload.content, figures_json=json.dumps(payload.figures or [], ensure_ascii=False),
        change_summary=payload.change_summary or "作者按决定信与逐条意见完成正式返修",
        created_by_id=user.id, created_at=now,
    )
    db.add(version)
    db.flush()
    rnd = ReviewRound(
        manuscript_id=m.id, seq=len(m.rounds) + 1, version_id=version.id,
        status=RND_ANON_CHECK, anonymity_passed=False, created_at=now,
    )
    db.add(rnd)
    db.flush()

    pkg.status = "submitted"
    pkg.submitted_at = now
    pkg.new_version_id = version.id
    pkg.new_round_id = rnd.id
    pkg.change_summary = payload.change_summary or pkg.change_summary

    m.current_content = payload.content
    m.figures_json = json.dumps(payload.figures or [], ensure_ascii=False)
    m.status = MS_REVIEWING
    m.updated_at = now
    db.add(ContentEditLog(manuscript_id=m.id, actor_id=user.id, kind="revision",
                          note=payload.change_summary or "正式返修提交",
                          content_snapshot=payload.content, at=now))
    event(db, type="revision_submit", title="作者正式提交返修，形成新稿与新评审轮",
          detail=f"新不可变版本 {version.label}（#{version.id}）绑定第 {rnd.seq} 轮；旧轮报告仍引用原稿，不计入新轮两份报告",
          actor_id=user.id, actor_name=user.display_name, role=user.role,
          manuscript_id=m.id, round_id=rnd.id)
    db.commit()
    db.refresh(pkg)
    return pkg


def _identity_tokens(db: Session) -> list[str]:
    from app.anonymity import collect_identity_tokens
    return collect_identity_tokens(db.query(User).all())


# ---------------------------------------------------------------- 撤稿 / 换人

def withdraw_manuscript(db: Session, m: Manuscript, user: User, reason: str) -> Manuscript:
    ensure_author_owns(m, user)
    if m.status in (MS_WITHDRAWN, MS_ACCEPTED, MS_REJECTED):
        raise WorkflowError(f"稿件当前状态（{m.status}）不能撤稿", 409)
    now = iso_now(db)
    m.status = MS_WITHDRAWN
    m.withdrawn_at = now
    m.withdraw_reason = reason or "作者主动撤稿"
    m.updated_at = now

    closed_invites = 0
    closed_tasks = 0
    for rnd in m.rounds:
        if rnd.status == RND_DECIDED:
            continue  # 已有决定的轮次保留记录
        if rnd.status != RND_CLOSED_WITHDRAWN:
            rnd.status = RND_CLOSED_WITHDRAWN
            rnd.closed_at = now
        for a in rnd.assignments:
            if a.status == ASG_PENDING:
                a.status = ASG_WITHDRAWN
                a.closed_at = now
                a.withdraw_by = "author_withdrawal"
                a.reason = "作者撤稿，未完邀约关闭"
                closed_invites += 1
            elif a.status == ASG_ACCEPTED:
                a.status = ASG_WITHDRAWN
                a.closed_at = now
                a.withdraw_by = "author_withdrawal"
                a.reason = "作者撤稿，已接受未交报告任务关闭"
                closed_tasks += 1
    event(db, type="withdraw", title="作者撤稿",
          detail=f"原因：{m.withdraw_reason}；关闭待回复邀约 {closed_invites} 份、未完成任务 {closed_tasks} 个；"
                 f"此后不再接收新正式意见，已开放内容保留可见",
          actor_id=user.id, actor_name=user.display_name, role=user.role, manuscript_id=m.id)
    db.commit()
    return m


def reassign_editor(db: Session, m: Manuscript, chief: User, editor_id: int, note: str) -> Manuscript:
    editor = db.get(User, editor_id)
    if editor is None or editor.role != ROLE_EDITOR or not editor.is_active:
        raise WorkflowError("目标责任编辑不存在或已停用", 404)
    old_id = m.responsible_editor_id
    m.responsible_editor_id = editor.id
    m.updated_at = iso_now(db)
    db.add(EditorAssignmentLog(
        manuscript_id=m.id, editor_id=editor.id,
        action="assigned" if old_id is None else "reassigned",
        actor_id=chief.id, note=note or (f"由编辑 #{old_id} 变更为 {editor.display_name}" if old_id else "分派责任编辑"),
        at=iso_now(db),
    ))
    event(db, type="editor_reassign", title="责任编辑变更",
          detail=f"新责任编辑：{editor.display_name}；原编辑对该稿的编辑接口权限即时回收",
          actor_id=chief.id, actor_name=chief.display_name, role=chief.role, manuscript_id=m.id)
    db.commit()
    return m
