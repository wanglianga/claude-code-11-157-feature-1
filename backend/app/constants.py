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
