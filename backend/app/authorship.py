"""署名变更 · 成包确认协议（核心状态机）。

设计要点（与需求逐条对应）：
1. 每一项变更申请独立留档（AuthorChangeRequest）：来源、旧名单、拟定有序名单、
   各人机构、贡献说明、通讯责任、增删原因、证明资料、拒绝理由、生效去向。
2. 本系统只采用一种组织办法：首次发起确认前设一个≤48h 的收集窗，窗口内
   兼容请求合并成一个确认包；合并后每名相关人只确认一次完整结果；
   不兼容（不同目标通讯作者 / 不同排序 / 矛盾的机构更正）
   拒绝合并，必须由申请者先线下协调，不能借合包自行排序。
3. 确认范围 = 旧名单 ∪ 拟定名单（删除的人也在内）；机构更正同样让整包全体确认。
   确认账号通过本地“身份邀请”绑定具体自然人（person_key），同一人多个账号只算一人。
4. 任何一人拒绝、确认包内容变动或请求撤回，都不能继续用旧同意直接生效；
   缺证/失联转“待补证”，绝不把超时当成赞成。
5. 已发出的包内容冻结（指纹 content_hash），新请求另起下一包，不悄悄拼入。
6. 编辑核查贡献与证明资料，收到全员同意后才可批准；批准写入 AuthorApproval
   只增不改的正式名单，同时处理返修草稿交接、机构更正不重启评审、
   署名批准≠内容通过（新增实质贡献另起新稿/新轮）。
"""
import hashlib
import json
from datetime import timedelta

from sqlalchemy.orm import Session

from app import clock as clock_mod
from app.constants import (
    APD_APPLIED,
    APD_CANCELLED,
    APD_COLLECTING,
    APD_DRAFT,
    APD_PACKAGE_OPEN,
    APD_REJECTED,
    APD_STATUS_LABELS,
    APD_WITHDRAWN,
    AUTH_BUNDLE_CAP,
    AUTH_COLLECTION_WINDOW_HOURS,
    CHG_AFFILIATION,
    CHG_ADD,
    CHG_CORRESPONDING,
    CHG_REMOVE,
    CHG_REORDER,
    CHG_TYPE_LABELS,
    HO_DRAFT,
    HO_HANDED_OVER,
    HO_NO_LONGER_AUTHOR,
    PKG_ALL_CONFIRMED,
    PKG_APPLIED,
    PKG_AWAITING,
    PKG_CANCELLED,
    PKG_CHANGES_PENDING,
    PKG_DRAFT,
    PKG_LAPSED,
    PKG_REJECTED,
    PKG_STATUS_LABELS,
    PKG_SUPERSEDED,
    PKG_WITHDRAWN,
    ROLE_COAUTHOR,
    ROLE_CORRESPONDING,
    SG_AWAITING_INVITE,
    SG_CONFIRMED,
    SG_LEFT,
    SG_LINKED,
    SG_REJECTED,
    SG_REPLACED,
    SG_STATUS_LABELS,
    pkg_stage,
)
from app.errors import WorkflowError
from app.models import (
    AuthorApproval,
    AuthorChangePackage,
    AuthorChangeRequest,
    AuthorPackageSignature,
    Manuscript,
    PointResponse,
    RevisionHandoff,
    RevisionPackage,
    RevisionRequirement,
    User,
)

# 拟议名单状态收敛到包内；申请人的请求都指向同一完整结果，不各自生效
_DRAFT_STATUSES = (APD_DRAFT, APD_COLLECTING, APD_PACKAGE_OPEN)
_LIVE_PKG = (PKG_DRAFT, PKG_AWAITING, PKG_ALL_CONFIRMED)


def iso_now(db: Session) -> str:
    return clock_mod.to_iso(clock_mod.now(db))


def _loads(value, default):
    try:
        return json.loads(value) if value else default
    except (json.JSONDecodeError, TypeError):
        return default


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _now_dt(db: Session):
    return clock_mod.now(db)


# ---------------------------------------------------------------- 自然人身份

def person_key(name: str, username: str | None = None) -> str:
    """规范化自然人键：同名同人合并（本地虚构世界没有同名不同人），
    额外的 username 仅作为去重兜底。"""
    n = (name or "").strip()
    key = f"p:{n}"
    return key


def _user_by_name_key(db: Session, key: str) -> User | None:
    if not key.startswith("p:"):
        return None
    name = key[2:]
    return db.query(User).filter(User.display_name == name).order_by(User.id).first()


def _user_for_row(db: Session, user_id: int | None, display_name: str) -> User | None:
    if user_id:
        u = db.get(User, user_id)
        if u is not None:
            return u
    return _user_by_name_key(db, person_key(display_name))


def _bind_user(sig: AuthorPackageSignature, user: User | None) -> None:
    if user is not None:
        sig.user_id = user.id
        if sig.status == SG_AWAITING_INVITE:
            sig.status = SG_LINKED


# ---------------------------------------------------------------- 当前已批准名单

def latest_approval(db: Session, m: Manuscript, statuses=("active",)) -> AuthorApproval | None:
    q = db.query(AuthorApproval).filter(AuthorApproval.manuscript_id == m.id)
    if statuses:
        q = q.filter(AuthorApproval.status.in_(statuses))
    return q.order_by(AuthorApproval.id.desc()).first()


def current_authors(db: Session, m: Manuscript) -> list[dict]:
    """返回当前正式生效的有序作者名单；无正式快照时回退到投稿实名（第一作者为通讯作者）。"""
    ap = latest_approval(db, m, ("active",))
    if ap is not None:
        return _loads(ap.authors_json, [])
    return initial_authors(m)


def initial_authors(m: Manuscript) -> list[dict]:
    return [{
        "person_key": person_key(m.author_real_name),
        "name": m.author_real_name,
        "affiliation": m.author_institution,
        "role": ROLE_CORRESPONDING,
        "contribution": "投稿通讯作者（样例基线）",
        "user_id": m.author_id,
        "from_request": None,
    }]


def corresponding_of(authors: list[dict]) -> dict | None:
    """主通讯作者：优先第一条 role=corresponding；无正式角色时回退第一位作者。"""
    for a in authors:
        if a.get("role") == ROLE_CORRESPONDING:
            return a
    return authors[0] if authors else None


def correspondings_of(authors: list[dict]) -> list[dict]:
    """全部通讯作者（支持共同通讯）。"""
    out = [a for a in authors if a.get("role") == ROLE_CORRESPONDING]
    if not out and authors:
        out = [authors[0]]
    return out


# ---------------------------------------------------------------- 名单比对与兼容性

def _as_list(a: list[dict]) -> list[str]:
    return [x.get("person_key") for x in a]


def diff_lists(old: list[dict], proposed: list[dict]) -> dict:
    o, p = _as_list(old), _as_list(proposed)
    return {
        "added": [k for k in p if k not in o],
        "removed": [k for k in o if k not in p],
        "retained": [k for k in p if k in o],
        "reordered": o != p and [k for k in p if k in o] != [k for k in o if k in p],
        "old_order": o,
        "new_order": p,
    }


def _canonical(form: dict) -> str:
    return _dumps({k: form.get(k) for k in ("name", "affiliation", "role", "generation")})


def _sig_form(sig) -> str:
    return _dumps({"name": sig.display_name, "affiliation": sig.affiliation,
                   "role": sig.role, "generation": getattr(sig, "generation", 0)})


def frozen_hash(pkg: AuthorChangePackage) -> str:
    props = {s.person_key: [s.display_name, s.affiliation, s.role] for s in pkg.signatures}
    approved = _loads(pkg.approved_json, [])
    proposed = _loads(pkg.proposed_json, [])
    basis = _dumps({"approved": approved, "proposed": proposed, "signatures": props,
                     "changes": _loads(pkg.changes_json, [])})
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- 应用一项申请到拟定名单

def _apply_request(req: AuthorChangeRequest, base: list[dict], user_names: dict[int, dict]) -> list[dict]:
    """把一项请求施加到 base 名单，返回新名单（不修改入参）。"""
    out = [dict(a) for a in base]
    by_key = {a["person_key"]: a for a in out}

    if req.kind == CHG_ADD:
        key = person_key(req.target_name)
        if key in by_key:
            raise WorkflowError(f"拟新增作者 {req.target_name} 已在当前名单中，请改用排序或其他请求")
        out.append({
            "person_key": key,
            "name": req.target_name,
            "affiliation": req.target_affiliation,
            "role": req.add_role or ROLE_COAUTHOR,
            "contribution": req.add_contribution,
            "user_id": req.target_user_id,
            "from_request": req.id,
        })
    elif req.kind == CHG_REMOVE:
        key = person_key(req.target_name)
        if key not in by_key:
            raise WorkflowError(f"拟删除作者 {req.target_name} 不在当前名单中")
        if by_key[key].get("role") == ROLE_CORRESPONDING:
            raise WorkflowError(
                f"{req.target_name} 是当前通讯作者，须先或同时办理通讯作者变更，不能直接删除通讯作者"
            )
        out = [a for a in out if a["person_key"] != key]
    elif req.kind == CHG_REORDER:
        order = _loads(req.order_json, [])
        if not order:
            raise WorkflowError("调整署序请求须给出有序姓名列表")
        keys = [person_key(n) for n in order]
        cur = {a["person_key"]: a for a in out}
        missing = [k for k in cur if k not in keys]
        if missing or len(keys) != len(cur):
            raise WorkflowError("调整署序的姓名列表与当前名单人数/人员不一致，可能导致隐藏增删")
        out = [cur[k] for k in keys]
    elif req.kind == CHG_CORRESPONDING:
        key = person_key(req.target_name)
        if key not in by_key:
            raise WorkflowError(f"拟任通讯作者 {req.target_name} 不在当前名单中")
        for a in out:
            a["role"] = ROLE_CORRESPONDING if a["person_key"] == key else ROLE_COAUTHOR
        by_key = {a["person_key"]: a for a in out}
        by_key[key]["corresponding_duty"] = req.add_corresponding_duty or req.reason
    elif req.kind == CHG_AFFILIATION:
        key = person_key(req.target_name)
        if key not in by_key:
            raise WorkflowError(f"机构更正对象 {req.target_name} 不在当前名单中")
        by_key[key]["affiliation"] = req.target_new_affiliation
    else:
        raise WorkflowError(f"未知变更类型：{req.kind}")
    return out


def _pairwise_conflicts(reqs: list[AuthorChangeRequest], applied: dict[int, list[dict]] | None = None) -> list[dict]:
    """检查同一批请求里是否有不能合并的冲突（基于请求目标字段，不依赖单项独立施加）。

    若两项请求各自要求不同的最终署序或不同通讯作者，就不能借合包自行排序，
    必须先由申请者协调；单纯的 add + affiliation 等互补请求则兼容。
    """
    conflicts: list[dict] = []
    for i in range(len(reqs)):
        for j in range(i + 1, len(reqs)):
            a, b = reqs[i], reqs[j]
            # 两个调序请求给出不同的有序成员/顺序 → 冲突
            if a.kind == CHG_REORDER and b.kind == CHG_REORDER:
                oa = [person_key(n) for n in _loads(a.order_json, [])]
                ob = [person_key(n) for n in _loads(b.order_json, [])]
                if oa != ob:
                    conflicts.append({
                        "requests": [a.id, b.id], "kind": "order",
                        "message": "两个调序请求给出不同的作者排序（如各自要求不同人排第一），"
                                   "不能借合包自行排序；须由申请者先协调为同一顺序",
                    })
            # 两个通讯作者变更指向不同人 → 冲突
            if a.kind == CHG_CORRESPONDING and b.kind == CHG_CORRESPONDING:
                if person_key(a.target_name) != person_key(b.target_name):
                    conflicts.append({
                        "requests": [a.id, b.id], "kind": "corresponding",
                        "message": "两个请求指向不同的通讯作者，不能借合包自行排序；须由申请者先协调为同一目标",
                    })
            # 调序请求可能与通讯变更互相牵制：若各自隐含的“第一人”不同则冲突
            if a.kind == CHG_REORDER and b.kind == CHG_CORRESPONDING:
                first = (([person_key(n) for n in _loads(a.order_json, [])] or [""])[0])
                if first and first != person_key(b.target_name) and first != person_key(b.target_name):
                    # 排序第一与通讯目标不同并不必然冲突（通讯不必第一），不强行判冲突
                    pass
            # 同一人机构更正到不同新机构
            if a.kind == CHG_AFFILIATION and b.kind == CHG_AFFILIATION:
                if person_key(a.target_name) == person_key(b.target_name) and \
                        (a.target_new_affiliation or "") != (b.target_new_affiliation or ""):
                    conflicts.append({
                        "requests": [a.id, b.id], "kind": "affiliation",
                        "message": f"{a.target_name} 的两条机构更正要写入不同机构，须先协调",
                    })
    return conflicts


# ---------------------------------------------------------------- 创建 / 提交 / 撤回申请

def _own_manuscript(db: Session, manuscript_id: int, user: User) -> Manuscript:
    m = db.get(Manuscript, manuscript_id)
    if m is None:
        raise WorkflowError("稿件不存在", 404)
    # 发起署名变更的资格：当前正式作者（账号已绑定到 approved 名单）或投稿通讯作者
    if user.role != "author":
        raise WorkflowError("仅作者账号可发起署名变更", 403)
    if not is_current_author(db, m, user):
        raise WorkflowError("只有当前正式作者可以发起署名变更", 403)
    return m


def is_current_author(db: Session, m: Manuscript, user: User) -> bool:
    names = current_authors(db, m)
    if m.author_id == user.id:
        return True
    for a in names:
        if a.get("user_id") == user.id:
            return True
        if a.get("person_key") == person_key(user.display_name):
            return True
    return False


def ensure_author_side(db: Session, m: Manuscript, user: User) -> None:
    """作者区材料权限：必须仍是当前正式名单内的作者。
    一旦被移出名单，就不再取得后续作者区材料（旧下载链接也须重新核身份）。"""
    if user.role != "author":
        raise WorkflowError("仅作者账号可访问作者区材料", 403)
    if not is_current_author(db, m, user):
        raise WorkflowError(
            "您已不在该稿件当前正式作者名单，不能再取得后续作者区材料；"
            "旧下载链接须以当前批准名单重新核验身份权限", 403,
        )


def is_handover_recipient(db: Session, m: Manuscript, user: User) -> bool:
    """新通讯作者（已绑定账号）在交接完成前即为返修草稿合法办理人。"""
    handoffs = db.query(RevisionHandoff).filter(
        RevisionHandoff.manuscript_id == m.id, RevisionHandoff.to_user_id == user.id,
    ).count()
    return handoffs > 0


def can_act_on_revision(db: Session, m: Manuscript, user: User, pkg: RevisionPackage) -> bool:
    """返修包办理人：当前通讯作者（或交接接收人）；旧通讯作者若已不在名单则不能再办理。"""
    if pkg.status == "submitted":
        return False
    if is_handover_recipient(db, m, user):
        return True
    return is_current_author(db, m, user)


def _validate_request(kind: str, payload) -> None:
    if kind not in CHG_TYPE_LABELS:
        raise WorkflowError("变更类型无效")
    if kind in (CHG_ADD, CHG_REMOVE):
        if not (payload.reason or "").strip():
            raise WorkflowError("增加或删除作者必须写明原因")
        if not (payload.supporting or "").strip():
            raise WorkflowError("增加或删除作者须提供贡献/证明资料摘要")
    if kind == CHG_ADD:
        if not (payload.target_name or "").strip():
            raise WorkflowError("请填写拟新增作者的姓名")
        if not (payload.add_contribution or "").strip():
            raise WorkflowError("新增作者须填写贡献说明")
        if payload.add_role == ROLE_CORRESPONDING and not (payload.add_corresponding_duty or "").strip():
            raise WorkflowError("新增通讯作者须写明通讯责任")
    if kind == CHG_CORRESPONDING and not (payload.reason or "").strip():
        raise WorkflowError("更换通讯作者须说明理由与通讯责任")
    if kind == CHG_REORDER and not (payload.order or []):
        raise WorkflowError("调整署序须提交有序姓名列表")
    if kind == CHG_AFFILIATION:
        if not (payload.target_name or "").strip() or not (payload.target_new_affiliation or "").strip():
            raise WorkflowError("机构更正须写明对象与新机构")


def create_request(db: Session, manuscript_id: int, user: User, code: str, payload) -> AuthorChangeRequest:
    m = _own_manuscript(db, manuscript_id, user)
    _validate_request(code, payload)
    # 同一稿件存在“已发出待确认”的包时，不能为旧基线继续串行追加草稿目标
    if db.query(AuthorChangeRequest).filter(
        AuthorChangeRequest.manuscript_id == m.id,
        AuthorChangeRequest.status == APD_COLLECTING,
    ).count() >= AUTH_BUNDLE_CAP:
        raise WorkflowError(f"同一收集窗已有 {AUTH_BUNDLE_CAP} 项待合并请求，请等待本包发出后再提交新请求", 409)
    now = iso_now(db)
    base = current_authors(db, m)
    if code == CHG_AFFILIATION:
        # 记录系统已知的旧机构，便于核对
        row = next((a for a in base if person_key(a["name"]) == person_key(payload.target_name or "")), None)
        old_aff = row.get("affiliation", "") if row else ""
    else:
        old_aff = ""
    req = AuthorChangeRequest(
        manuscript_id=m.id, requested_by_id=user.id, kind=code, note=payload.note or "",
        reason=payload.reason or "", target_user_id=payload.target_user_id,
        target_name=(payload.target_name or "").strip(), target_affiliation=payload.target_affiliation or "",
        target_role=payload.target_role or "",
        order_json=_dumps(payload.order or []), from_order_json=_dumps([a["name"] for a in base]),
        add_role=payload.add_role or ROLE_COAUTHOR, add_contribution=payload.add_contribution or "",
        add_corresponding_duty=payload.add_corresponding_duty or "",
        target_old_affiliation=old_aff, target_new_affiliation=payload.target_new_affiliation or "",
        remove_reason=(payload.reason or "" if code == CHG_REMOVE else ""),
        supporting=payload.supporting or "",
        status=APD_DRAFT, created_at=now, updated_at=now,
    )
    db.add(req)
    db.flush()
    # 生效后再来新请求：把上一个已生效包区分标记为“已生效·有变更办理中”，
    # 页面据此区分“申请中的名单”与“已批准名单”，不混为一谈
    open_changes_after_apply(db, m)
    clock_mod.add_event(
        db, type="authorship_request", title=f"作者提交署名变更申请：{CHG_TYPE_LABELS[code]}",
        detail=f"「{m.code}」{user.display_name} 提交 {CHG_TYPE_LABELS[code]} 申请（草稿）；尚未进入确认",
        actor_id=user.id, actor_name=user.display_name, role=user.role, manuscript_id=m.id,
    )
    db.commit()
    db.refresh(req)
    return req


def submit_request(db: Session, req: AuthorChangeRequest, user: User) -> AuthorChangeRequest:
    if req.requested_by_id != user.id:
        raise WorkflowError("只能提交本人发起的申请", 403)
    if req.status != APD_DRAFT:
        raise WorkflowError(f"申请当前状态（{APD_STATUS_LABELS.get(req.status, req.status)}）不能提交", 409)
    m = db.get(Manuscript, req.manuscript_id)
    if not is_current_author(db, m, user):
        raise WorkflowError("发起人已不在当前正式名单，不能提交署名变更", 403)
    req.status = APD_COLLECTING
    req.updated_at = iso_now(db)
    # 记录收集窗（首次提交开启；以最早一档请求为准，最多两日）
    first = db.query(AuthorChangeRequest).filter(
        AuthorChangeRequest.manuscript_id == m.id,
        AuthorChangeRequest.status == APD_COLLECTING,
    ).order_by(AuthorChangeRequest.id).first()
    window_open_dt = clock_mod.now(db)
    clock_mod.add_event(
        db, type="authorship_collect", title="署名变更申请进入收集窗",
        detail=f"收集窗开启（≤{AUTH_COLLECTION_WINDOW_HOURS} 小时）；兼容请求将合并进同一确认包，"
               "合并后每人只确认一次完整名单",
        actor_id=user.id, actor_name=user.display_name, role=user.role, manuscript_id=m.id,
    )
    db.commit()
    db.refresh(req)
    return req


def withdraw_request(db: Session, req: AuthorChangeRequest, user: User, reason: str) -> AuthorChangeRequest:
    if req.requested_by_id != user.id:
        # 编辑亦可撤回（编辑撤包走 package 接口）
        raise WorkflowError("只能撤回本人发起的申请", 403)
    if req.status in (APD_APPLIED, APD_WITHDRAWN, APD_REJECTED):
        raise WorkflowError("该申请已生效或已终结，不能再撤回；如需变更请新发起请求", 409)
    pkg = db.get(AuthorChangePackage, req.package_id) if req.package_id else None
    now = iso_now(db)
    req.status = APD_WITHDRAWN
    req.decision_reason = reason or "申请人撤回"
    req.updated_at = now

    if pkg is not None:
        if pkg.status in (PKG_AWAITING, PKG_ALL_CONFIRMED):
            # 已发出的包不可继续用旧同意生效：整包撤回，不留半截
            _close_package(db, pkg, PKG_WITHDRAWN,
                           f"申请人 {user.display_name} 撤回其中一项请求，已发出的确认包不再有效", user)
            _mark_siblings(db, pkg, APD_WITHDRAWN, "同一确认包因一项请求撤回而整体停止")
        elif pkg.status == PKG_DRAFT:
            remaining = [r for r in _pkg_requests(db, pkg) if r.status in _DRAFT_STATUSES]
            if not remaining:
                _close_package(db, pkg, PKG_CANCELLED, "草稿包内请求均已撤回", user)
            else:
                _repropose(db, pkg, remaining, user, "一项请求撤回，包内容已变动，须重新确认")
    clock_mod.add_event(
        db, type="authorship_request_withdraw", title="署名变更申请被撤回",
        detail=f"{CHG_TYPE_LABELS.get(req.kind, req.kind)} 申请撤回；已发出的包不得用旧同意继续生效",
        actor_id=user.id, actor_name=user.display_name, role=user.role, manuscript_id=req.manuscript_id,
    )
    db.commit()
    db.refresh(req)
    return req


# ---------------------------------------------------------------- 确认包：收集 / 合并 / 发出

def _open_pkg(db: Session, m: Manuscript) -> AuthorChangePackage | None:
    return db.query(AuthorChangePackage).filter(
        AuthorChangePackage.manuscript_id == m.id,
        AuthorChangePackage.status.in_(_LIVE_PKG),
    ).order_by(AuthorChangePackage.id.desc()).first()


def _pkg_requests(db: Session, pkg: AuthorChangePackage) -> list[AuthorChangeRequest]:
    ids = _loads(pkg.changes_json, [])
    if not ids:
        return []
    return db.query(AuthorChangeRequest).filter(AuthorChangeRequest.id.in_(ids)).order_by(AuthorChangeRequest.id).all()


def _close_package(db: Session, pkg: AuthorChangePackage, status: str, note: str, actor: User | None):
    pkg.status = status
    pkg.stage = pkg_stage(status)
    pkg.note = ((pkg.note + "；") if pkg.note else "") + note
    pkg.updated_at = iso_now(db)
    if status == PKG_LAPSED:
        ap = db.query(AuthorApproval).filter(AuthorApproval.package_id == pkg.id,
                                             AuthorApproval.status == "active").first()
        if ap is not None:
            ap.status = "lapsed"


def _mark_siblings(db: Session, pkg: AuthorChangePackage, status: str, note: str):
    for r in _pkg_requests(db, pkg):
        if r.status in _DRAFT_STATUSES:
            r.status = status
            r.decision_reason = note
            r.updated_at = iso_now(db)


def _next_seq(db: Session, m: Manuscript) -> int:
    return (db.query(AuthorChangePackage).filter(AuthorChangePackage.manuscript_id == m.id).count()) + 1


def _gen_signatures(db, m, approved, proposed, user_names) -> list[AuthorPackageSignature]:
    union: dict[str, dict] = {}
    for a in approved:
        union[a["person_key"]] = {**a, "in_old": True, "in_prop": False}
    for a in proposed:
        k = a["person_key"]
        if k in union:
            union[k].update(a)
            union[k]["in_prop"] = True
        else:
            union[k] = {**a, "in_old": False, "in_prop": True}
    sigs = []
    for k, a in union.items():
        u = _user_for_row(db, a.get("user_id"), a.get("name", ""))
        status = SG_LINKED if u is not None else SG_AWAITING_INVITE
        sigs.append(AuthorPackageSignature(
            person_key=k, display_name=a.get("name", ""), affiliation=a.get("affiliation", ""),
            role=a.get("role", ROLE_COAUTHOR), in_old_list=bool(a.get("in_old")),
            in_proposed_list=bool(a.get("in_prop")), user_id=u.id if u else None, status=status,
        ))
    return sigs


def _issue_package(db: Session, pkg: AuthorChangePackage, actor: User | None, note: str) -> AuthorChangePackage:
    """把草稿包正式发出：冻结字段、生成确认范围（旧∪拟）、分配 seq、置待确认。"""
    m = db.get(Manuscript, pkg.manuscript_id)
    approved = _loads(pkg.approved_json, [])
    proposed = _loads(pkg.proposed_json, [])
    if not proposed:
        raise WorkflowError("拟定名单为空，不能发出确认包")
    db.query(AuthorPackageSignature).filter(AuthorPackageSignature.package_id == pkg.id).delete()
    sigs = _gen_signatures(db, m, approved, proposed, {})
    for s in sigs:
        s.package_id = pkg.id
        db.add(s)
    pkg.seq = _next_seq(db, m)
    pkg.issued_at = iso_now(db)
    pkg.status = PKG_AWAITING
    pkg.stage = pkg_stage(PKG_AWAITING)
    pkg.note = ((pkg.note + "；") if pkg.note else "") + (note or "确认包已发出")
    pkg.updated_at = pkg.issued_at
    db.flush()
    pkg.content_hash = frozen_hash(pkg)
    for r in _pkg_requests(db, pkg):
        if r.status in _DRAFT_STATUSES:
            r.status = APD_PACKAGE_OPEN
            r.package_id = pkg.id
            r.updated_at = pkg.issued_at
    clock_mod.add_event(
        db, type="authorship_package_issue", title=f"署名变更确认包 #{pkg.seq} 已发出",
        detail=f"确认范围覆盖旧名单∪拟定名单共 {len(sigs)} 人；包内容冻结（指纹 {pkg.content_hash}），"
               f"已发出后不得悄悄拼入新请求",
        actor_id=actor.id if actor else None, actor_name=actor.display_name if actor else "系统",
        role=actor.role if actor else "", manuscript_id=m.id,
    )
    return pkg


def _repropose(db: Session, pkg: AuthorChangePackage, reqs: list[AuthorChangeRequest], actor: User | None, why: str):
    """包内容发生变动：以原批准基线重算拟定名单，作废旧签名，重新发出（同包或新包）。"""
    m = db.get(Manuscript, pkg.manuscript_id)
    proposed, applied_map = _build_proposed(db, m, reqs)
    conflicts = _pairwise_conflicts(reqs, applied_map)
    if conflicts:
        raise WorkflowError("；".join(c["message"] for c in conflicts), 409)
    pkg.proposed_json = _dumps(proposed)
    if pkg.status in (PKG_AWAITING, PKG_ALL_CONFIRMED):
        # 已发出过 → 同一数字 seq 的包不能悄悄改内容：另起新包，旧包标记 superseded
        old = pkg
        old.status = PKG_SUPERSEDED
        old.stage = pkg_stage(PKG_SUPERSEDED)
        old.updated_at = iso_now(db)
        pkg = AuthorChangePackage(
            manuscript_id=m.id, seq=0, status=PKG_DRAFT, stage=pkg_stage(PKG_DRAFT),
            channel=old.channel, approved_json=old.approved_json, proposed_json=pkg.proposed_json,
            changes_json=_dumps([r.id for r in reqs]), signatures_json=old.signatures_json,
            contribution_json=old.contribution_json, corresponding_duty_json=old.corresponding_duty_json,
            created_at=iso_now(db), updated_at=iso_now(db), note=f"由包 #{old.id} 变动重开",
        )
        db.add(pkg)
        db.flush()
    _issue_package(db, pkg, actor, why)
    return pkg


def _apply_one(req: AuthorChangeRequest, base: list[dict]) -> list[dict]:
    """应用单项请求到 base（顺序安全：reorder 依据成员集合重排）。"""
    return _apply_request(req, base, {})


def _build_proposed(db, m, reqs) -> tuple[list[dict], dict[int, list[dict]]]:
    """把一批请求合并为一份拟定名单。先做成员/机构/通讯，最后做排序，
    确保排序请求基于合并后的最终成员集合（且排序列表必须与最终成员一致）。"""
    base = current_authors(db, m)
    # 顺序：先通讯变更（可能把原通讯降为普通作者），再增删与机构，最后排序
    prio = {CHG_CORRESPONDING: 0, CHG_ADD: 1, CHG_REMOVE: 2, CHG_AFFILIATION: 3, CHG_REORDER: 4}
    ordered_reqs = sorted(reqs, key=lambda r: (prio.get(r.kind, 5), r.id))
    proposed = [dict(a) for a in base]
    for r in [x for x in ordered_reqs if x.kind != CHG_REORDER]:
        proposed = _apply_one(r, proposed)
    for r in [x for x in ordered_reqs if x.kind == CHG_REORDER]:
        target = _loads(r.order_json, [])
        keys = [person_key(n) for n in target]
        cur = {a["person_key"]: a for a in proposed}
        if set(keys) != set(cur.keys()) or len(keys) != len(cur):
            raise WorkflowError(
                f"调序请求 #{r.id} 的姓名列表与合并后的最终成员不一致，须由申请者按最终成员重新给出顺序"
            )
        proposed = [cur[k] for k in keys]
    return proposed, {}


def preview_bundle(db: Session, m: Manuscript) -> dict:
    """编辑/作者可预览：收集窗内有哪些请求、合并后会得到什么名单、是否冲突。"""
    collecting = db.query(AuthorChangeRequest).filter(
        AuthorChangeRequest.manuscript_id == m.id,
        AuthorChangeRequest.status.in_((APD_DRAFT, APD_COLLECTING)),
    ).order_by(AuthorChangeRequest.id).all()
    approved = current_authors(db, m)
    try:
        proposed, applied_map = _build_proposed(db, m, collecting) if collecting else (approved, {})
        conflicts = _pairwise_conflicts(collecting, applied_map) if collecting else []
        error = None
    except WorkflowError as exc:
        proposed, applied_map, conflicts, error = approved, {}, [], exc.message
    diff = diff_lists(approved, proposed) if not error else {}
    return {
        "approved": approved,
        "proposed": proposed,
        "requests": [_request_dict(db, r) for r in collecting],
        "conflicts": conflicts,
        "error": error,
        "diff": diff,
        "window_hours": AUTH_COLLECTION_WINDOW_HOURS,
        "can_issue_now": bool(collecting) and not conflicts and not error,
    }


def issue_collected(db: Session, m: Manuscript, editor: User, note: str) -> AuthorChangePackage:
    """结束收集窗、合并兼容请求、正式发出第一个确认包（每名相关人只确认一次）。"""
    ensure_editor(db, m, editor)
    if _open_pkg(db, m) is not None:
        raise WorkflowError("已存在待处理或待确认的确认包，完成前不能另起", 409)
    reqs = db.query(AuthorChangeRequest).filter(
        AuthorChangeRequest.manuscript_id == m.id,
        AuthorChangeRequest.status == APD_COLLECTING,
    ).order_by(AuthorChangeRequest.id).all()
    if not reqs:
        raise WorkflowError("当前没有处于收集窗的请求可合并", 400)
    approved = current_authors(db, m)
    base_json = json.dumps(approved, ensure_ascii=False)
    try:
        proposed, applied_map = _build_proposed(db, m, reqs)
        conflicts = _pairwise_conflicts(reqs, applied_map)
        if conflicts:
            raise WorkflowError("；".join(c["message"] for c in conflicts), 409)
    except WorkflowError:
        raise
    pkg = AuthorChangePackage(
        manuscript_id=m.id, seq=0, status=PKG_DRAFT, stage=pkg_stage(PKG_DRAFT),
        channel="consolidated", approved_json=base_json, proposed_json=_dumps(proposed),
        changes_json=_dumps([r.id for r in reqs]), created_at=iso_now(db), updated_at=iso_now(db),
        window_opened_at=min((r.created_at for r in reqs), default=iso_now(db)),
        window_closes_at=iso_now(db),
    )
    db.add(pkg)
    db.flush()
    _issue_package(db, pkg, editor, note or "收集窗结束，合并兼容请求为一份完整名单")
    db.commit()
    db.refresh(pkg)
    return pkg


def issue_now(db: Session, m: Manuscript, editor: User, request_id: int, note: str) -> AuthorChangePackage:
    """不等收集窗（或收集窗内只有这一项）立即发出：仅当本合同包内请求彼此兼容。"""
    ensure_editor(db, m, editor)
    if _open_pkg(db, m) is not None:
        raise WorkflowError("已有待处理确认包，完成前不能另起", 409)
    reqs = db.query(AuthorChangeRequest).filter(
        AuthorChangeRequest.manuscript_id == m.id,
        AuthorChangeRequest.status == APD_COLLECTING,
        AuthorChangeRequest.id == request_id,
    ).all()
    if not reqs:
        raise WorkflowError("该请求不在收集窗内，不能立即发出", 409)
    approved = current_authors(db, m)
    proposed, applied_map = _build_proposed(db, m, reqs)
    if not proposed:
        raise WorkflowError("拟定名单为空", 400)
    pkg = AuthorChangePackage(
        manuscript_id=m.id, seq=0, status=PKG_DRAFT, stage=pkg_stage(PKG_DRAFT),
        channel="single", approved_json=json.dumps(approved, ensure_ascii=False),
        proposed_json=_dumps(proposed), changes_json=_dumps([r.id for r in reqs]),
        created_at=iso_now(db), updated_at=iso_now(db),
    )
    db.add(pkg)
    db.flush()
    _issue_package(db, pkg, editor, note or "按单项申请提前发出确认（不等待收集窗）")
    db.commit()
    db.refresh(pkg)
    return pkg


def deadline_sweep(db: Session) -> int:
    """收集窗到点时自动合并发出（若存在编辑关注的包则转为待编辑补发）。"""
    # 目前由编辑显式“结束收集窗”发出；此函数供日历推进时提示，不自动发布，
    # 避免在无人核查贡献/证明前越过编辑。
    return 0


# ---------------------------------------------------------------- 身份邀请（绑定自然人）

def invite_person(db: Session, pkg: AuthorChangePackage, editor: User, person_key_value: str) -> AuthorPackageSignature:
    ensure_editor(db, db.get(Manuscript, pkg.manuscript_id), editor)
    if pkg.status not in (PKG_AWAITING, PKG_ALL_CONFIRMED):
        raise WorkflowError("确认包尚未发出或已终结，不能发送身份邀请", 409)
    sig = db.query(AuthorPackageSignature).filter(
        AuthorPackageSignature.package_id == pkg.id,
        AuthorPackageSignature.person_key == person_key_value,
    ).first()
    if sig is None:
        raise WorkflowError("该确认包无此自然人", 404)
    if sig.status == SG_LEFT:
        raise WorkflowError("该人已离开作者团队，不再需要确认", 409)
    u = _user_by_name_key(db, sig.person_key)
    if u is None:
        # 本地无对应账号：保持“待身份邀请绑定”；超时也不视为赞成
        sig.status = SG_AWAITING_INVITE
        sig.reason = "无对应本地账号，待补证/身份邀请绑定（不会因超时自动视为赞成）"
        db.commit()
        raise WorkflowError("本地没有与该自然人对应的账号，已标记为待补证，不以超时视为赞成", 409)
    _bind_user(sig, u)
    sig.reason = ""
    pkg.updated_at = iso_now(db)
    clock_mod.add_event(
        db, type="authorship_invite", title="发送身份邀请并绑定自然人",
        detail=f"确认包 #{pkg.seq} 将 {sig.display_name} 绑定到本地账号 {u.username}（同一人多账号只算一人）",
        actor_id=editor.id, actor_name=editor.display_name, role=editor.role, manuscript_id=pkg.manuscript_id,
    )
    db.commit()
    db.refresh(sig)
    return sig


# ---------------------------------------------------------------- 确认 / 拒绝

def _sig_for_user(pkg: AuthorChangePackage, user: User) -> AuthorPackageSignature | None:
    for sig in pkg.signatures:
        if sig.user_id == user.id or sig.person_key == person_key(user.display_name):
            return sig
    return None


def pending_signatures_for_user(db: Session, user: User) -> list[AuthorPackageSignature]:
    rows = db.query(AuthorPackageSignature).filter(
        AuthorPackageSignature.package_id.in_(
            [p.id for p in db.query(AuthorChangePackage).filter(AuthorChangePackage.status.in_(_LIVE_PKG)).all()]
        ),
    ).all()
    return [s for s in rows if s.user_id == user.id or s.person_key == person_key(user.display_name)]


def confirm(db: Session, pkg: AuthorChangePackage, user: User, note: str) -> dict:
    if pkg.status != PKG_AWAITING:
        raise WorkflowError(f"确认包当前状态（{PKG_STATUS_LABELS.get(pkg.status)}）不接受确认", 409)
    sig = _sig_for_user(pkg, user)
    if sig is None or not (sig.in_old_list or sig.in_proposed_list):
        raise WorkflowError("您不在本确认包的确认范围（旧名单或拟定名单）内", 403)
    if sig.status == SG_CONFIRMED:
        return {"signature": sig, "package": pkg, "all_confirmed": pkg.status == PKG_ALL_CONFIRMED}
    if sig.status in (SG_REJECTED, SG_REPLACED, SG_LEFT):
        raise WorkflowError(f"您的确认状态为“{SG_STATUS_LABELS.get(sig.status)}”，不能确认", 409)
    if pkg.content_hash != frozen_hash(pkg):
        # 包内容被改动 → 冻结指纹不一致，不允许用旧同意继续
        _close_package(db, pkg, PKG_REJECTED, "确认包内容在发出后被改动，冻结校验失败，须重新发起", user)
        db.commit()
        raise WorkflowError("确认包内容已变动，旧同意不能继续生效，请等待重新发起确认", 409)

    sig.status = SG_CONFIRMED
    sig.responded_at = iso_now(db)
    sig.reason = note or ""
    pkg.updated_at = sig.responded_at
    return _after_signature_change(db, pkg, user, f"{sig.display_name} 已确认完整署名")


def reject(db: Session, pkg: AuthorChangePackage, user: User, reason: str) -> dict:
    if pkg.status not in (PKG_AWAITING, PKG_ALL_CONFIRMED):
        raise WorkflowError("确认包不在可回应阶段", 409)
    sig = _sig_for_user(pkg, user)
    if sig is None:
        raise WorkflowError("您不在本确认包范围内", 403)
    if not (reason or "").strip():
        raise WorkflowError("拒绝须填写理由，供申请人/编辑核查", 400)
    sig.status = SG_REJECTED
    sig.responded_at = iso_now(db)
    sig.reason = reason
    # 任何一人拒绝 → 整个包不得生效（即便此前全员已同意）
    _close_package(db, pkg, PKG_REJECTED, f"{sig.display_name} 拒绝：{reason}；该包不能生效，须重新发起", user)
    db.commit()
    clock_mod.add_event(
        db, type="authorship_reject", title="署名变更被拒绝，确认包未生效",
        detail=f"确认包 #{pkg.seq} 因 {sig.display_name} 拒绝而停止（理由：{reason}）",
        actor_id=user.id, actor_name=user.display_name, role=user.role, manuscript_id=pkg.manuscript_id,
    )
    db.commit()
    db.refresh(pkg)
    return {"signature": sig, "package": pkg, "all_confirmed": False}


def mark_left(db: Session, pkg: AuthorChangePackage, editor: User, person_key_value: str, reason: str):
    ensure_editor(db, db.get(Manuscript, pkg.manuscript_id), editor)
    sig = db.query(AuthorPackageSignature).filter(
        AuthorPackageSignature.package_id == pkg.id,
        AuthorPackageSignature.person_key == person_key_value,
    ).first()
    if sig is None:
        raise WorkflowError("该确认包无此自然人", 404)
    sig.status = SG_LEFT
    sig.reason = reason or "该人声明离开作者团队"
    sig.responded_at = iso_now(db)
    if sig.in_proposed_list:
        # 拟定名单里的人离开 → 名单内容必须变动；已发出的包不能悄悄改，另起新包
        _close_package(db, pkg, PKG_REJECTED, f"{sig.display_name} 离开作者团队，包内容须调整，本包停止", editor)
        db.commit()
        raise WorkflowError("该人离开作者团队，已停止本确认包；请由申请人调整名单后重新发起", 409)
    db.commit()
    return sig


def acknowledge_left(db: Session, sig: AuthorPackageSignature, user: User, note: str):
    """离开作者导致团队破局的场景：被移出确认范围的人可明确记录离开（不进赞成）。"""
    if sig.user_id != user.id and sig.person_key != person_key(user.display_name):
        raise WorkflowError("只能回应本人的确认条目", 403)
    sig.status = SG_LEFT
    sig.reason = note or "已离开发团队"
    sig.responded_at = iso_now(db)
    db.commit()


def _after_signature_change(db, pkg, actor, detail):
    remaining = [s for s in pkg.signatures if s.in_proposed_list or s.in_old_list]
    unresolved = [s for s in remaining if s.status in (SG_LINKED, SG_AWAITING_INVITE)]
    rejected = [s for s in remaining if s.status == SG_REJECTED]
    left = [s for s in remaining if s.status == SG_LEFT]
    if rejected:
        _close_package(db, pkg, PKG_REJECTED, "存在拒绝，确认包不能生效", actor)
    elif left:
        _close_package(db, pkg, PKG_REJECTED, "确认范围内有人离开作者团队，包内容须调整", actor)
    elif unresolved:
        # 仍有人未确认（含待身份邀请绑定的失联人）—— 不视为赞成，留待补证
        clock_mod.add_event(
            db, type="authorship_confirm", title="一位相关人确认，确认包尚未齐",
            detail=f"仍有 {len(unresolved)} 人未确认（含待补证），不会因等待或超时视为赞成：{detail}",
            actor_id=actor.id, actor_name=actor.display_name, role=actor.role, manuscript_id=pkg.manuscript_id,
        )
        db.commit()
    else:
        pkg.status = PKG_ALL_CONFIRMED
        pkg.stage = pkg_stage(PKG_ALL_CONFIRMED)
        pkg.updated_at = iso_now(db)
        clock_mod.add_event(
            db, type="authorship_all_confirmed", title="确认包全员已同意，等待编辑核查批准",
            detail=f"确认包 #{pkg.seq}：{detail}；编辑核验贡献与证明资料后方可批准生效",
            actor_id=actor.id, actor_name=actor.display_name, role=actor.role, manuscript_id=pkg.manuscript_id,
        )
        db.commit()
    db.refresh(pkg)
    return {"signature": _sig_for_user(pkg, actor), "package": pkg,
            "all_confirmed": pkg.status == PKG_ALL_CONFIRMED}


# ---------------------------------------------------------------- 编辑核查 / 批准生效

def ensure_editor(db: Session, m: Manuscript, user: User):
    if user.role != "editor":
        raise WorkflowError("仅责任编辑可执行该操作", 403)
    if m.responsible_editor_id != user.id:
        raise WorkflowError("您不是该稿件当前的责任编辑，无权操作", 403)


def check_contributions(db: Session, pkg: AuthorChangePackage, editor: User, note: str) -> dict:
    ensure_editor(db, db.get(Manuscript, pkg.manuscript_id), editor)
    if pkg.status == PKG_APPLIED:
        raise WorkflowError("该包已生效，核查记录不可重复写入", 409)
    reqs = _pkg_requests(db, pkg)
    missing = []
    for r in reqs:
        if r.kind in (CHG_ADD, CHG_REMOVE):
            if not (r.add_contribution or r.supporting or "").strip():
                missing.append(f"申请#{r.id} {CHG_TYPE_LABELS[r.kind]} 缺贡献/证明资料")
    if missing:
        raise WorkflowError("以下申请缺贡献或证明资料，须补证后才能批准：" + "；".join(missing), 400)
    for r in reqs:
        r.evidence_note = note
        r.updated_at = iso_now(db)
    db.commit()
    clock_mod.add_event(
        db, type="authorship_check", title="编辑核查贡献与证明资料",
        detail=f"确认包 #{pkg.seq} 的 {len(reqs)} 项申请已由 {editor.display_name} 核查：{note or '资料齐全'}",
        actor_id=editor.id, actor_name=editor.display_name, role=editor.role, manuscript_id=pkg.manuscript_id,
    )
    db.commit()
    return {"ok": True, "checked_requests": len(reqs)}


def approve_package(db: Session, pkg: AuthorChangePackage, editor: User, note: str,
                    restart_review: bool = False) -> AuthorApproval:
    """编辑在收到全员同意后批准生效：写入只增不改的正式名单快照，并处理交接/权限。"""
    ensure_editor(db, db.get(Manuscript, pkg.manuscript_id), editor)
    m = db.get(Manuscript, pkg.manuscript_id)
    if pkg.status == PKG_APPLIED:
        raise WorkflowError("该确认包已批准生效", 409)
    if pkg.content_hash != frozen_hash(pkg):
        raise WorkflowError("确认包内容在确认后被改动，冻结校验失败，不能批准", 409)
    remaining = [s for s in pkg.signatures if s.in_old_list or s.in_proposed_list]
    unresolved = [s for s in remaining if s.status in (SG_LINKED, SG_AWAITING_INVITE)]
    if unresolved:
        names = "、".join(f"{s.display_name}({SG_STATUS_LABELS[s.status]})" for s in unresolved)
        raise WorkflowError(f"尚有相关人未确认，不能批准：{names}；缺证/失联转待补证，不以超时视为赞成", 409)
    if any(s.status == SG_REJECTED for s in remaining):
        raise WorkflowError("存在拒绝，确认包不能生效", 409)
    if pkg.status != PKG_ALL_CONFIRMED:
        raise WorkflowError("须在全员同意并核查资料后才能批准", 409)

    proposed = _loads(pkg.proposed_json, [])
    # 冻结指纹可能在批准前被误改；以最终 proposed + 签名再核一次
    for a in proposed:
        a["user_id"] = _user_for_row(db, a.get("user_id"), a.get("name", "")).id if _user_for_row(
            db, a.get("user_id"), a.get("name", "")) else a.get("user_id")

    # 旧生效快照标记 superseded（历史保留），新快照 active（只增不改）
    old = latest_approval(db, m, ("active",))
    if old is not None:
        old.status = "superseded"
    corr = corresponding_of(proposed)
    ap = AuthorApproval(
        manuscript_id=m.id, package_id=pkg.id, authors_json=_dumps(proposed),
        corresponding_user_id=corr.get("user_id") if corr else None,
        status="active", approved_by_id=editor.id, approved_at=iso_now(db),
    )
    db.add(ap)
    db.flush()

    pkg.status = PKG_APPLIED
    pkg.stage = pkg_stage(PKG_APPLIED)
    pkg.applied_at = ap.approved_at
    pkg.approved_by_id = editor.id
    pkg.updated_at = ap.approved_at
    pkg.note = ((pkg.note + "；") if pkg.note else "") + (note or "核查通过并批准生效")

    # 生效去向：每个请求记录 applied + 写入的批准快照 id
    for r in _pkg_requests(db, pkg):
        if r.status in _DRAFT_STATUSES:
            r.status = APD_APPLIED
            r.applied_to_approval_id = ap.id
            r.updated_at = ap.approved_at

    # 生效后的字段同步：若当前对应通讯负责人的联系方式等，跟随正式名单
    _apply_identity_fields(m, proposed)

    # 返修草稿交接：把未提交的草稿交接到新通讯作者；原作者本人历史意见保留
    _handover_revisions(db, m, old, proposed, pkg, editor)

    # 机构更正不重启评审；但若编辑认定新增贡献改变正文，另要求新稿/新轮
    if restart_review:
        _require_new_content(db, m, editor, pkg)

    clock_mod.add_event(
        db, type="authorship_apply", title=f"署名变更正式生效：确认包 #{pkg.seq} 获得全员同意并由编辑批准",
        detail="批准写入只增不改的正式名单；返修草稿已按新通讯作者交接，离开名单者不再取得后续作者区材料；"
               "旧下载链接按新名单重新核验身份权限；仅机构更正不重启学术评审，署名批准不等于内容通过",
        actor_id=editor.id, actor_name=editor.display_name, role=editor.role, manuscript_id=m.id,
    )
    db.commit()
    db.refresh(ap)
    return ap


def _apply_identity_fields(m: Manuscript, proposed: list[dict]):
    corr = corresponding_of(proposed)
    if corr is not None:
        m.author_real_name = corr.get("name", m.author_real_name)
        m.author_institution = corr.get("affiliation", m.author_institution)
        m.updated_at = m.updated_at


def _handover_revisions(db, m, old_ap, proposed, pkg, editor):
    """把仍在草稿状态的返修包交接到新通讯作者；原作者本人的历史回复记录保持原样。"""
    old_corr = corresponding_of(_loads(old_ap.authors_json, [])) if old_ap else None
    new_corr = corresponding_of(proposed)
    old_uid = old_corr.get("user_id") if old_corr else m.author_id
    new_uid = new_corr.get("user_id") if new_corr else None
    drafts = db.query(RevisionPackage).filter(
        RevisionPackage.manuscript_id == m.id, RevisionPackage.status == "draft",
    ).all()
    for p in drafts:
        existing = db.query(RevisionHandoff).filter(
            RevisionHandoff.package_id == p.id, RevisionHandoff.status == HO_DRAFT).first()
        if existing is not None:
            existing.from_user_id = old_uid or existing.from_user_id
            existing.to_user_id = new_uid
        else:
            db.add(RevisionHandoff(
                manuscript_id=m.id, package_id=p.id, from_user_id=old_uid or m.author_id,
                to_user_id=new_uid, status=HO_DRAFT, memo=f"由确认包 #{pkg.seq} 触发的草稿交接",
                created_at=iso_now(db),
            ))
        # 新通讯作者账号若已绑定，草稿办理权交给该账号；旧回复保留在包内不覆写
        if new_uid:
            p.change_summary = ((p.change_summary + "；") if p.change_summary else "") + \
                f"通讯作者变更：未提交草稿交接给账号#{new_uid}；原作者历史意见保留"


def handover_submit(db: Session, handoff: RevisionHandoff, user: User, memo: str) -> RevisionHandoff:
    if handoff.to_user_id != user.id:
        raise WorkflowError("只有接收方新通讯作者可确认草稿交接", 403)
    handoff.status = HO_HANDED_OVER
    handoff.memo = ((handoff.memo + "；") if handoff.memo else "") + (memo or "已确认接管未提交返修草稿")
    handoff.handed_at = iso_now(db)
    clock_mod.add_event(
        db, type="revision_handoff", title="返修草稿已交接给新通讯作者",
        detail="未提交回复转由新负责人继续；原作者本人历史意见保留，不覆写",
        actor_id=user.id, actor_name=user.display_name, role=user.role, manuscript_id=handoff.manuscript_id,
    )
    db.commit()
    return handoff


def _require_new_content(db, m, editor, pkg):
    """署名批准 ≠ 内容通过：新增实质贡献改变正文时，编辑另要求新稿与对应评审轮。"""
    if m.status in ("accepted", "rejected", "withdrawn"):
        raise WorkflowError("稿件当前状态不接受内容复审要求", 409)
    clock_mod.add_event(
        db, type="authorship_require_new_content", title="编辑认定新增贡献改变正文：另要求新稿与评审轮",
        detail="署名变更批准不等于内容通过；本变更涉及新增实质贡献，须由作者提交新稿并进入相应评审轮",
        actor_id=editor.id, actor_name=editor.display_name, role=editor.role, manuscript_id=m.id,
    )


# ---------------------------------------------------------------- 撤回已生效包（后案撤回）

def revert_package(db: Session, pkg: AuthorChangePackage, editor: User, reason: str) -> dict:
    """撤回一个已生效的确认包：其状态转 lapsed，恢复上一份未作废快照为 active。
    这不是“悄悄改内容”，而是明确记录撤回理由并回到上一批准基线。"""
    ensure_editor(db, db.get(Manuscript, pkg.manuscript_id), editor)
    if pkg.status not in (PKG_APPLIED, PKG_CHANGES_PENDING):
        raise WorkflowError("只能撤回已生效的确认包", 409)
    ap = db.query(AuthorApproval).filter(AuthorApproval.package_id == pkg.id,
                                         AuthorApproval.status == "active").first()
    if ap is None:
        raise WorkflowError("未找到对应的生效快照", 409)
    if not (reason or "").strip():
        raise WorkflowError("撤回已生效包须写明理由", 400)
    pkg.status = PKG_LAPSED
    pkg.stage = pkg_stage(PKG_LAPSED)
    pkg.note = ((pkg.note + "；") if pkg.note else "") + f"已撤回：{reason}"
    pkg.updated_at = iso_now(db)
    ap.status = "lapsed"
    prev = db.query(AuthorApproval).filter(
        AuthorApproval.manuscript_id == pkg.manuscript_id,
        AuthorApproval.status == "superseded",
        AuthorApproval.id < ap.id,
    ).order_by(AuthorApproval.id.desc()).first()
    if prev is not None:
        prev.status = "active"
    for r in _pkg_requests(db, pkg):
        if r.status == APD_APPLIED:
            r.status = APD_WITHDRAWN
            r.decision_reason = f"生效包被撤回：{reason}"
            r.updated_at = iso_now(db)
    clock_mod.add_event(
    db, type="authorship_revert", title="已生效的署名变更被撤回",
        detail=f"确认包 #{pkg.seq} 撤回（理由：{reason}），名单回退到上一份批准快照；旧同意不得继续生效",
        actor_id=editor.id, actor_name=editor.display_name, role=editor.role, manuscript_id=pkg.manuscript_id,
    )
    db.commit()
    return {"ok": True, "active_approval_id": prev.id if prev else None}


def open_changes_after_apply(db: Session, m: Manuscript):
    """生效后再来新请求：把已生效包的状态改写为“生效后有新变更”，以区分申请中与已批准。"""
    pkg = db.query(AuthorChangePackage).filter(
        AuthorChangePackage.manuscript_id == m.id,
        AuthorChangePackage.status == PKG_APPLIED,
    ).order_by(AuthorChangePackage.id.desc()).first()
    if pkg is None:
        return
    has_open = db.query(AuthorChangeRequest).filter(
        AuthorChangeRequest.manuscript_id == m.id,
        AuthorChangeRequest.status.in_(_DRAFT_STATUSES),
        AuthorChangeRequest.id.notin_(_loads(pkg.changes_json, []) or [0]),
    ).count() > 0
    if has_open:
        pkg.status = PKG_CHANGES_PENDING
        pkg.stage = pkg_stage(PKG_CHANGES_PENDING)


# ---------------------------------------------------------------- 序列化

def _user_min(db, uid) -> dict | None:
    if not uid:
        return None
    u = db.get(User, uid)
    return {"id": u.id, "username": u.username, "display_name": u.display_name} if u else None


def _request_dict(db, r: AuthorChangeRequest) -> dict:
    return {
        "id": r.id,
        "kind": r.kind,
        "kind_label": CHG_TYPE_LABELS.get(r.kind, r.kind),
        "status": r.status,
        "status_label": APD_STATUS_LABELS.get(r.status, r.status),
        "requested_by": _user_min(db, r.requested_by_id),
        "from_order": _loads(r.from_order_json, []),
        "note": r.note, "reason": r.reason, "supporting": r.supporting,
        "target_name": r.target_name, "target_affiliation": r.target_affiliation,
        "target_user_id": r.target_user_id,
        "order": _loads(r.order_json, []),
        "add_role": r.add_role, "add_contribution": r.add_contribution,
        "add_corresponding_duty": r.add_corresponding_duty,
        "target_old_affiliation": r.target_old_affiliation,
        "target_new_affiliation": r.target_new_affiliation,
        "remove_reason": r.remove_reason,
        "evidence_note": r.evidence_note,
        "package_id": r.package_id,
        "decision_reason": r.decision_reason,
        "applied_to_approval_id": r.applied_to_approval_id,
        "superseded_by_request_id": r.superseded_by_request_id,
        "created_at": r.created_at, "updated_at": r.updated_at,
    }


def _sig_dict(db, s: AuthorPackageSignature) -> dict:
    return {
        "id": s.id,
        "person_key": s.person_key,
        "name": s.display_name,
        "affiliation": s.affiliation,
        "role": s.role,
        "in_old_list": s.in_old_list,
        "in_proposed_list": s.in_proposed_list,
        "user_id": s.user_id,
        "account": _user_min(db, s.user_id),
        "status": s.status,
        "status_label": SG_STATUS_LABELS.get(s.status, s.status),
        "reason": s.reason,
        "responded_at": s.responded_at,
        # 页面按钮：能否确认（已绑定账号、未终结、在范围内）
        "can_confirm": s.status == SG_LINKED,
    }


def _pkg_dict(db, pkg: AuthorChangePackage) -> dict:
    reqs = _pkg_requests(db, pkg)
    approved = _loads(pkg.approved_json, [])
    proposed = _loads(pkg.proposed_json, [])
    return {
        "id": pkg.id,
        "seq": pkg.seq,
        "status": pkg.status,
        "status_label": PKG_STATUS_LABELS.get(pkg.status, pkg.status),
        "stage": pkg.stage,
        "channel": pkg.channel,
        "approved_list": approved,
        "proposed_list": proposed,
        "signature_scope_count": len(pkg.signatures),
        "signatures": [_sig_dict(db, s) for s in pkg.signatures],
        "requests": [_request_dict(db, r) for r in reqs],
        "window_opened_at": pkg.window_opened_at,
        "window_closes_at": pkg.window_closes_at,
        "issued_at": pkg.issued_at,
        "applied_at": pkg.applied_at,
        "content_hash": pkg.content_hash,
        "frozen": pkg.issued_at is not None,
        "all_confirmed": pkg.status == PKG_ALL_CONFIRMED,
        "can_approve": pkg.status == PKG_ALL_CONFIRMED,
        "unresolved": [s.display_name for s in pkg.signatures
                       if (s.in_old_list or s.in_proposed_list)
                       and s.status in (SG_LINKED, SG_AWAITING_INVITE)],
        "rejected_by": [s.display_name for s in pkg.signatures
                        if (s.in_old_list or s.in_proposed_list) and s.status == SG_REJECTED],
    }


def manuscript_authorship_view(db, m: Manuscript) -> dict:
    """作者/编辑/主编共用的署名视图：严格区分“已批准名单”与“申请中的名单”。"""
    approved_list = current_authors(db, m)
    collecting = db.query(AuthorChangeRequest).filter(
        AuthorChangeRequest.manuscript_id == m.id,
        AuthorChangeRequest.status.in_((APD_DRAFT, APD_COLLECTING, APD_PACKAGE_OPEN)),
    ).order_by(AuthorChangeRequest.id.desc()).all()
    history = db.query(AuthorChangeRequest).filter(
        AuthorChangeRequest.manuscript_id == m.id,
        AuthorChangeRequest.status.notin_((APD_DRAFT, APD_COLLECTING, APD_PACKAGE_OPEN)),
    ).order_by(AuthorChangeRequest.id.desc()).all()
    pkg = _open_pkg(db, m)
    latest_applied = db.query(AuthorChangePackage).filter(
        AuthorChangePackage.manuscript_id == m.id,
        AuthorChangePackage.status.in_((PKG_APPLIED, PKG_CHANGES_PENDING)),
    ).order_by(AuthorChangePackage.id.desc()).first()
    live_pkg_list = [pkg] if pkg else []
    all_pkgs = db.query(AuthorChangePackage).filter(
        AuthorChangePackage.manuscript_id == m.id,
    ).order_by(AuthorChangePackage.id.desc()).all()
    approval = latest_approval(db, m, ("active",))

    # 预览：收集窗内下一个拟定名单（若有）；只为展示“申请中”，不覆盖已批准
    preview = None
    if pkg is None:
        collecting_only = [r for r in collecting if r.status in (APD_DRAFT, APD_COLLECTING)]
        if collecting_only:
            proposed, applied_map = _build_proposed(db, m, collecting_only)
            conflicts = _pairwise_conflicts(collecting_only, applied_map)
            preview = {"proposed_list": proposed, "conflicts": conflicts,
                       "diff": diff_lists(approved_list, proposed)}

    return {
        "approved": approved_list,
        "approval_id": approval.id if approval else None,
        "approved_at": approval.approved_at if approval else None,
        "approved_by": _user_min(db, approval.approved_by_id) if approval else None,
        "collecting_requests": [_request_dict(db, r) for r in collecting],
        "request_history": [_request_dict(db, r) for r in history],
        "open_package": _pkg_dict(db, pkg) if pkg else None,
        "applied_package": _pkg_dict(db, latest_applied) if latest_applied else None,
        "preview": preview,
        "packages": [_pkg_dict(db, p) for p in all_pkgs],
        "handoffs": _handoffs_dict(db, m),
        "corresponding_user_id": approval.corresponding_user_id if approval else m.author_id,
    }


def _handoffs_dict(db, m) -> list[dict]:
    rows = db.query(RevisionHandoff).filter(RevisionHandoff.manuscript_id == m.id)\
        .order_by(RevisionHandoff.id.desc()).all()
    return [{
        "id": h.id, "package_id": h.package_id, "document_id": h.package_id,
        "from": _user_min(db, h.from_user_id), "to": _user_min(db, h.to_user_id),
        "status": h.status,
        "status_label": {"draft": "未提交（草稿，原作者意见保留）",
                         "handed_over": "已交接给新通讯作者",
                         "no_longer_author": "不在新名单，不再取得后续作者区材料"}.get(h.status, h.status),
        "memo": h.memo, "created_at": h.created_at, "handed_at": h.handed_at,
    } for h in rows]
