"""显式 DTO 序列化。

安全要点：作者侧输出只允许出现“可发作者栏”的字段；
confidential_note / reviewer_recommendation / editor_review_note /
审稿人真实身份 / 作者身份表等绝不进入作者 DTO（不靠前端隐藏）。
"""
import json

from app.constants import (
    ASG_STATUS_LABELS,
    DECISION_LABELS,
    MS_STATUS_LABELS,
    REL_RELEASED,
    RND_STATUS_LABELS,
    ROLE_LABELS,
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
    TimelineEvent,
    User,
)


def loads_json(value, default):
    try:
        return json.loads(value) if value else default
    except (json.JSONDecodeError, TypeError):
        return default


def user_public(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "role": u.role,
        "role_label": ROLE_LABELS.get(u.role, u.role),
        "display_name": u.display_name,
        "institution": u.institution,
        "title": u.title,
        "expertise": loads_json(u.expertise, []),
        "is_active": u.is_active,
    }


def event_dict(e: TimelineEvent) -> dict:
    return {
        "id": e.id,
        "at": e.at,
        "day_index": e.day_index,
        "type": e.type,
        "title": e.title,
        "detail": e.detail,
        "actor_name": e.actor_name,
        "role": e.role,
        "manuscript_id": e.manuscript_id,
        "round_id": e.round_id,
    }


def figures_of(manuscript_or_version) -> list[dict]:
    return loads_json(manuscript_or_version.figures_json, [])


def manuscript_base(m: Manuscript) -> dict:
    return {
        "id": m.id,
        "code": m.code,
        "title": m.title,
        "direction": m.direction,
        "abstract": m.abstract,
        "status": m.status,
        "status_label": MS_STATUS_LABELS.get(m.status, m.status),
        "created_at": m.created_at,
        "updated_at": m.updated_at,
        "withdraw_reason": m.withdraw_reason,
        "withdrawn_at": m.withdrawn_at,
        "anonymity_findings": loads_json(m.anonymity_findings, []),
        "anonymity_checked_at": m.anonymity_checked_at,
        "figures": figures_of(m),
    }


# ---------------------------------------------------------------- 作者侧

def reviewer_alias(report: ReviewReport, assignment: ReviewAssignment | None) -> str:
    if assignment and assignment.slot_no in (1, 2):
        return "审稿人 A" if assignment.slot_no == 1 else "审稿人 B"
    return "审稿人"


def author_supplement_dict(s: ReportSupplement) -> dict:
    return {
        "id": s.id,
        "public_text": s.public_text,
        "released_at": s.released_at,
        "created_at": s.created_at,
    }


def author_report_dict(r: ReviewReport, assignment: ReviewAssignment | None) -> dict:
    """作者可见的报告 DTO：只有公开栏 + 发放/效力说明。"""
    notice = ""
    if not r.formal:
        if r.kind == "late":
            notice = r.late_attribution or "该意见为任务关闭后的晚交材料，不作为本轮正式要求。"
        elif r.invalidated_reason:
            notice = (
                f"该意见对应的评审任务已被撤销（{r.invalidated_reason}），不再作为正式回复要求；"
                "其此前已向作者开放，已读内容无法远程收回，此处保留原文与可见范围说明仅供参考。"
            )
    return {
        "id": r.id,
        "round_id": r.round_id,
        "alias": reviewer_alias(r, assignment),
        "submitted_at": r.submitted_at,
        "released_at": r.released_at,
        "formal": r.formal,
        "notice": notice,
        "public_summary": r.public_summary,
        "points": [
            {"id": p.id, "code": p.code, "content": p.content}
            for p in sorted(r.points, key=lambda p: p.sort_order)
        ],
        "supplements": [
            author_supplement_dict(s)
            for s in r.supplements
            if s.release_state == REL_RELEASED
        ],
    }


def author_decision_dict(d: Decision, chief: User | None) -> dict:
    reqs = sorted(d.chief_requirements, key=lambda x: x.sort_order)
    return {
        "id": d.id,
        "round_id": d.round_id,
        "decision": d.decision,
        "decision_label": DECISION_LABELS.get(d.decision, d.decision),
        "letter": d.letter,
        "issued_at": d.issued_at,
        "chief_name": chief.display_name if chief else "主编",
        "requirements": [{"id": r.id, "content": r.content, "sort_order": r.sort_order} for r in reqs],
    }


def author_manuscript_detail(db, m: Manuscript) -> dict:
    """作者工作台聚合：自己的稿件 + 逐份开放的意见 + 决定 + 准备稿 + 返修包。"""
    from app import authorship
    rounds_out = []
    for rnd in m.rounds:
        reports_out = []
        for r in rnd.reports:
            if r.release_state == REL_RELEASED:
                reports_out.append(author_report_dict(r, r.assignment))
        rounds_out.append({
            "id": rnd.id,
            "seq": rnd.seq,
            "status": rnd.status,
            "status_label": RND_STATUS_LABELS.get(rnd.status, rnd.status),
            "version_id": rnd.version_id,
            "version_label": next((v.label for v in m.versions if v.id == rnd.version_id), ""),
            "created_at": rnd.created_at,
            "reports": reports_out,
        })

    decisions = [
        author_decision_dict(d, db.get(User, d.chief_id))
        for d in db.query(Decision).filter(Decision.manuscript_id == m.id).order_by(Decision.id).all()
    ]

    prep = [prep_draft_dict(d) for d in db.query(PrepDraft).filter(PrepDraft.manuscript_id == m.id).order_by(PrepDraft.id.desc()).all()]
    pkg = db.query(RevisionPackage).filter(RevisionPackage.manuscript_id == m.id).order_by(RevisionPackage.id.desc()).first()

    detail = manuscript_base(m)
    detail["content"] = m.current_content
    detail["release_protocol"] = "per_report"
    detail["release_protocol_text"] = (
        "本平台采用“逐份审看后单独开放”：每份报告经责任编辑审看后即单独向作者开放，"
        "作者可尽早整理答复与试改；但先行开放不代表已作出返修决定，后续意见与主编最终决定"
        "可能推翻早期修改方向。正式返修须在主编发出返修决定后提交。"
    )
    detail["rounds"] = rounds_out
    detail["decisions"] = decisions
    detail["prep_drafts"] = prep
    detail["revision_package"] = revision_package_author_dict(db, pkg) if pkg else None
    # 署名：已批准名单与申请中名单分开呈现；作者自己的确认待办由路由以当前用户传入
    detail["authorship"] = authorship.manuscript_authorship_view(db, m)
    detail["edit_logs"] = [
        {"id": e.id, "kind": e.kind, "note": e.note, "at": e.at}
        for e in db.query(ContentEditLog).filter(ContentEditLog.manuscript_id == m.id).order_by(ContentEditLog.id.desc()).all()
    ]
    return detail


def prep_draft_dict(d: PrepDraft) -> dict:
    return {
        "id": d.id,
        "title": d.title,
        "body": d.body,
        "linked_refs": loads_json(d.linked_refs, []),
        "created_at": d.created_at,
        "updated_at": d.updated_at,
        "versions": [
            {"id": v.id, "body": v.body, "note": v.note, "at": v.at}
            for v in sorted(d.versions, key=lambda x: x.id)
        ],
    }


def revision_package_author_dict(db, pkg: RevisionPackage) -> dict:
    reqs = sorted(pkg.requirements, key=lambda r: r.sort_order)
    resp_by_req = {r.requirement_id: r for r in pkg.responses}
    items = []
    missing = []
    for req in reqs:
        resp = resp_by_req.get(req.id)
        item = {
            "requirement_id": req.id,
            "source_type": req.source_type,
            "source_ref": req.source_ref,
            "label": req.label,
            "content": req.content,
            "report_id": req.report_id,
            "point_id": req.point_id,
            "response": None,
        }
        if resp:
            item["response"] = {
                "id": resp.id,
                "reply": resp.reply,
                "resolution": resp.resolution,
                "change_location": resp.change_location,
                "updated_at": resp.updated_at,
            }
        # 完整性：必须有回复；changed 必须给位置；not_adopted 必须有理由（reply 非空）
        ok = bool(resp and resp.reply.strip())
        if resp and resp.resolution == "changed":
            ok = ok and bool(resp.change_location.strip())
        if resp and resp.resolution == "not_adopted":
            ok = ok and bool(resp.reply.strip())
        if not ok:
            missing.append(req.id)
        items.append(item)
    return {
        "id": pkg.id,
        "status": pkg.status,
        "source_round_id": pkg.source_round_id,
        "decision_id": pkg.decision_id,
        "created_at": pkg.created_at,
        "submitted_at": pkg.submitted_at,
        "new_version_id": pkg.new_version_id,
        "new_round_id": pkg.new_round_id,
        "change_summary": pkg.change_summary,
        "requirements": items,
        "missing_requirement_ids": missing if pkg.status == "draft" else [],
        "complete": len(missing) == 0,
    }


def author_manuscript_list_item(m: Manuscript, pkg: RevisionPackage | None, latest_decision: Decision | None) -> dict:
    item = manuscript_base(m)
    item["has_revision_package"] = pkg is not None
    item["revision_status"] = pkg.status if pkg else None
    item["latest_decision"] = author_decision_dict(latest_decision, None) if latest_decision else None
    return item


# ---------------------------------------------------------------- 审稿人侧（匿名视图）

def reviewer_assignment_dict(db, a: ReviewAssignment) -> dict:
    rnd = a.round
    m = db.get(Manuscript, rnd.manuscript_id)
    version = db.get(ManuscriptVersion, rnd.version_id)
    report = a.report
    return {
        "assignment_id": a.id,
        "round_id": rnd.id,
        "round_seq": rnd.seq,
        "status": a.status,
        "status_label": ASG_STATUS_LABELS.get(a.status, a.status),
        "slot_no": a.slot_no,
        "invited_at": a.invited_at,
        "deadline_at": a.deadline_at,
        "responded_at": a.responded_at,
        "accepted_at": a.accepted_at,
        "submitted_at": a.submitted_at,
        "closed_at": a.closed_at,
        "reason": a.reason,
        "invitation_note": a.invitation_note,
        "manuscript": {
            # 匿名稿视图：不含作者实名/机构/联系方式/作者账号
            "id": m.id,
            "code": m.code,
            "title": m.title,
            "direction": m.direction,
            "abstract": m.abstract,
            "version_no": version.version_no if version else None,
            "version_label": version.label if version else "",
            "content": version.content if version else "",
            "figures": figures_of(version) if version else [],
        },
        "report": reviewer_own_report_dict(report) if report else None,
        "can_accept": a.status == "pending",
        "can_reject": a.status == "pending",
        "can_exit": a.status == "accepted",
        "can_submit_report": a.status in ("accepted", "withdrawn"),
    }


def reviewer_own_report_dict(r: ReviewReport) -> dict:
    return {
        "id": r.id,
        "kind": r.kind,
        "formal": r.formal,
        "confidential_note": r.confidential_note,   # 这是审稿人本人提交的内容，回显给自己
        "reviewer_recommendation": r.reviewer_recommendation,
        "public_summary": r.public_summary,
        "submitted_at": r.submitted_at,
        "release_state": r.release_state,
        "released_at": r.released_at,
        "points": [{"id": p.id, "code": p.code, "content": p.content} for p in sorted(r.points, key=lambda p: p.sort_order)],
        "supplements": [
            {"id": s.id, "public_text": s.public_text, "confidential_note": s.confidential_note, "created_at": s.created_at, "release_state": s.release_state}
            for s in r.supplements
        ],
        "late_attribution": r.late_attribution,
        "invalidated_reason": r.invalidated_reason,
    }


# ---------------------------------------------------------------- 编辑 / 主编侧（全字段）

def recusal_dict(e: RecusalEntry) -> dict:
    return {
        "id": e.id,
        "reviewer_id": e.reviewer_id,
        "name": e.name,
        "institution": e.institution,
        "reason": e.reason,
    }


def assignment_editor_dict(db, a: ReviewAssignment) -> dict:
    rev = db.get(User, a.reviewer_id)
    return {
        "id": a.id,
        "round_id": a.round_id,
        "reviewer_id": a.reviewer_id,
        "reviewer": user_public(rev) if rev else None,
        "slot_no": a.slot_no,
        "status": a.status,
        "status_label": ASG_STATUS_LABELS.get(a.status, a.status),
        "invited_at": a.invited_at,
        "deadline_at": a.deadline_at,
        "responded_at": a.responded_at,
        "accepted_at": a.accepted_at,
        "submitted_at": a.submitted_at,
        "closed_at": a.closed_at,
        "withdraw_by": a.withdraw_by,
        "reason": a.reason,
        "invitation_note": a.invitation_note,
        "report": editor_report_dict(db, a.report) if a.report else None,
    }


def editor_supplement_dict(s: ReportSupplement) -> dict:
    return {
        "id": s.id,
        "public_text": s.public_text,
        "confidential_note": s.confidential_note,
        "release_state": s.release_state,
        "released_at": s.released_at,
        "created_at": s.created_at,
        "editor_review_note": "",
    }


def editor_report_dict(db, r: ReviewReport) -> dict:
    reviewer = db.get(User, r.reviewer_id)
    return {
        "id": r.id,
        "assignment_id": r.assignment_id,
        "round_id": r.round_id,
        "version_id": r.version_id,
        "reviewer_id": r.reviewer_id,
        "reviewer_name": reviewer.display_name if reviewer else "",
        "reviewer_institution": reviewer.institution if reviewer else "",
        "kind": r.kind,
        "formal": r.formal,
        # 保密栏（仅编辑/主编接口返回）
        "confidential_note": r.confidential_note,
        "reviewer_recommendation": r.reviewer_recommendation,
        "editor_review_note": r.editor_review_note,
        # 可发栏
        "public_summary": r.public_summary,
        "release_state": r.release_state,
        "release_state_label": "已开放给作者" if r.release_state == REL_RELEASED else "待编辑审看开放",
        "released_at": r.released_at,
        "submitted_at": r.submitted_at,
        "invalidated_reason": r.invalidated_reason,
        "invalidated_at": r.invalidated_at,
        "late_attribution": r.late_attribution,
        "points": [{"id": p.id, "code": p.code, "content": p.content} for p in sorted(r.points, key=lambda p: p.sort_order)],
        "supplements": [editor_supplement_dict(s) for s in r.supplements],
    }


def round_editor_dict(db, rnd: ReviewRound) -> dict:
    version = db.get(ManuscriptVersion, rnd.version_id)
    rec = db.query(EditorRecommendation).filter(EditorRecommendation.round_id == rnd.id).first()
    decision = db.query(Decision).filter(Decision.round_id == rnd.id).first()
    formal_reports = [r for r in rnd.reports if r.formal and r.kind == "original"]
    return {
        "id": rnd.id,
        "seq": rnd.seq,
        "status": rnd.status,
        "status_label": RND_STATUS_LABELS.get(rnd.status, rnd.status),
        "anonymity_passed": rnd.anonymity_passed,
        "created_at": rnd.created_at,
        "closed_at": rnd.closed_at,
        "version": {
            "id": version.id,
            "version_no": version.version_no,
            "label": version.label,
            "content": version.content,
            "figures": figures_of(version),
            "change_summary": version.change_summary,
            "created_at": version.created_at,
        } if version else None,
        "assignments": [assignment_editor_dict(db, a) for a in rnd.assignments],
        "reports": [editor_report_dict(db, r) for r in rnd.reports],
        "formal_report_count": len(formal_reports),
        "seat_filled": sum(1 for a in rnd.assignments if a.status in ("accepted", "submitted")),
        "recommendation": {
            "id": rec.id,
            "recommendation": rec.recommendation,
            "rationale": rec.rationale,
            "updated_at": rec.updated_at,
            "editor_name": (db.get(User, rec.editor_id).display_name if db.get(User, rec.editor_id) else ""),
        } if rec else None,
        "decision": author_decision_dict(decision, db.get(User, decision.chief_id)) if decision else None,
    }


def editor_manuscript_detail(db, m: Manuscript) -> dict:
    from app import authorship
    editor = db.get(User, m.responsible_editor_id) if m.responsible_editor_id else None
    detail = manuscript_base(m)
    # 编辑可见作者实名身份表
    detail["author"] = {
        "user_id": m.author_id,
        "real_name": m.author_real_name,
        "institution": m.author_institution,
        "email": m.corresponding_email,
    }
    # 署名变更：严格区分“已批准名单 / 申请中名单 / 确认包”
    detail["authorship"] = authorship.manuscript_authorship_view(db, m)
    detail["responsible_editor"] = user_public(editor) if editor else None
    detail["content"] = m.current_content
    detail["recusals"] = [recusal_dict(e) for e in db.query(RecusalEntry).filter(RecusalEntry.manuscript_id == m.id).all()]
    detail["edit_logs"] = [
        {"id": e.id, "kind": e.kind, "note": e.note, "at": e.at, "content_snapshot": e.content_snapshot}
        for e in db.query(ContentEditLog).filter(ContentEditLog.manuscript_id == m.id).order_by(ContentEditLog.id.desc()).all()
    ]
    detail["assignment_logs"] = [
        {"id": l.id, "editor_id": l.editor_id, "editor_name": (db.get(User, l.editor_id).display_name if db.get(User, l.editor_id) else ""),
         "action": l.action, "note": l.note, "at": l.at}
        for l in db.query(EditorAssignmentLog).filter(EditorAssignmentLog.manuscript_id == m.id).order_by(EditorAssignmentLog.id.desc()).all()
    ]
    detail["versions"] = [
        {"id": v.id, "version_no": v.version_no, "label": v.label, "created_at": v.created_at,
         "change_summary": v.change_summary, "figures": figures_of(v), "content": v.content}
        for v in m.versions
    ]
    detail["rounds"] = [round_editor_dict(db, r) for r in m.rounds]
    pkg = db.query(RevisionPackage).filter(RevisionPackage.manuscript_id == m.id).order_by(RevisionPackage.id.desc()).first()
    detail["revision_package"] = revision_package_author_dict(db, pkg) if pkg else None
    return detail


def editor_manuscript_list_item(db, m: Manuscript) -> dict:
    item = manuscript_base(m)
    item["author_real_name"] = m.author_real_name
    item["author_institution"] = m.author_institution
    editor = db.get(User, m.responsible_editor_id) if m.responsible_editor_id else None
    item["responsible_editor_name"] = editor.display_name if editor else None
    latest_round = m.rounds[-1] if m.rounds else None
    item["latest_round_status"] = latest_round.status if latest_round else None
    item["latest_round_label"] = RND_STATUS_LABELS.get(latest_round.status, latest_round.status) if latest_round else ""
    item["formal_report_count"] = (
        sum(1 for r in latest_round.reports if r.formal and r.kind == "original") if latest_round else 0
    )
    return item
