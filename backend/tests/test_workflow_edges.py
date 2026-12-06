"""关键业务边界与安全不变量测试。"""
from tests.helpers import (
    accept,
    api,
    fix_and_pass_initial,
    invite,
    pending_assignment,
    release_all_round_reports,
    simple_report,
    submit_report,
)


# ---------------------------------------------------------------- 退出补席 / 晚交归属

def test_exit_frees_seat_and_late_delivery_is_attributed_nonformal(client, T):
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_wang")
    invite(client, T, r1, "rev_li")
    w = pending_assignment(client, T, "rev_wang", r1)
    l = pending_assignment(client, T, "rev_li", r1)
    accept(client, T, "rev_wang", w["assignment_id"])
    accept(client, T, "rev_li", l["assignment_id"])

    # 已接受者退出 → 席位释放
    api(client, "POST", f"/api/reviewer/assignments/{w['assignment_id']}/exit",
        T["rev_wang"]["token"], json={"reason": "突发横向项目冲突"})
    w_row = api(client, "GET", f"/api/reviewer/assignments/{w['assignment_id']}",
                 T["rev_wang"]["token"]).json()
    assert w_row["status"] == "withdrawn" and w_row["slot_no"] == 1  # 历史席号保留

    # 编辑补邀赵启铭，赵与李构成两份正式任务
    invite(client, T, r1, "rev_zhao")
    z = pending_assignment(client, T, "rev_zhao", r1)
    zacc = accept(client, T, "rev_zhao", z["assignment_id"])
    assert zacc["assignment"]["slot_no"] == 1  # 回收的空席
    detail = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    rnd = [r for r in detail["rounds"] if r["id"] == r1][0]
    assert rnd["seat_filled"] == 2

    # 退出者晚交报告：明确归属、非正规、不计有效报告
    late = submit_report(client, T, "rev_wang", w["assignment_id"],
                         simple_report("退出后才写完的意见", secret="LATE_SECRET_MARK"))
    assert late["kind"] == "late" and late["formal"] is False
    assert "归属" in late["late_attribution"] and "不计入本轮两份有效报告" in late["late_attribution"]
    # 晚交报告不能作为正式意见开放
    api(client, "POST", f"/api/editor/reports/{late['id']}/release",
        T["editor_chen"]["token"], json={}, expect=400)
    # 作者侧看不到晚交材料
    ad = api(client, "GET", "/api/author/manuscripts/1", T["linzy"]["token"]).json()
    assert all(r["id"] != late["id"] for r in ad["rounds"][0]["reports"])

    # 两份有效报告（李、赵）齐备后编辑可提建议
    submit_report(client, T, "rev_li", l["assignment_id"], simple_report("李的正式意见"))
    submit_report(client, T, "rev_zhao", z["assignment_id"], simple_report("赵的正式意见"))
    release_all_round_reports(client, T, r1)
    api(client, "POST", f"/api/editor/rounds/{r1}/recommendation",
        T["editor_chen"]["token"], json={"recommendation": "revise", "rationale": "两份有效报告齐备"})


# ---------------------------------------------------------------- 失效已开放报告

def test_invalidated_released_report_kept_with_notice_but_not_a_requirement(client, T):
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_wang")
    invite(client, T, r1, "rev_li")
    w = pending_assignment(client, T, "rev_wang", r1)
    l = pending_assignment(client, T, "rev_li", r1)
    accept(client, T, "rev_wang", w["assignment_id"])
    accept(client, T, "rev_li", l["assignment_id"])

    w_report = submit_report(client, T, "rev_wang", w["assignment_id"],
                             simple_report("WANG_UNIQUE_MERGE_MARK 图合并意见"))
    api(client, "POST", f"/api/editor/reports/{w_report['id']}/release",
        T["editor_chen"]["token"], json={"editor_note": "先开放"})

    # 作者已能看到该意见
    ad = api(client, "GET", "/api/author/manuscripts/1", T["linzy"]["token"]).json()
    assert any(r["id"] == w_report["id"] for r in ad["rounds"][0]["reports"])

    # 编辑事后发现冲突，标记任务/报告失效
    api(client, "POST", f"/api/editor/assignments/{w['assignment_id']}/invalidate",
        T["editor_chen"]["token"], json={"reason": "发现未申报合作关系"})

    detail = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    rnd = [r for r in detail["rounds"] if r["id"] == r1][0]
    w_editor = [r for r in rnd["reports"] if r["id"] == w_report["id"]][0]
    assert w_editor["formal"] is False and w_editor["release_state"] == "released"
    assert "未申报合作" in w_editor["invalidated_reason"]

    # 作者侧：原文保留 + 效力说明（不宣称远程收回）
    ad = api(client, "GET", "/api/author/manuscripts/1", T["linzy"]["token"]).json()
    w_author = [r for r in ad["rounds"][0]["reports"] if r["id"] == w_report["id"]][0]
    assert w_author["formal"] is False and "无法远程收回" in w_author["notice"]
    assert "WANG_UNIQUE_MERGE_MARK" in w_author["points"][0]["content"]

    # 补新人赵启铭并完成两份有效报告（李 + 赵）
    invite(client, T, r1, "rev_zhao")
    z = pending_assignment(client, T, "rev_zhao", r1)
    accept(client, T, "rev_zhao", z["assignment_id"])
    l_report = submit_report(client, T, "rev_li", l["assignment_id"], simple_report("LI_KEEP_MARK 保留意见"))
    z_report = submit_report(client, T, "rev_zhao", z["assignment_id"], simple_report("ZHAO_NEW_MARK 补位意见"))
    release_all_round_reports(client, T, r1)

    api(client, "POST", f"/api/editor/rounds/{r1}/recommendation", T["editor_chen"]["token"],
        json={"recommendation": "minor_revise" if False else "revise", "rationale": "分歧处理后返修"})
    api(client, "POST", f"/api/chief/rounds/{r1}/decision", T["chief_zhou"]["token"], json={
        "decision": "minor_revise", "letter": "请按两份有效报告逐条回应。",
        "requirements": ["CHIEF_RULE_MARK 主编要求条目"]})

    ad = api(client, "GET", "/api/author/manuscripts/1", T["linzy"]["token"]).json()
    pkg = ad["revision_package"]
    ref_blob = " ".join(req["content"] + req["label"] for req in pkg["requirements"])
    assert "WANG_UNIQUE_MERGE_MARK" not in ref_blob, "失效报告的意见不得进入正式返修必答项"
    assert "LI_KEEP_MARK" in ref_blob and "ZHAO_NEW_MARK" in ref_blob
    assert "CHIEF_RULE_MARK" in ref_blob
    assert len(pkg["requirements"]) == 3  # 李1条 + 赵1条 + 主编1条


# ---------------------------------------------------------------- 决定前撤稿

def test_withdraw_before_decision_closes_pending_and_accepted_tasks(client, T):
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_wang")
    invite(client, T, r1, "rev_li")
    invite(client, T, r1, "rev_zhao")
    w = pending_assignment(client, T, "rev_wang", r1)
    l = pending_assignment(client, T, "rev_li", r1)
    z = pending_assignment(client, T, "rev_zhao", r1)
    accept(client, T, "rev_wang", w["assignment_id"])
    accept(client, T, "rev_zhao", z["assignment_id"])  # 已接受未交 → 撤稿时关闭
    w_report = submit_report(client, T, "rev_wang", w["assignment_id"], simple_report("撤稿前已开放的意见"))
    api(client, "POST", f"/api/editor/reports/{w_report['id']}/release", T["editor_chen"]["token"],
        json={"editor_note": "撤稿前已开放"})

    # 作者在主编决定前撤稿
    api(client, "POST", "/api/author/manuscripts/1/withdraw", T["linzy"]["token"],
        json={"reason": "作者决定终止投稿"})

    ad = api(client, "GET", "/api/author/manuscripts/1", T["linzy"]["token"]).json()
    assert ad["status"] == "withdrawn" and ad["withdrawn_at"]
    assert ad["decisions"] == []
    # 撤稿前已开放的意见保留可读
    assert any(r["id"] == w_report["id"] for r in ad["rounds"][0]["reports"])

    detail = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    rnd = [r for r in detail["rounds"] if r["id"] == r1][0]
    assert rnd["status"] == "closed_withdrawn"
    by_reviewer = {a["reviewer"]["username"]: a for a in rnd["assignments"]}
    assert by_reviewer["rev_li"]["status"] == "withdrawn"
    assert by_reviewer["rev_li"]["withdraw_by"] == "author_withdrawal"
    assert by_reviewer["rev_zhao"]["status"] == "withdrawn"
    assert by_reviewer["rev_wang"]["status"] == "submitted"  # 已完成报告的任务留档

    # 未完邀约不能再接受
    api(client, "POST", f"/api/reviewer/assignments/{l['assignment_id']}/accept",
        T["rev_li"]["token"], expect=409)
    # 撤稿后编辑不能再开放意见 / 发邀请
    api(client, "POST", f"/api/editor/reports/{w_report['id']}/release",
        T["editor_chen"]["token"], json={}, expect=409)
    api(client, "POST", f"/api/editor/rounds/{r1}/invitations", T["editor_chen"]["token"],
        json={"reviewer_id": T["rev_he"]["user"]["id"]}, expect=409)

    # 被关闭的已接受任务晚交 → 非正规归属记录
    late = submit_report(client, T, "rev_zhao", z["assignment_id"], simple_report("撤稿后晚交"))
    assert late["formal"] is False and "撤稿" in late["late_attribution"]


# ---------------------------------------------------------------- 责任编辑换人权限回收

def test_reassign_editor_revokes_old_editor_access(client, T):
    # 初始责任编辑为 editor_chen
    d0 = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    assert d0["responsible_editor"]["username"] == "editor_chen"

    # 主编换人给 editor_gu
    api(client, "POST", "/api/chief/manuscripts/1/assign-editor", T["chief_zhou"]["token"],
        json={"editor_id": T["editor_gu"]["user"]["id"]})

    # 旧编辑立即失去该稿一切编辑权限
    api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"], expect=403)
    api(client, "POST", "/api/editor/manuscripts/1/anonymity-review", T["editor_chen"]["token"],
        json={"decision": "pass"}, expect=403)
    queue_chen = api(client, "GET", "/api/editor/manuscripts", T["editor_chen"]["token"]).json()
    assert all(m["id"] != 1 for m in queue_chen["manuscripts"])

    # 新编辑获得权限
    d1 = api(client, "GET", "/api/editor/manuscripts/1", T["editor_gu"]["token"]).json()
    assert d1["responsible_editor"]["username"] == "editor_gu"
    cands = api(client, "GET", "/api/editor/manuscripts/1/candidates", T["editor_gu"]["token"]).json()
    assert len(cands["candidates"]) == 5
    logs = d1["assignment_logs"]
    assert logs[0]["action"] == "reassigned" and logs[0]["editor_name"] == "顾怀瑾"


# ---------------------------------------------------------------- 审稿人匿名边界

def test_reviewer_never_receives_author_identity(client, T):
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_wang")
    a = pending_assignment(client, T, "rev_wang", r1)
    accept(client, T, "rev_wang", a["assignment_id"])

    detail = api(client, "GET", f"/api/reviewer/assignments/{a['assignment_id']}",
                 T["rev_wang"]["token"]).json()
    ms_view = detail["manuscript"]
    assert "author_real_name" not in ms_view and "author_institution" not in ms_view
    assert "author_id" not in ms_view
    blob = str(ms_view)
    for leak in ["林知远", "星辰大学", "linzy", "example.edu.cn"]:
        assert leak not in blob, f"审稿人稿件视图泄漏身份词 {leak}"

    # 时间线对审稿人脱敏作者身份
    events = api(client, "GET", "/api/demo/events?manuscript_id=1", T["rev_wang"]["token"]).json()["events"]
    ev_blob = str(events)
    for leak in ["林知远", "星辰大学", "linzy"]:
        assert leak not in ev_blob, f"审稿人时间线泄漏 {leak}"

    # 审稿人不能访问作者/编辑/主编接口
    api(client, "GET", "/api/author/manuscripts", T["rev_wang"]["token"], expect=403)
    api(client, "GET", "/api/editor/manuscripts", T["rev_wang"]["token"], expect=403)
    api(client, "GET", "/api/chief/manuscripts", T["rev_wang"]["token"], expect=403)


# ---------------------------------------------------------------- 匿名门硬拦截

def test_leaky_manuscript_cannot_pass_anonymity_gate(client, T):
    scan = api(client, "GET", "/api/editor/manuscripts/1/anonymity-scan",
               T["editor_chen"]["token"]).json()
    assert not scan["clean"] and len(scan["findings"]) >= 3
    # 带残留直接 pass → 400
    api(client, "POST", "/api/editor/manuscripts/1/anonymity-review",
        T["editor_chen"]["token"], json={"decision": "pass", "comment": "误操作"}, expect=400)
    # 退回 → 作者补正前状态
    api(client, "POST", "/api/editor/manuscripts/1/anonymity-review",
        T["editor_chen"]["token"], json={"decision": "return", "comment": "请清除身份信息"})
    d = api(client, "GET", "/api/author/manuscripts/1", T["linzy"]["token"]).json()
    assert d["status"] == "anonymity_fix"


def test_clock_cannot_go_backwards(client, T):
    api(client, "POST", "/api/demo/clock/advance", T["chief_zhou"]["token"],
        json={"to": "2026-01-01T00:00:00"}, expect=400)
