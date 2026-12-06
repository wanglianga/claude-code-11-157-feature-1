"""黄金样例剧本：用真实 HTTP 操作走完
匿名补正 → 拒绝补人 → 第2日首份分歧意见逐份开放 → 第3日准备稿试改 →
第5日第二份意见与主编同日裁决（保留两图）→ 正式逐点回复与返修 → 新轮两份报告 → 主编接收。

被 scripts/walkthrough.py 与 pytest 共同复用；所有断言失败都会抛出 AssertionError。
"""
from app.seed import CLEAN_CONTENT, FIGURES, FIGURES_V2, DEMO_PASSWORD

SECRET_WANG = "SECRET_WANG_CONFIDENTIAL_9X2K"
SECRET_LI = "SECRET_LI_CONFIDENTIAL_Q7M4"
SECRET_R2 = "SECRET_R2_CONFIDENTIAL_R2_55AA"

WANG_REPORT = {
    "confidential_note": (
        f"【给编辑的保密意见 {SECRET_WANG}】选题有发表潜力；图1/图2合并属于版面优化建议，"
        "并非硬性缺陷。我个人倾向大修，但是否合并应由编辑与主编结合另一审稿人意见裁决。"
    ),
    "reviewer_recommendation": "major_revise",
    "public_summary": (
        "本文选题切合信息可视化与学术传播的交叉领域，研究问题明确，样本与编码流程描述较完整。"
        "图表设计层面存在明显的整合空间，建议在返修中重点处理以下条目。"
    ),
    "points": [
        {"code": "P1", "content": (
            "建议将图1（概念框架）与图2（数据处理与标注流程）合并为一幅组合图："
            "两图均以流程箭头串联相近环节，并列展示造成重复阅读与版面浪费；"
            "合并后可用左右泳道区分“理论框架”与“实证流程”。"
        )},
        {"code": "P2", "content": (
            "表1仅给出图表类型分布，建议补充各类图表在理解绩效实验中的平均正确率与反应时，"
            "使“证据功能影响可读性”的结论更有支撑。"
        )},
        {"code": "P3", "content": (
            "参考文献中图表规范与可视化评估类文献偏少，建议补充近三年相关研究并在正文引用。"
        )},
    ],
}

LI_REPORT = {
    "confidential_note": (
        f"【给编辑的保密意见 {SECRET_LI}】两位审稿人在图1/图2是否合并上存在直接分歧；"
        "我坚持保留两图。请编辑在决定信中明确裁决，并要求作者逐条回应，"
        "避免作者只采纳对自己有利的一条。"
    ),
    "reviewer_recommendation": "minor_revise",
    "public_summary": (
        "论文对图表证据功能的界定清晰，混合方法设计可信，编码与实验流程可复核。"
        "关于图1与图2的关系，我认为二者承担不同论证职能，不应合并，具体如下。"
    ),
    "points": [
        {"code": "P1", "content": (
            "图1是概念框架（回答“为什么图表影响证据采信”），图2是可复现的数据流程"
            "（回答“样本如何被处理与标注”），二者抽象层级不同，并排存在恰可形成"
            "“理论—方法”对照；若合并会模糊概念模型与操作流程的边界。"
            "建议保留两图，并在正文第3节增加交叉引用与一句分工说明。"
        )},
        {"code": "P2", "content": (
            "图2中双人标注一致性仅报告了总体 Kappa 值，建议分图表类型报告一致性，"
            "并说明分歧仲裁规则。"
        )},
        {"code": "P3", "content": (
            "表1的 n=120 与正文样本量一致，建议在表注中注明抽样时间范围，便于复核。"
        )},
    ],
}

R2_WANG_REPORT = {
    "confidential_note": f"第2轮保密复核 {SECRET_R2}：返修稿质量满足要求。",
    "reviewer_recommendation": "accept",
    "public_summary": "返修稿已对首轮意见逐条回应，图1与图2保留且分工说明清晰，新增表2与分类型一致性数据，问题已解决。",
    "points": [
        {"code": "P1", "content": "同意保留图1、图2的裁决与正文交叉引用处理，两图对照关系更加清楚。"},
        {"code": "P2", "content": "新增表2的理解绩效数据与正文叙述一致，参考文献补充到位。"},
    ],
}

R2_LI_REPORT = {
    "confidential_note": f"第2轮保密复核 {SECRET_R2}：分歧已按主编裁决妥善处理。",
    "reviewer_recommendation": "accept",
    "public_summary": "作者完整回应了全部条目，合并建议未被采纳但给出了与主编裁决一致的理由；标注一致性与表注均已补充。",
    "points": [
        {"code": "P1", "content": "第3节关于两图职能分工的说明准确，建议维持。"},
        {"code": "P2", "content": "分类型 Kappa 与仲裁规则满足可复核要求。"},
    ],
}

DECISION_LETTER_R1 = (
    "林知远老师：\n\n您的稿件《科研论文中图表的证据功能与可读性评估》已经完成第一轮双匿名评审。"
    "两份报告在“图1与图2是否合并”上存在分歧：审稿人A第2日建议合并两图以节省版面；"
    "审稿人B第5日指出两图分别承担概念框架与数据流程职能，主张保留作对照。\n\n"
    "主编周明衡经审看两份报告与责任编辑的分歧说明，于当日决定：**保留图1与图2**，"
    "不采纳合并建议。理由是两图处于不同抽象层级，合并将模糊“理论机制—实证流程”的论证分工，"
    "且稿件第3节已有条件通过交叉引用强化二者联系。您第3日准备稿中的合并试改属于未定方向的"
    "提前试改，正式返修稿不得保留该合并结果，请在逐条回复中说明回退或解释保留理由。\n\n"
    "请按下列最终要求与两份报告的全部条目逐条回应（标记已改位置或说明未采纳理由），"
    "形成新稿后提交，系统将开启新一轮评审。\n\n《图情学报》主编 周明衡"
)

CHIEF_REQS_R1 = [
    "明确保留图1与图2作为“概念框架—数据流程”对照，不得合并；在正文第3.1、3.2节补充两图分工说明与交叉引用。",
    "对审稿人A第2日提出的合并建议逐条回应：若不采纳须说明理由；确认第3日准备稿中的合并试改未进入正式新稿。",
    "分图表类型补充双人标注一致性（Kappa）并说明分歧仲裁规则（回应审稿人B意见P2）。",
    "在表1表注注明抽样时间范围（回应审稿人B意见P3）；并补充理解绩效的分类型数据（回应审稿人A意见P2）。",
]

MERGE_REPLY = (
    "未采纳合并建议。审稿人A的合并出发点是减少流程箭头的重复，但审稿人B指出图1为概念框架、"
    "图2为数据流程，抽象层级与读者任务不同；主编已于决定信中裁决保留两图作对照。"
    "我在第3日准备稿中曾按首份意见试做合并草图，现正式返修已撤回该试改：V2 仍保留图1、图2，"
    "并在第3节补充分工说明与交叉引用。"
)


class Flow:
    def __init__(self, client, log=print):
        self.c = client
        self.log = log
        self.tokens: dict[str, str] = {}
        self.users: dict[str, dict] = {}
        self.checks: list[dict] = []

    def check(self, name: str, cond: bool, detail: str = ""):
        self.checks.append({"name": name, "ok": bool(cond), "detail": detail})
        self.log(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
        if not cond:
            raise AssertionError(f"样例检查失败：{name} {detail}")

    def login(self, username: str):
        r = self.c.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD})
        assert r.status_code == 200, f"login {username}: {r.status_code} {r.text}"
        data = r.json()
        self.tokens[username] = data["token"]
        self.users[username] = data["user"]
        return data["user"]

    def call(self, method: str, path: str, who: str | None = None, json=None, expect: int | None = 200):
        headers = {"Authorization": f"Bearer {self.tokens[who]}"} if who else {}
        r = self.c.request(method, path, json=json, headers=headers)
        if expect is not None and r.status_code != expect:
            raise AssertionError(f"{method} {path} as {who}: 期望 {expect}，实际 {r.status_code}: {r.text[:600]}")
        return r

    def adv(self, to: str | None = None, days: int = 0):
        body = {"to": to} if to else {"days": days}
        r = self.call("POST", "/api/demo/clock/advance", who="chief_zhou", json=body)
        return r.json()

    def assignments(self, who: str, round_id: int | None = None):
        data = self.call("GET", "/api/reviewer/assignments", who=who).json()["assignments"]
        if round_id is not None:
            data = [a for a in data if a["round_id"] == round_id]
        return data

    def editor_detail(self, mid: int = 1):
        return self.call("GET", f"/api/editor/manuscripts/{mid}", who="editor_chen").json()

    def author_detail(self, mid: int = 1):
        return self.call("GET", f"/api/author/manuscripts/{mid}", who="linzy").json()


def run_golden_flow(client, log=print) -> Flow:
    f = Flow(client, log)
    log("=" * 78)
    log("学术期刊平台 · 黄金样例剧本（逐份发放协议）")
    log("=" * 78)

    # ---- 登录全部角色 ----
    log("\n[0] 本地虚构账号登录")
    for u in ["linzy", "editor_chen", "editor_gu", "chief_zhou", "rev_wang", "rev_li", "rev_zhao"]:
        f.login(u)
    clock0 = f.call("GET", "/api/demo/clock", who="linzy").json()
    f.check("模拟日历起点为第1日", clock0["day_index"] == 1, clock0["display"])

    # ---- 第1日：匿名检查发现身份残留 → 退回补正 ----
    log("\n[第1日 09:xx] 责任编辑陈砚秋检查匿名材料")
    scan = f.call("GET", "/api/editor/manuscripts/1/anonymity-scan", who="editor_chen").json()
    f.check("初始稿检出身份夹带", not scan["clean"] and len(scan["findings"]) >= 3,
            f"{len(scan['findings'])} 处：{[x['match'] for x in scan['findings'][:6]]}")
    f.call("POST", "/api/editor/manuscripts/1/anonymity-review", who="editor_chen",
           json={"decision": "return", "comment": "正文残留作者信息、邮箱与电话，请删除后重新提交"})
    d = f.editor_detail()
    f.check("稿件进入匿名补正状态", d["status"] == "anonymity_fix", d["status_label"])

    f.adv(to="2026-03-02T14:00:00")
    log("[第1日 14:00] 作者林知远完成匿名补正并重新提交")
    f.call("POST", "/api/author/manuscripts/1/anonymity-fix", who="linzy",
           json={"content": CLEAN_CONTENT, "figures": FIGURES,
                 "note": "已删除“作者信息”残留段（实名/机构/邮箱/电话/基金致谢）"})
    scan2 = f.call("GET", "/api/editor/manuscripts/1/anonymity-scan", who="editor_chen").json()
    f.check("补正后匿名扫描干净", scan2["clean"], f"{len(scan2['findings'])} 处残留")
    rv = f.call("POST", "/api/editor/manuscripts/1/anonymity-review", who="editor_chen",
                json={"decision": "pass", "comment": "匿名材料合格，启动第1轮"}).json()
    r1_id, v1_id = rv["round_id"], rv["version_id"]
    d = f.editor_detail()
    f.check("通过后创建第1轮并锁定 V1 不可变匿名稿",
            d["status"] == "reviewing" and len(d["rounds"]) == 1 and d["rounds"][0]["version"]["id"] == v1_id,
            f"round={r1_id} version={v1_id}")

    # ---- 候选核准：资格 + 回避表 ----
    log("\n[第1日 14:30] 编辑按专业资格与作者回避表核准候选")
    cands = f.call("GET", "/api/editor/manuscripts/1/candidates", who="editor_chen").json()["candidates"]
    by_name = {c["reviewer"]["display_name"]: c for c in cands}
    f.check("王佩珊资格匹配且未回避", by_name["王佩珊"]["qualified"] and not by_name["王佩珊"]["recused"])
    f.check("李敬之资格匹配且未回避", by_name["李敬之"]["qualified"] and not by_name["李敬之"]["recused"])
    f.check("赵启铭资格匹配且未回避", by_name["赵启铭"]["qualified"] and not by_name["赵启铭"]["recused"])
    f.check("孙岚命中作者回避表", by_name["孙岚"]["recused"], by_name["孙岚"]["recusal_reason"][:30])
    f.check("何静姝命中作者回避表", by_name["何静姝"]["recused"], by_name["何静姝"]["recusal_reason"][:30])
    r_sun = f.call("POST", f"/api/editor/rounds/{r1_id}/invitations", who="editor_chen",
                   json={"reviewer_id": by_name["孙岚"]["reviewer"]["id"]}, expect=403)
    f.check("邀请回避审稿人被服务端拒绝", "回避" in r_sun.json()["detail"], r_sun.json()["detail"][:40])

    # ---- 发邀请：王佩珊、赵启铭 ----
    wang_uid = f.users["rev_wang"]["id"]; li_uid = f.users["rev_li"]["id"]; zhao_uid = f.users["rev_zhao"]["id"]
    f.call("POST", f"/api/editor/rounds/{r1_id}/invitations", who="editor_chen",
           json={"reviewer_id": wang_uid, "note": "请评审图表证据功能一文"})
    f.call("POST", f"/api/editor/rounds/{r1_id}/invitations", who="editor_chen",
           json={"reviewer_id": zhao_uid})
    d = f.editor_detail()
    f.check("第1轮发出两份待回复邀约",
            len(d["rounds"][0]["assignments"]) == 2
            and all(a["status"] == "pending" for a in d["rounds"][0]["assignments"]))

    # ---- 第2日：接受 / 拒绝补人 / 补邀李敬之 / 重复接受幂等 ----
    f.adv(to="2026-03-03T10:00:00")
    log("\n[第2日 10:00] 王佩珊接受；赵启铭拒绝 → 编辑补邀李敬之")
    wang_a = [a for a in f.assignments("rev_wang", r1_id) if a["status"] == "pending"][0]
    acc = f.call("POST", f"/api/reviewer/assignments/{wang_a['assignment_id']}/accept", who="rev_wang").json()
    f.check("王佩珊接受并占据第1席", acc["accepted_new"] and acc["assignment"]["slot_no"] == 1)
    dup = f.call("POST", f"/api/reviewer/assignments/{wang_a['assignment_id']}/accept", who="rev_wang").json()
    f.check("重复接受幂等，不产生新任务", dup["accepted_new"] is False)

    zhao_a = [a for a in f.assignments("rev_zhao", r1_id) if a["status"] == "pending"][0]
    f.call("POST", f"/api/reviewer/assignments/{zhao_a['assignment_id']}/reject", who="rev_zhao",
           json={"reason": "本周有在审项目结题，时间冲突，抱歉。"})
    d = f.editor_detail()
    zhao_row = [a for a in d["rounds"][0]["assignments"] if a["reviewer_id"] == zhao_uid][0]
    f.check("赵启铭邀约状态为已拒绝", zhao_row["status"] == "rejected")

    f.call("POST", f"/api/editor/rounds/{r1_id}/invitations", who="editor_chen",
           json={"reviewer_id": li_uid, "note": "拒绝补人：补邀李敬之"})
    li_a = [a for a in f.assignments("rev_li", r1_id) if a["status"] == "pending"][0]
    li_acc = f.call("POST", f"/api/reviewer/assignments/{li_a['assignment_id']}/accept", who="rev_li").json()
    f.check("李敬之接受补位并占据第2席", li_acc["accepted_new"] and li_acc["assignment"]["slot_no"] == 2,
            f"seat={li_acc['assignment']['slot_no']}")
    d = f.editor_detail()
    formal = [a for a in d["rounds"][0]["assignments"] if a["status"] in ("accepted", "submitted")]
    f.check("本轮正式任务恰好两份（拒绝者不计席位）", len(formal) == 2,
            f"formal={[(a['reviewer']['display_name'], a['slot_no']) for a in formal]}")

    # ---- 第2日 11:00：王佩珊提交首份报告（合并建议）→ 编辑审看 → 单独开放 ----
    f.adv(to="2026-03-03T11:00:00")
    log("\n[第2日 11:00] 审稿人A（王佩珊）提交报告，建议合并图1/图2；编辑审看后逐份开放")
    wang_sub = f.call("POST", f"/api/reviewer/assignments/{wang_a['assignment_id']}/report",
                      who="rev_wang", json=WANG_REPORT).json()
    wang_report_id = wang_sub["id"]
    f.check("报告原件归档且含3条意见", len(wang_sub["points"]) == 3 and wang_sub["release_state"] == "unreleased")
    rel = f.call("POST", f"/api/editor/reports/{wang_report_id}/release", who="editor_chen",
                 json={"editor_note": "意见具体，先开放给作者整理"})
    f.check("编辑开放首份报告", rel.json()["release_state"] == "released" and rel.json()["released_at"].startswith("2026-03-03"))

    ad = f.author_detail()
    r1_view = ad["rounds"][0]
    f.check("作者第2日即可见首份报告（逐份发放）", len(r1_view["reports"]) == 1
            and r1_view["reports"][0]["alias"] == "审稿人 A")
    f.check("首份意见含合并建议", "合并为一幅组合图" in r1_view["reports"][0]["points"][0]["content"])
    f.check("首份开放时无决定、无返修包（先行开放≠返修决定）",
            ad["decisions"] == [] and ad["revision_package"] is None)
    blob1 = f.call("GET", "/api/author/manuscripts/1", who="linzy").text
    for secret in [SECRET_WANG, "confidential_note", "reviewer_recommendation", "editor_review_note",
                   "王佩珊", "临澜大学", "rev_wang", "major_revise"]:
        f.check(f"作者稿件接口不泄漏保密/身份字段：{secret}", secret not in blob1)
    ev_author = f.call("GET", "/api/demo/events?manuscript_id=1", who="linzy").json()["events"]
    ev_blob = str(ev_author)
    for secret in [SECRET_WANG, "王佩珊", "临澜大学"]:
        f.check(f"作者时间线接口脱敏：{secret}", secret not in ev_blob)
    f.call("GET", "/api/editor/manuscripts/1", who="linzy", expect=403)
    f.call("GET", "/api/reviewer/assignments", who="linzy", expect=403)
    f.call("GET", "/api/author/manuscripts", who="rev_wang", expect=403)
    f.check("跨角色越权访问均被 403 拒绝", True)

    # ---- 第3日：作者保存准备稿与试改（合并试改），两次保存留痕 ----
    f.adv(to="2026-03-04T10:00:00")
    log("\n[第3日 10:00] 作者依据首份意见保存准备稿并试改（尝试合并两图）")
    p1_ref = f"report:{wang_report_id}:point:{wang_sub['points'][0]['id']}"
    prep = f.call("POST", "/api/author/manuscripts/1/prep-drafts", who="linzy", json={
        "title": "第3日试改：按审稿人A建议合并图1图2",
        "body": "试改方案：把图1概念框架与图2数据流程合并为一幅组合图，左泳道放理论框架、右泳道放实证流程，"
                "删除两图重复的箭头说明。此为准备稿，尚未形成正式返修。",
        "linked_refs": [p1_ref], "note": "第3日上午首次试改"}).json()
    prep_id = prep["id"]
    f.call("PUT", f"/api/author/prep-drafts/{prep_id}", who="linzy", json={
        "title": "第3日试改：按审稿人A建议合并图1图2",
        "body": "试改方案（草图说明）：合并图采用上下两行；上行节点沿用图1三类功能，下行沿用图2七步流程，"
                "中间用映射箭头连接。已在本地草稿画出合并草图，待后续意见与决定再定。",
        "linked_refs": [p1_ref], "note": "第3日下午补充草图说明"})
    ad = f.author_detail()
    pd = [p for p in ad["prep_drafts"] if p["id"] == prep_id][0]
    f.check("准备稿两次保存形成两个不可变修改快照", len(pd["versions"]) == 2,
            f"versions={len(pd['versions'])} at {[v['at'][:10] for v in pd['versions']]}")
    d = f.editor_detail()
    f.check("准备稿不产生新正文版本（版本仍只有 V1）", len(d["versions"]) == 1)
    day3_events = [e for e in f.call("GET", "/api/demo/events?manuscript_id=1", who="linzy").json()["events"]
                   if e["day_index"] == 3 and e["type"] == "prep_save"]
    f.check("时间线显示第3日准备稿操作", len(day3_events) == 2)

    # ---- 第5日：李敬之提交相反意见（保留两图）→ 开放 → 编辑分歧建议 → 主编当日决定 ----
    f.adv(to="2026-03-06T09:30:00")
    log("\n[第5日 09:30] 审稿人B（李敬之）提交报告，要求保留两图作对照")
    li_sub = f.call("POST", f"/api/reviewer/assignments/{li_a['assignment_id']}/report",
                    who="rev_li", json=LI_REPORT).json()
    li_report_id = li_sub["id"]
    f.call("POST", f"/api/editor/reports/{li_report_id}/release", who="editor_chen",
           json={"editor_note": "与首份意见直接分歧，需在建议中说明"} )
    ad = f.author_detail()
    reports = ad["rounds"][0]["reports"]
    f.check("第5日作者看到两份报告", len(reports) == 2, f"aliases={[r['alias'] for r in reports]}")
    all_public = " ".join(p["content"] for r in reports for p in r["points"])
    f.check("两路意见原意均保留：合并派与保留派",
            "合并为一幅组合图" in all_public and "建议保留两图" in all_public
            and "理论—方法”对照" in all_public,
            "合并派原文与保留派原文均完整出现在作者视图")
    blob2 = f.call("GET", "/api/author/manuscripts/1", who="linzy").text
    for secret in [SECRET_LI, "李敬之", "衡川研究院", "confidential_note"]:
        f.check(f"两份报告后作者接口仍不泄漏：{secret}", secret not in blob2)

    log("\n[第5日 10:30] 责任编辑齐备两份有效报告，提出返修建议并梳理分歧")
    rec = f.call("POST", f"/api/editor/rounds/{r1_id}/recommendation", who="editor_chen", json={
        "recommendation": "revise",
        "rationale": "两份有效报告齐备。分歧焦点为图1/图2是否合并：A 从版面冗余主张合并；B 从论证职能区分主张保留。"
                     "两意见均具专业依据，建议返修，由主编裁决图表归属，并要求作者对全部条目逐条回应。"})
    f.check("编辑返修建议已登记", rec.json()["recommendation"] == "revise")
    pending = f.call("GET", "/api/chief/pending-decisions", who="chief_zhou").json()["pending"]
    f.check("主编待决列表包含本轮且显示两份有效报告",
            any(p["round_id"] == r1_id and p["formal_report_count"] == 2 and p["recommendation"] == "revise"
                for p in pending))

    log("\n[第5日 11:00] 主编周明衡确认并签发返修决定：保留两图，说明不采纳合并")
    dec = f.call("POST", f"/api/chief/rounds/{r1_id}/decision", who="chief_zhou", json={
        "decision": "minor_revise", "letter": DECISION_LETTER_R1, "requirements": CHIEF_REQS_R1}).json()
    f.check("决定签发成功且稿件进入返修中", dec["manuscript_status"] == "revision_requested")
    ad = f.author_detail()
    f.check("作者收到决定信与主编要求", len(ad["decisions"]) == 1 and ad["decisions"][0]["decision"] == "minor_revise"
            and len(ad["decisions"][0]["requirements"]) == 4)
    pkg = ad["revision_package"]
    f.check("返修包快照 6 条意见 + 4 条主编要求 = 10 个必答项",
            pkg is not None and len(pkg["requirements"]) == 10, f"items={len(pkg['requirements']) if pkg else 0}")
    f.check("初始回复全部缺失、不可提交", pkg["complete"] is False and len(pkg["missing_requirement_ids"]) == 10)

    # ---- 第6日：先存部分回复 → 提交被拦截；补齐后正式提交新稿新轮 ----
    f.adv(to="2026-03-07T10:00:00")
    log("\n[第6日] 作者先保存部分逐点回复（可保存），尝试提交被完整性校验拦截")
    reqs = pkg["requirements"]
    f.call("PUT", f"/api/author/revision-packages/{pkg['id']}/responses", who="linzy", json={
        "responses": [
            {"requirement_id": reqs[0]["requirement_id"], "reply": "已处理（部分）", "resolution": "changed",
             "change_location": "第3节"},
            {"requirement_id": reqs[1]["requirement_id"], "reply": "已处理（部分）", "resolution": "changed",
             "change_location": "第4节"},
        ]})
    blocked = f.call("POST", f"/api/author/revision-packages/{pkg['id']}/submit", who="linzy", json={
        "content": CLEAN_CONTENT, "figures": FIGURES}, expect=400)
    f.check("未补齐逐点回复时提交被拒", "不能提交" in blocked.json()["detail"], blocked.json()["detail"][:60])

    log("[第6日] 作者补齐 10 条逐条回应（合并项解释不采纳+回退试改，其余标记位置）并提交 V2")
    responses = []
    for req in reqs:
        c = req["content"]
        if req["source_type"] == "point" and "合并为一幅组合图" in c:
            responses.append({"requirement_id": req["requirement_id"], "reply": MERGE_REPLY,
                              "resolution": "not_adopted", "change_location": ""})
        else:
            loc, reply = _craft_response(req)
            responses.append({"requirement_id": req["requirement_id"], "reply": reply,
                              "resolution": "changed", "change_location": loc})
    f.call("PUT", f"/api/author/revision-packages/{pkg['id']}/responses", who="linzy",
           json={"responses": responses})
    submitted = f.call("POST", f"/api/author/revision-packages/{pkg['id']}/submit", who="linzy", json={
        "content": __import__("app.seed", fromlist=["V2_CONTENT"]).V2_CONTENT,
        "figures": FIGURES_V2,
        "change_summary": "按决定信完成逐条回复；保留图1图2并补充分工交叉引用、分类型Kappa、表2与参考文献。",
    }).json()
    f.check("完整回复后正式返修提交成功", submitted["status"] == "submitted" and submitted["new_round_id"]
            and submitted["new_version_id"])
    r2_id, v2_id = submitted["new_round_id"], submitted["new_version_id"]

    d = f.editor_detail()
    f.check("形成第2轮并绑定 V2 新稿，且先经匿名检查门",
            len(d["rounds"]) == 2 and d["rounds"][1]["seq"] == 2
            and d["rounds"][1]["version"]["id"] == v2_id and d["rounds"][1]["status"] == "anonymity_check")
    r1_editor = d["rounds"][0]
    f.check("旧轮报告仍引用原稿 V1（不误挂新稿）",
            all(r["version_id"] == v1_id and r["round_id"] == r1_id for r in r1_editor["reports"]),
            f"version_ids={[r['version_id'] for r in r1_editor['reports']]}")
    f.check("新轮尚无报告（旧报告不自动算新轮两份）", d["rounds"][1]["reports"] == [])

    # ---- 第2轮匿名门 → 邀两名不同审稿人 → 新报告 → 建议接收 → 主编接收 ----
    f.call("POST", f"/api/editor/rounds/{r2_id}/anonymity-review", who="editor_chen",
           json={"decision": "pass", "comment": "V2 匿名合格"})
    f.call("POST", f"/api/editor/rounds/{r2_id}/invitations", who="editor_chen",
           json={"reviewer_id": wang_uid})
    f.call("POST", f"/api/editor/rounds/{r2_id}/invitations", who="editor_chen",
           json={"reviewer_id": li_uid})
    f.adv(to="2026-03-09T09:00:00")
    log("\n[第8日] 第2轮：王佩珊、李敬之分别对 V2 出具新报告")
    w2a = [a for a in f.assignments("rev_wang", r2_id) if a["status"] == "pending"][0]
    l2a = [a for a in f.assignments("rev_li", r2_id) if a["status"] == "pending"][0]
    f.call("POST", f"/api/reviewer/assignments/{w2a['assignment_id']}/accept", who="rev_wang")
    f.call("POST", f"/api/reviewer/assignments/{l2a['assignment_id']}/accept", who="rev_li")
    f.call("POST", f"/api/reviewer/assignments/{w2a['assignment_id']}/report", who="rev_wang", json=R2_WANG_REPORT)
    f.call("POST", f"/api/reviewer/assignments/{l2a['assignment_id']}/report", who="rev_li", json=R2_LI_REPORT)

    d = f.editor_detail()
    r2_view = [r for r in d["rounds"] if r["id"] == r2_id][0]
    for r in r2_view["reports"]:
        if r["release_state"] != "released":
            f.call("POST", f"/api/editor/reports/{r['id']}/release", who="editor_chen", json={"editor_note": "第2轮报告开放"})
    f.check("第2轮两份新报告均绑定 V2",
            all(r["version_id"] == v2_id for r in r2_view["reports"]) and len(r2_view["reports"]) == 2)
    f.call("POST", f"/api/editor/rounds/{r2_id}/recommendation", who="editor_chen", json={
        "recommendation": "accept", "rationale": "两份新报告均确认返修到位，分歧已按主编裁决解决，建议接收。"})
    dec2 = f.call("POST", f"/api/chief/rounds/{r2_id}/decision", who="chief_zhou", json={
        "decision": "accept",
        "letter": "经第2轮双匿名评审，两位审稿人均确认返修稿已落实决定要求；主编确认接收本文。感谢作者与审稿人的工作。",
        "requirements": []}).json()
    f.check("主编签发第2轮接收决定", dec2["manuscript_status"] == "accepted")

    # ---- 终态与全量安全扫描 ----
    ad = f.author_detail()
    f.check("稿件终态为已录用", ad["status"] == "accepted", ad["status_label"])
    f.check("作者可见两轮共4份已开放报告",
            sum(len(r["reports"]) for r in ad["rounds"]) == 4)
    f.check("作者可见两封决定信（返修+接收）", len(ad["decisions"]) == 2
            and [x["decision"] for x in ad["decisions"]] == ["minor_revise", "accept"])
    final_blob = ""
    for path in ["/api/author/manuscripts", "/api/author/manuscripts/1", "/api/auth/me",
                 "/api/demo/clock", "/api/demo/events?manuscript_id=1"]:
        final_blob += f.call("GET", path, who="linzy").text
    for secret in [SECRET_WANG, SECRET_LI, SECRET_R2, "confidential_note",
                    "reviewer_recommendation", "editor_review_note", "王佩珊", "李敬之",
                    "赵启铭", "临澜大学", "衡川研究院", "北辰大学", "rev_wang", "rev_li"]:
        f.check(f"终态作者全接口无保密/身份泄漏：{secret}", secret not in final_blob)

    log("\n" + "=" * 78)
    log(f"黄金样例剧本完成：{len(f.checks)} 项检查全部通过")
    log("=" * 78)
    return f


def _craft_response(req: dict) -> tuple[str, str]:
    c = req["content"]
    label = req["label"]
    if "分工说明与交叉引用" in c or ("保留两图" in c and "不得合并" in c):
        return ("V2 第3.1节末新增两图职能分工说明，第3.2节首新增与图1的交叉引用；"
                "图1、图2图注均改为“概念框架—数据流程”对照表述。"), \
               "已按要求保留两图并补充分工说明与交叉引用，见返修新稿 V2 第3.1、3.2节及图1/图2图注。"
    if "分图表类型" in c and "Kappa" in c:
        return "V2 第4.1节（分类型 Kappa：0.82/0.80/0.74/0.85 与仲裁规则）、新增表2第4列", \
               "已分图表类型报告一致性并补充第三人仲裁规则。"
    if "抽样时间范围" in c:
        return "V2 表1表注", "已在表1表注注明抽样时间范围为 2023-01 至 2025-06。"
    if "平均正确率与反应时" in c:
        return "V2 第4.2节新增表2（四类图表正确率/反应时/Kappa）", \
               "已补充分类型理解绩效实验数据（表2），并在正文报告相关系数。"
    if "近三年相关研究" in c:
        return "V2 参考文献新增 [13]-[15] 并在第2、4节引用", "已补充可视化评估与图表规范文献3篇。"
    if "合并建议逐条回应" in c or "准备稿中的合并试改" in c:
        return "对“审稿人A·意见P1”的回复条目；V2 图表清单 fig1/fig2 均保留", \
               "已在对应意见回复中说明不采纳理由，并确认第3日合并试改未进入正式新稿。"
    if "理解绩效的分类型数据" in c:
        return "V2 第4.2节与表2", "已补充分类型理解绩效数据。"
    return "V2 正文相应章节（见修改稿）", f"已按{label}的要求在返修新稿中落实，具体位置见标注。"
