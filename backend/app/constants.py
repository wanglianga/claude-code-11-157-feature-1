"""全局常量：角色、稿件/轮次/邀约/报告状态机。

本平台为本地虚构演示系统：所有时间均由“可推进模拟时钟”产生，
所有账号、机构、正文、图表均为虚构数据，不连接任何外部邮箱或论文数据库。
"""

ROLE_AUTHOR = "author"
ROLE_EDITOR = "editor"
ROLE_REVIEWER = "reviewer"
ROLE_CHIEF = "chief"

ROLE_LABELS = {
    ROLE_AUTHOR: "通讯作者",
    ROLE_EDITOR: "责任编辑",
    ROLE_REVIEWER: "审稿人",
    ROLE_CHIEF: "主编",
}

# ---- 稿件状态 ----
MS_SUBMITTED = "submitted"              # 已投稿，等待责任编辑匿名检查
MS_ANONYMITY_FIX = "anonymity_fix"       # 匿名材料被退回，作者补正
MS_REVIEWING = "reviewing"               # 评审轮进行中（邀稿/审稿/齐备/已建议）
MS_REVISION = "revision_requested"      # 主编已作返修决定，作者处理正式返修
MS_ACCEPTED = "accepted"                 # 主编确认录用
MS_REJECTED = "rejected"                 # 主编确认拒稿
MS_WITHDRAWN = "withdrawn"               # 作者撤稿

MS_STATUS_LABELS = {
    MS_SUBMITTED: "待匿名检查",
    MS_ANONYMITY_FIX: "匿名补正中",
    MS_REVIEWING: "评审中",
    MS_REVISION: "返修中",
    MS_ACCEPTED: "已录用",
    MS_REJECTED: "已拒稿",
    MS_WITHDRAWN: "已撤稿",
}

# ---- 评审轮状态 ----
RND_ANON_CHECK = "anonymity_check"       # 新稿匿名检查（新一轮）
RND_RECRUITING = "recruiting"            # 候选核准 / 发邀请 / 补空席
RND_REVIEWING = "reviewing"              # 已有审稿人接受
RND_REPORTS_READY = "reports_ready"      # 两份有效报告齐备
RND_RECOMMENDED = "recommended"          # 责任编辑已提出建议
RND_DECIDED = "decided"                  # 主编已确认决定
RND_CLOSED_WITHDRAWN = "closed_withdrawn"

RND_STATUS_LABELS = {
    RND_ANON_CHECK: "匿名检查",
    RND_RECRUITING: "组轮邀稿",
    RND_REVIEWING: "审稿中",
    RND_REPORTS_READY: "报告齐备",
    RND_RECOMMENDED: "编辑已建议",
    RND_DECIDED: "决定已发",
    RND_CLOSED_WITHDRAWN: "撤稿关闭",
}

# ---- 邀约 / 评审任务状态 ----
ASG_PENDING = "pending"          # 待回复
ASG_ACCEPTED = "accepted"        # 已接受（正式席位任务，未交报告）
ASG_SUBMITTED = "submitted"      # 已接受且已提交正式报告
ASG_REJECTED = "rejected"        # 审稿人拒绝
ASG_TIMEOUT = "timed_out"        # 超时未回复
ASG_WITHDRAWN = "withdrawn"      # 撤回（编辑撤邀约 / 审稿人接受后退出 / 撤稿关闭 / 报告失效）
ASG_CLOSED_FULL = "closed_full"  # 争最后一席落败，席位已满自动关闭

ASG_STATUS_LABELS = {
    ASG_PENDING: "待回复",
    ASG_ACCEPTED: "已接受",
    ASG_SUBMITTED: "已提交报告",
    ASG_REJECTED: "已拒绝",
    ASG_TIMEOUT: "已超时",
    ASG_WITHDRAWN: "已撤回/退出",
    ASG_CLOSED_FULL: "席位已满关闭",
}

# 占据正式席位的状态（每轮至多 2 个）
FORMAL_ASG_STATUSES = (ASG_ACCEPTED, ASG_SUBMITTED)

# ---- 报告发放状态（本系统只采用“逐份审看后单独开放”一种协议）----
REL_UNRELEASED = "unreleased"   # 审稿人已交，责任编辑尚未审看开放
REL_RELEASED = "released"       # 经编辑审看，已单独开放给作者

# ---- 主编决定 ----
DEC_ACCEPT = "accept"
DEC_MINOR = "minor_revise"
DEC_MAJOR = "major_revise"
DEC_REJECT = "reject"

DECISION_LABELS = {
    DEC_ACCEPT: "接收",
    DEC_MINOR: "小修后接收",
    DEC_MAJOR: "大修后再审",
    DEC_REJECT: "拒稿",
}

# 回复逐条处理方式
RES_CHANGED = "changed"                # 已按意见修改（须填位置）
RES_NOT_ADOPTED = "not_adopted"       # 未采纳（须说明理由）
RES_DRAFT = "draft"                   # 草稿/未完成

# 模拟时钟起点：虚构故事第 1 日 09:00（2026-03-02 周一）
SIM_BASE_ISO = "2026-03-02T09:00:00"

# 邀请回复时限（模拟天）
INVITATION_DEADLINE_DAYS = 5

# ---------------------------------------------------------------- 署名变更
# 确认包组织办法：本系统只采用一种“成包协议”——
# 首次发起确认前设一个最长两日（48 小时）的收集窗，窗口内兼容请求合并进同一确认包，
# 包内全体相关人一次性确认整份名单；参与合并的请求各自保留来源、拒绝理由与生效去向。
AUTH_COLLECTION_WINDOW_HOURS = 48
AUTH_BUNDLE_CAP = 5

# 请求类型
CHG_ADD = "add_author"
CHG_REMOVE = "remove_author"
CHG_REORDER = "reorder"
CHG_CORRESPONDING = "change_corresponding"
CHG_AFFILIATION = "affiliation_fix"
CHG_TYPE_LABELS = {
    CHG_ADD: "增加作者",
    CHG_REMOVE: "删除作者",
    CHG_REORDER: "调整署序",
    CHG_CORRESPONDING: "更换通讯作者",
    CHG_AFFILIATION: "机构更正",
}

# 申请状态
APD_DRAFT = "draft"
APD_COLLECTING = "collecting"        # 已提交，落在收集窗内，等待并入确认包
APD_PACKAGE_OPEN = "package_open"    # 已并入/已发起确认包，等待全员确认
APD_APPLIED = "applied"              # 已随确认包正式生效
APD_CANCELLED = "cancelled"          # 申请人放弃
APD_REJECTED = "rejected"            # 编辑驳回
APD_WITHDRAWN = "withdrawn"          # 申请人撤回
APD_STATUS_LABELS = {
    APD_DRAFT: "草稿",
    APD_COLLECTING: "收集中（等待合并入确认包）",
    APD_PACKAGE_OPEN: "已并入确认包（待全员确认）",
    APD_APPLIED: "已生效",
    APD_CANCELLED: "已放弃",
    APD_REJECTED: "已驳回",
    APD_WITHDRAWN: "已撤回",
}

# 确认包状态（stage 指定当前所处阶段，供页面区分“申请中”与“已批准”）
PKG_STAGE_APPLICATION = "application"   # 申请中（草稿/收集/待确认）
PKG_STAGE_APPROVAL = "approval"         # 待批准（全员已同意，待编辑核查与批准）
PKG_STAGE_EFFECTIVE = "effective"       # 已批准生效

PKG_DRAFT = "draft"
PKG_AWAITING = "awaiting_signatures"    # 已发确认，等待全部相关人
PKG_ALL_CONFIRMED = "all_confirmed"     # 全员同意，待编辑检查批准
PKG_CHANGES_PENDING = "changes_pending" # 生效后又收到新请求（申请中）
PKG_APPLIED = "applied"                 # 已批准生效
PKG_SUPERSEDED = "superseded"           # 被后续确认包正式取代（历史，附件仍可引用）
PKG_CANCELLED = "cancelled"
PKG_REJECTED = "rejected"
PKG_WITHDRAWN = "withdrawn"
PKG_LAPSED = "lapsed"                   # 曾批准，后被后案撤回（历史）

PKG_STATUS_LABELS = {
    PKG_DRAFT: "草稿",
    PKG_AWAITING: "待全员确认",
    PKG_ALL_CONFIRMED: "全员已同意 · 待编辑核查批准",
    PKG_CHANGES_PENDING: "已生效 · 有新的变更请求办理中",
    PKG_APPLIED: "已批准生效（当前名单）",
    PKG_SUPERSEDED: "已被后续核对取代（历史名单）",
    PKG_CANCELLED: "已放弃",
    PKG_REJECTED: "已驳回/未获全员同意，未生效",
    PKG_WITHDRAWN: "已撤回，未生效",
    PKG_LAPSED: "曾生效，后因撤回不再有效",
}


def pkg_stage(status: str) -> str:
    if status in (PKG_DRAFT, PKG_AWAITING, PKG_CHANGES_PENDING):
        return PKG_STAGE_APPLICATION
    if status in (PKG_ALL_CONFIRMED,):
        return PKG_STAGE_APPROVAL
    if status in (PKG_APPLIED, PKG_SUPERSEDED, PKG_LAPSED):
        return PKG_STAGE_EFFECTIVE
    return PKG_STAGE_APPLICATION


# 确认包内各自然人状态
SG_LINKED = "linked"                 # 已与本地账号绑定，等待确认
SG_CONFIRMED = "confirmed"
SG_REJECTED = "rejected"
SG_AWAITING_INVITE = "awaiting_invite"  # 尚未通过身份邀请绑定账号
SG_REPLACED = "replaced"             # 已发出包后被新一轮拟名单排除，须重新确认
SG_LEFT = "left"                     # 离开作者团队
SG_STATUS_LABELS = {
    SG_LINKED: "待确认（已绑定账号）",
    SG_CONFIRMED: "已确认",
    SG_REJECTED: "已拒绝",
    SG_AWAITING_INVITE: "待身份邀请绑定账号",
    SG_REPLACED: "已不在本轮拟名单（须重新确认才可恢复）",
    SG_LEFT: "已离开作者团队",
}

# 正式作者身份快照（approved authorship）
ROLE_CORRESPONDING = "corresponding"
ROLE_COAUTHOR = "coauthor"

# 返修办理交接单状态
HO_DRAFT = "draft"
HO_HANDED_OVER = "handed_over"
HO_NO_LONGER_AUTHOR = "no_longer_author"
HO_STATUS_LABELS = {
    HO_DRAFT: "未提交（草稿，原作者意见保留）",
    HO_HANDED_OVER: "已交接给新通讯作者",
    HO_NO_LONGER_AUTHOR: "不在新名单，不再取得后续作者区材料",
}
