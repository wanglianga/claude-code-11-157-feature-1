"""ORM 模型。

关键不变量在数据库层与服务层双重保证：
- 每轮恰好两个正式席位：(round_id, slot_no) 对“已接受/已提交”任务建部分唯一索引；
- 同一轮同一审稿人只有一条邀约记录（防重复接受形成第三任务）；
- 稿件版本、评审报告均为只增不改的快照；补充意见、准备稿修改另留记录；
- 给编辑的保密栏与可发作者栏是不同列，作者侧序列化器从不读取保密列。
"""
from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(16), nullable=False, index=True)   # author/editor/reviewer/chief
    display_name = Column(String(64), nullable=False)
    institution = Column(String(128), nullable=False, default="")
    title = Column(String(64), default="")
    # 审稿人专业方向（JSON 数组字符串），如 ["信息可视化","图表设计"]
    expertise = Column(Text, default="[]")
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(String(32), nullable=False)


class SessionToken(Base):
    __tablename__ = "sessions"

    token = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(String(32), nullable=False)


class SimState(Base):
    __tablename__ = "sim_state"

    id = Column(Integer, primary_key=True)  # 固定单行 id=1
    current_at = Column(String(32), nullable=False)


class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id = Column(Integer, primary_key=True)
    at = Column(String(32), nullable=False, index=True)
    day_index = Column(Integer, nullable=False, default=1)
    type = Column(String(32), nullable=False)
    title = Column(String(256), nullable=False)
    detail = Column(Text, default="")
    actor_id = Column(Integer, nullable=True)
    actor_name = Column(String(64), default="")
    role = Column(String(16), default="")
    manuscript_id = Column(Integer, nullable=True, index=True)
    round_id = Column(Integer, nullable=True, index=True)


class Manuscript(Base):
    __tablename__ = "manuscripts"

    id = Column(Integer, primary_key=True)
    code = Column(String(32), unique=True, nullable=False, index=True)   # 如 J2026-001
    title = Column(String(256), nullable=False)
    direction = Column(String(128), nullable=False)                     # 研究方向
    abstract = Column(Text, default="")
    # 作者实名与机构（仅编辑/主编可见；绝不进入审稿人或作者对外 DTO 的审稿侧）
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    author_real_name = Column(String(64), nullable=False)
    author_institution = Column(String(128), nullable=False)
    corresponding_email = Column(String(128), default="")

    status = Column(String(32), nullable=False, default="submitted", index=True)
    # 责任编辑（实时权限判断一律以此列为准；换人后旧编辑立即失权）
    responsible_editor_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)

    # 投稿时的匿名正文（匿名补正阶段可修改；首轮开轮时快照为不可变版本）
    current_content = Column(Text, nullable=False, default="")
    figures_json = Column(Text, nullable=False, default="[]")           # 图表清单 JSON
    anonymity_findings = Column(Text, default="")                       # 最近一次匿名检查发现（JSON）
    anonymity_checked_at = Column(String(32), nullable=True)

    withdraw_reason = Column(Text, default="")
    withdrawn_at = Column(String(32), nullable=True)
    created_at = Column(String(32), nullable=False)
    updated_at = Column(String(32), nullable=False)

    versions = relationship("ManuscriptVersion", back_populates="manuscript", order_by="ManuscriptVersion.version_no")
    rounds = relationship("ReviewRound", back_populates="manuscript", order_by="ReviewRound.seq")


class EditorAssignmentLog(Base):
    __tablename__ = "editor_assignment_logs"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    editor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(16), nullable=False)   # assigned / reassigned
    actor_id = Column(Integer, nullable=True)
    note = Column(Text, default="")
    at = Column(String(32), nullable=False)


class RecusalEntry(Base):
    """作者申报的回避表：可关联到具体审稿账号，也可只登记姓名/机构。"""
    __tablename__ = "recusal_entries"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    name = Column(String(64), nullable=False)
    institution = Column(String(128), default="")
    reason = Column(Text, default="")


class ContentEditLog(Base):
    """匿名补正等正文修改留痕（每次保存一份快照）。"""
    __tablename__ = "content_edit_logs"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    actor_id = Column(Integer, nullable=False)
    kind = Column(String(32), nullable=False)     # anonymity_fix / revision
    note = Column(Text, default="")
    content_snapshot = Column(Text, nullable=False)
    at = Column(String(32), nullable=False)


class ManuscriptVersion(Base):
    """不可变正文版本：首轮匿名稿 V1、返修新稿 V2…… 轮次绑定且报告引用此版本。"""
    __tablename__ = "manuscript_versions"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    version_no = Column(Integer, nullable=False)
    label = Column(String(64), nullable=False)
    content = Column(Text, nullable=False)
    figures_json = Column(Text, nullable=False, default="[]")
    change_summary = Column(Text, default="")
    created_by_id = Column(Integer, nullable=False)
    created_at = Column(String(32), nullable=False)

    manuscript = relationship("Manuscript", back_populates="versions")

    __table_args__ = (
        UniqueConstraint("manuscript_id", "version_no", name="uq_version_no"),
    )


class ReviewRound(Base):
    __tablename__ = "review_rounds"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    seq = Column(Integer, nullable=False)                    # 第 1 轮、第 2 轮……
    version_id = Column(Integer, ForeignKey("manuscript_versions.id"), nullable=False)
    status = Column(String(32), nullable=False, default="recruiting")
    anonymity_passed = Column(Boolean, default=False, nullable=False)
    created_at = Column(String(32), nullable=False)
    closed_at = Column(String(32), nullable=True)

    manuscript = relationship("Manuscript", back_populates="rounds")
    assignments = relationship("ReviewAssignment", back_populates="round", order_by="ReviewAssignment.id")
    reports = relationship("ReviewReport", back_populates="round")

    __table_args__ = (
        UniqueConstraint("manuscript_id", "seq", name="uq_round_seq"),
    )


class ReviewAssignment(Base):
    """邀约 + 评审任务合一。状态为 accepted/submitted 的行占据正式席位。"""
    __tablename__ = "review_assignments"

    id = Column(Integer, primary_key=True)
    round_id = Column(Integer, ForeignKey("review_rounds.id"), nullable=False, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    slot_no = Column(Integer, nullable=True)                 # 1 / 2，接受时原子分配
    status = Column(String(24), nullable=False, default="pending", index=True)

    invited_at = Column(String(32), nullable=False)
    deadline_at = Column(String(32), nullable=False)
    responded_at = Column(String(32), nullable=True)
    accepted_at = Column(String(32), nullable=True)
    submitted_at = Column(String(32), nullable=True)
    closed_at = Column(String(32), nullable=True)
    withdraw_by = Column(String(16), default="")            # editor/reviewer/system/author_withdrawal
    reason = Column(Text, default="")
    invitation_note = Column(Text, default="")

    round = relationship("ReviewRound", back_populates="assignments")
    report = relationship("ReviewReport", back_populates="assignment", uselist=False)

    __table_args__ = (
        UniqueConstraint("round_id", "reviewer_id", name="uq_round_reviewer"),
        # 正式席位部分唯一索引：同一轮同一席号至多一个 accepted/submitted 任务
        Index(
            "uq_round_slot",
            "round_id",
            "slot_no",
            unique=True,
            sqlite_where=text("status IN ('accepted','submitted')"),
        ),
    )


class ReviewReport(Base):
    """审稿报告原件：提交后不覆写。保密列与可发列物理分离。"""
    __tablename__ = "review_reports"

    id = Column(Integer, primary_key=True)
    assignment_id = Column(Integer, ForeignKey("review_assignments.id"), nullable=False, unique=True)
    round_id = Column(Integer, ForeignKey("review_rounds.id"), nullable=False, index=True)
    version_id = Column(Integer, ForeignKey("manuscript_versions.id"), nullable=False)  # 对原稿的引用
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    kind = Column(String(16), nullable=False, default="original")  # original / late（退出后晚交）
    formal = Column(Boolean, nullable=False, default=True)          # 是否计入本轮两份有效报告
    # —— 保密栏：仅责任编辑/主编可见，任何作者接口都不得序列化 ——
    confidential_note = Column(Text, default="")
    reviewer_recommendation = Column(String(24), default="")       # 审稿人个人倾向（编辑参考，不自动定案）
    editor_review_note = Column(Text, default="")                  # 编辑审看备注（保密）
    # —— 可发作者栏：经编辑审看开放后，作者可见 ——
    public_summary = Column(Text, default="")

    release_state = Column(String(16), nullable=False, default="unreleased", index=True)
    released_at = Column(String(32), nullable=True)

    invalidated_reason = Column(Text, default="")
    invalidated_at = Column(String(32), nullable=True)
    late_attribution = Column(Text, default="")                    # 晚交归属说明

    submitted_at = Column(String(32), nullable=False)

    assignment = relationship("ReviewAssignment", back_populates="report")
    round = relationship("ReviewRound", back_populates="reports")
    points = relationship("ReviewPoint", back_populates="report", order_by="ReviewPoint.sort_order")
    supplements = relationship("ReportSupplement", back_populates="report", order_by="ReportSupplement.id")


class ReviewPoint(Base):
    """报告中的逐条意见（稳定编号，供作者逐条回应）。"""
    __tablename__ = "review_points"

    id = Column(Integer, primary_key=True)
    report_id = Column(Integer, ForeignKey("review_reports.id"), nullable=False, index=True)
    code = Column(String(16), nullable=False)          # P1 / P2 ...
    content = Column(Text, nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)

    report = relationship("ReviewReport", back_populates="points")


class ReportSupplement(Base):
    """补充意见：另留记录，不覆写原报告；同样分保密/可发两栏并单独审看发放。"""
    __tablename__ = "report_supplements"

    id = Column(Integer, primary_key=True)
    report_id = Column(Integer, ForeignKey("review_reports.id"), nullable=False, index=True)
    public_text = Column(Text, default="")
    confidential_note = Column(Text, default="")
    release_state = Column(String(16), nullable=False, default="unreleased")
    released_at = Column(String(32), nullable=True)
    created_at = Column(String(32), nullable=False)

    report = relationship("ReviewReport", back_populates="supplements")


class EditorRecommendation(Base):
    """责任编辑在两份有效报告齐备后提出的接收/返修/拒稿建议（主编确认前不发决定）。"""
    __tablename__ = "editor_recommendations"

    id = Column(Integer, primary_key=True)
    round_id = Column(Integer, ForeignKey("review_rounds.id"), nullable=False, unique=True)
    editor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    recommendation = Column(String(24), nullable=False)   # accept/revise/reject（revise 对应返修）
    rationale = Column(Text, default="")
    created_at = Column(String(32), nullable=False)
    updated_at = Column(String(32), nullable=False)


class Decision(Base):
    """主编确认后发出的正式决定；不按意见票数自动生成。"""
    __tablename__ = "decisions"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    round_id = Column(Integer, ForeignKey("review_rounds.id"), nullable=False, unique=True)
    chief_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    decision = Column(String(24), nullable=False)
    letter = Column(Text, nullable=False, default="")     # 给作者的决定信（公开）
    issued_at = Column(String(32), nullable=False)

    chief_requirements = relationship("ChiefRequirement", order_by="ChiefRequirement.sort_order")


class ChiefRequirement(Base):
    """主编最终要求条目（返修时作者必须逐条回应）。"""
    __tablename__ = "chief_requirements"

    id = Column(Integer, primary_key=True)
    decision_id = Column(Integer, ForeignKey("decisions.id"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    sort_order = Column(Integer, default=0)


class RevisionPackage(Base):
    """正式返修包：基于某轮决定生成；含逐条要求快照与回复；提交后生成新版本与新轮。"""
    __tablename__ = "revision_packages"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    source_round_id = Column(Integer, ForeignKey("review_rounds.id"), nullable=False)
    decision_id = Column(Integer, ForeignKey("decisions.id"), nullable=False)
    status = Column(String(16), nullable=False, default="draft")  # draft / submitted
    created_at = Column(String(32), nullable=False)
    submitted_at = Column(String(32), nullable=True)
    new_version_id = Column(Integer, ForeignKey("manuscript_versions.id"), nullable=True)
    new_round_id = Column(Integer, ForeignKey("review_rounds.id"), nullable=True)
    change_summary = Column(Text, default="")

    requirements = relationship("RevisionRequirement", back_populates="package", order_by="RevisionRequirement.sort_order")
    responses = relationship("PointResponse", back_populates="package", order_by="PointResponse.id")


class RevisionRequirement(Base):
    """返修必须回应的条目快照：首轮每条公开意见 + 主编最终要求。"""
    __tablename__ = "revision_requirements"

    id = Column(Integer, primary_key=True)
    package_id = Column(Integer, ForeignKey("revision_packages.id"), nullable=False, index=True)
    source_type = Column(String(16), nullable=False)      # point / chief
    source_ref = Column(String(96), nullable=False)      # report:{id}:point:{id} / chief:{id}
    label = Column(String(128), nullable=False)           # 如“审稿人 A · 意见 P1”（匿名标签）
    content = Column(Text, nullable=False)
    report_id = Column(Integer, nullable=True)
    point_id = Column(Integer, nullable=True)
    chief_requirement_id = Column(Integer, nullable=True)
    sort_order = Column(Integer, default=0)

    package = relationship("RevisionPackage", back_populates="requirements")


class PointResponse(Base):
    """作者对单条要求的逐点回复；未补齐可保存草稿，不可提交。"""
    __tablename__ = "point_responses"

    id = Column(Integer, primary_key=True)
    package_id = Column(Integer, ForeignKey("revision_packages.id"), nullable=False, index=True)
    requirement_id = Column(Integer, ForeignKey("revision_requirements.id"), nullable=False, index=True)
    reply = Column(Text, default="")
    resolution = Column(String(16), nullable=False, default="draft")  # changed / not_adopted / draft
    change_location = Column(Text, default="")            # 已改位置（resolution=changed 时必填）
    updated_at = Column(String(32), nullable=False)

    package = relationship("RevisionPackage", back_populates="responses")

    __table_args__ = (
        UniqueConstraint("package_id", "requirement_id", name="uq_response_req"),
    )


class PrepDraft(Base):
    """作者准备稿（试改/整理答复）：任何意见开放后即可保存，但永远不能作为正式提交。"""
    __tablename__ = "prep_drafts"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(256), nullable=False, default="准备稿")
    body = Column(Text, nullable=False, default="")
    linked_refs = Column(Text, default="[]")             # 关联意见条目 ref 列表 JSON
    created_at = Column(String(32), nullable=False)
    updated_at = Column(String(32), nullable=False)

    versions = relationship("PrepDraftVersion", back_populates="draft", order_by="PrepDraftVersion.id")


class PrepDraftVersion(Base):
    """准备稿每次保存的不可变快照，用于展示“第3日试改”等改动轨迹。"""
    __tablename__ = "prep_draft_versions"

    id = Column(Integer, primary_key=True)
    draft_id = Column(Integer, ForeignKey("prep_drafts.id"), nullable=False, index=True)
    body = Column(Text, nullable=False)
    note = Column(Text, default="")
    at = Column(String(32), nullable=False)

    draft = relationship("PrepDraft", back_populates="versions")


# ---------------------------------------------------------------- 署名变更（成包协议）

class AuthorChangeRequest(Base):
    """署名变更申请：每一项请求独立留档（来源、类型、说明、拒绝理由、生效去向）。

    请求可以单独发起，也可以被收集窗合并进确认包；无论是否合并，
    本表这一行都由发起人拥有，编辑另行决定接受/驳回。
    """
    __tablename__ = "author_change_requests"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    requested_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    kind = Column(String(24), nullable=False, index=True)     # add_author / remove_author / reorder / change_corresponding / affiliation_fix
    note = Column(Text, default="")                           # 申请人说明
    reason = Column(Text, default="")                         # 增删作者原因、排序/通讯责任变更的说明

    # 申请目标（按类型取用，结构化保存以便逐项生效）
    target_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)   # add_author 拟新增账号（可为空，走邀请）
    target_name = Column(String(64), default="")
    target_affiliation = Column(String(128), default="")
    target_role = Column(String(24), default="")              # corresponding / coauthor
    order_json = Column(Text, default="[]")                   # reorder：有序姓名列表
    from_order_json = Column(Text, default="[]")              # 变更前有序名单（快照）
    add_role = Column(String(24), default="")                 # add_author 拟授予角色
    add_contribution = Column(Text, default="")               # 贡献说明
    add_corresponding_duty = Column(Text, default="")         # 通讯责任（若新增为通讯作者）
    target_old_affiliation = Column(String(128), default="")  # 机构更正：原机构
    target_new_affiliation = Column(String(128), default="")  # 机构更正：新机构
    remove_reason = Column(Text, default="")                  # 删除作者原因
    supporting = Column(Text, default="")                     # 证明资料（本地虚构文本）
    evidence_note = Column(Text, default="")                  # 编辑核查记录

    status = Column(String(24), nullable=False, default="draft", index=True)
    package_id = Column(Integer, ForeignKey("author_change_packages.id"), nullable=True, index=True)
    decision_reason = Column(Text, default="")                # 编辑驳回/批准说明
    applied_to_approval_id = Column(Integer, nullable=True)   # 生效去向：写入的 approved 快照 id
    superseded_by_request_id = Column(Integer, nullable=True) # 被申请人撤回，由后续请求取代
    created_at = Column(String(32), nullable=False)
    updated_at = Column(String(32), nullable=False)


class AuthorChangePackage(Base):
    """确认包：一份完整、有序的拟定名单，以及确认发起时刻的基线名单。

    - approved_json 为发起时已批准的名单快照（确认只针对该基线 + 拟定名单）；
    - 全员确认后由编辑核查批准，写入 AuthorApproval 正式生效；
    - 包一旦发出，approve_json 与 signature 范围冻结：新请求另起确认包，不偷偷拼入。
    """
    __tablename__ = "author_change_packages"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    seq = Column(Integer, nullable=False)                     # 第几个确认包（同一稿件内递增）
    status = Column(String(24), nullable=False, default="draft", index=True)
    stage = Column(String(16), nullable=False, default="application")  # application / approval / effective
    channel = Column(String(24), nullable=False, default="consolidated")  # consolidated（收集窗合并）

    approved_json = Column(Text, nullable=False, default="[]")   # 发起时已批准的名单基线
    proposed_json = Column(Text, nullable=False, default="[]")   # 拟定的有序名单（唯一目标）
    signatures_json = Column(Text, default="[]")                 # 签名时须确认的自然人快照（冻结）
    changes_json = Column(Text, default="[]")                    # 本包涉及变更请求 id 列表（来源可溯）
    contribution_json = Column(Text, default="[]")               # 各人贡献说明
    corresponding_duty_json = Column(Text, default="{}")         # 通讯责任说明

    window_opened_at = Column(String(32), nullable=True)         # 收集窗开启
    window_closes_at = Column(String(32), nullable=True)         # 收集窗关闭
    issued_at = Column(String(32), nullable=True)                # 确认包正式发出
    applied_at = Column(String(32), nullable=True)               # 编辑批准生效
    approved_by_id = Column(Integer, nullable=True)              # 批准编辑
    content_hash = Column(String(64), default="")                # 冻结内容指纹（防止悄悄改内容）
    note = Column(Text, default="")
    created_at = Column(String(32), nullable=False)
    updated_at = Column(String(32), nullable=False)

    signatures = relationship("AuthorPackageSignature", back_populates="package",
                              order_by="AuthorPackageSignature.id")


class AuthorPackageSignature(Base):
    """确认包内每个自然人的确认状态。同一自然人多个账号只算一人（person_key）。"""
    __tablename__ = "author_package_signatures"

    id = Column(Integer, primary_key=True)
    package_id = Column(Integer, ForeignKey("author_change_packages.id"), nullable=False, index=True)
    person_key = Column(String(80), nullable=False, index=True)   # 规范化自然人键
    display_name = Column(String(64), nullable=False)
    affiliation = Column(String(128), default="")
    role = Column(String(24), default="")                    # corresponding / coauthor
    in_old_list = Column(Boolean, default=False, nullable=False)
    in_proposed_list = Column(Boolean, default=False, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # 绑定到的本地账号
    status = Column(String(24), nullable=False, default="linked", index=True)
    reason = Column(Text, default="")                        # 拒绝理由 / 离开作者团队等
    responded_at = Column(String(32), nullable=True)

    package = relationship("AuthorChangePackage", back_populates="signatures")

    __table_args__ = (
        UniqueConstraint("package_id", "person_key", name="uq_pkg_person"),
    )


class AuthorApproval(Base):
    """正式生效的作者署名快照：只增不改。页面用来区分“申请中的名单”与“已经批准的名单”。"""
    __tablename__ = "author_approvals"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    package_id = Column(Integer, ForeignKey("author_change_packages.id"), nullable=True)  # 基线快照可为空
    authors_json = Column(Text, nullable=False, default="[]")    # 有序名单（含机构/角色/贡献）
    corresponding_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(String(24), nullable=False, default="active", index=True)  # active / superseded / lapsed
    approved_by_id = Column(Integer, nullable=True)
    approved_at = Column(String(32), nullable=False)


class RevisionHandoff(Base):
    """未提交返修回复的交接单：通讯作者变更生效时，把草稿交接到新负责人；
    原作者本人在旧包上的历史意见保留（不修改其历史数据）。"""
    __tablename__ = "revision_handoffs"

    id = Column(Integer, primary_key=True)
    manuscript_id = Column(Integer, ForeignKey("manuscripts.id"), nullable=False, index=True)
    package_id = Column(Integer, ForeignKey("revision_packages.id"), nullable=False, index=True)
    from_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    to_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(String(24), nullable=False, default="draft", index=True)
    memo = Column(Text, default="")
    created_at = Column(String(32), nullable=False)
    handed_at = Column(String(32), nullable=True)
