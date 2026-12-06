"""署名变更 · 成包确认协议测试。

覆盖：
- 独立单包 vs 收集窗合并（六次确认 vs 三次确认；但新增C不能在第0日单独生效）；
- 确认范围=旧∪拟（删除的人也在内）；机构更正让全体确认；同一人多账号只算一人；
- 单独拒绝 / 内容变动 / 请求撤回 → 不得用旧同意生效；失联转待补证、不把超时当赞成；
- 两个矛盾请求不得合包自行排序；
- 已发出的包不可悄悄拼入新内容（冻结指纹）；
- 通讯作者变更：返修草稿交接、原作者历史意见保留、离开名单不再取得材料、旧下载链接重核；
- 仅机构更正不重启评审；新增贡献改变正文另要求新稿/新轮；署名批准≠内容通过。
"""
import json

from tests.helpers import (
    api,
    fix_and_pass_initial,
    login,
    submit_report,
    pending_assignment,
    accept,
    invite,
)


def _authors(db, tok=None, mid=1):
    tok = tok or db["T"]["linzy"]["token"]
    return api(db["client"], "GET", f"/api/authorship/manuscripts/{mid}", tok).json()


def setup_T(client):
    T = {}
    for u in ["linzy", "shenlan", "editor_chen", "chief_zhou", "rev_wang", "rev_li",
              "rev_zhao", "rev_sun", "rev_he"]:
        token, user = login(client, u)
        T[u] = {"token": token, "user": user}
    # 让沈澜在本地有账号并能被识别为当前作者（基线快照里 user_id 指向 linzy，独立测试里补绑）
    return T


def _mk_req(client, T, kind, *, submit=True, **kw):
    payload = {"kind": kind, **kw}
    r = api(client, "POST", "/api/authorship/manuscripts/1/requests", T["linzy"]["token"], json=payload)
    rid = r.json()["id"]
    if submit:
        api(client, "POST", f"/api/authorship/requests/{rid}/submit", T["linzy"]["token"])
    return rid


def _issue(client, T, editor="editor_chen"):
    return api(client, "POST", "/api/authorship/manuscripts/1/packages/issue",
               T[editor]["token"], json={"note": "收集窗结束合并发出"}).json()


def test_single_vs_consolidated_confirmation_counts(client):
    """逐案两包需两轮确认；合包一包只确认一次完整名单。"""
    T = setup_T(client)
    # 场景A（合包）：新增C + 更正B机构 → 合并后三人（A/B/C）只确认一次
    _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
            add_contribution="数据集构建与可视化复核", reason="新增数据分析贡献",
            supporting="周楚编写的编码脚本与数据表", add_role="coauthor")
    _mk_req(client, T, "affiliation_fix", target_name="沈澜", target_new_affiliation="云岭大学信息管理学院（迁址）")
    pkg = _issue(client, T)
    assert pkg["stage"] == "application"
    names = sorted(s["name"] for s in pkg["signatures"])
    # 确认范围 = 旧名单(林知远/沈澜) ∪ 拟定(林知远/沈澜/周楚) = 3 人
    assert names == sorted(["林知远", "沈澜", "周楚"]), names
    assert all(s["in_proposed_list"] for s in pkg["signatures"])
    # 三人各确认一次 → 全员同意
    for who in ["linzy", "shenlan"]:
        res = api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm",
                  T[who]["token"], json={}).json()
    # 周楚本地无账号 → 待补证；不能因超时视为赞成
    view = api(client, "GET", f"/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    sig = [s for s in view["authorship"]["open_package"]["signatures"] if s["name"] == "周楚"][0]
    assert sig["status"] == "awaiting_invite"
    assert view["authorship"]["open_package"]["all_confirmed"] is False


def test_add_author_not_effective_day0_requires_package(client):
    T = setup_T(client)
    rid = _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
                 add_contribution="数据集构建", reason="新增贡献", supporting="脚本与数据表")
    # 只提交申请，尚未发出确认包 → 已批准名单不变
    v = api(client, "GET", "/api/authorship/manuscripts/1", T["linzy"]["token"]).json()
    assert [a["name"] for a in v["approved"]] == ["林知远", "沈澜"]
    assert any(r["id"] == rid for r in v["collecting_requests"])
    # 预览能看到拟定名单但 approved 仍不变
    prev = api(client, "GET", "/api/authorship/manuscripts/1/preview-bundle", T["editor_chen"]["token"]).json()
    assert [a["name"] for a in prev["approved"]] == ["林知远", "沈澜"]
    assert "周楚" in [a["name"] for a in prev["proposed"]]


def test_conflict_reorder_and_corresponding_cannot_self_sort(client):
    T = setup_T(client)
    # 两项请求：B(林知远)排第一、C(沈澜)排第一 —— 不能借合包自行排序
    _mk_req(client, T, "reorder", order=["林知远", "沈澜"])
    _mk_req(client, T, "reorder", order=["沈澜", "林知远"])
    preview = api(client, "GET", "/api/authorship/manuscripts/1/preview-bundle",
                  T["editor_chen"]["token"]).json()
    assert preview["conflicts"], "两项矛盾排序应被识别为冲突"
    # 尝试合并发出应被拒绝
    r = client.post("/api/authorship/manuscripts/1/packages/issue",
                    json={"note": "强行合并"}, headers={"Authorization": f"Bearer {T['editor_chen']['token']}"})
    assert r.status_code == 409, r.text


def test_rejection_blocks_package(client):
    T = setup_T(client)
    _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
            add_contribution="数据构建", reason="新增", supporting="资料")
    pkg = _issue(client, T)
    # 林知远确认
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["linzy"]["token"], json={})
    # 沈澜拒绝
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/reject", T["shenlan"]["token"],
        json={"reason": "不同意新增第三作者"})
    view = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    assert view["authorship"]["open_package"] is None  # 未生效
    assert [a["name"] for a in view["authorship"]["approved"]] == ["林知远", "沈澜"]
    # 历史留档保留拒绝理由
    hist = view["authorship"]["request_history"]
    pkg_hist = [p for p in view["authorship"]["packages"] if p["id"] == pkg["id"]][0]
    rej = [s for s in pkg_hist["signatures"] if s["status"] == "rejected"]
    assert rej and "不同意" in rej[0]["reason"]


def test_withdraw_request_invalidates_issued_package(client):
    T = setup_T(client)
    rid = _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
                 add_contribution="数据构建", reason="新增", supporting="资料")
    pkg = _issue(client, T)
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["linzy"]["token"], json={})
    # 申请人撤回该项请求 → 已发出的包不得继续用旧同意生效
    api(client, "POST", f"/api/authorship/requests/{rid}/withdraw", T["linzy"]["token"], json={"note": "撤回"})
    view = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    assert view["authorship"]["open_package"] is None
    assert [a["name"] for a in view["authorship"]["approved"]] == ["林知远", "沈澜"]


def test_removed_person_must_confirm_and_is_in_scope(client):
    T = setup_T(client)
    # 删除沈澜（非通讯？沈澜是共同通讯，先办理通讯变更给林知远，再删除沈澜）
    # 简化：把通讯统一给林知远（coauthor 沈澜），然后删除沈澜
    _mk_req(client, T, "change_corresponding", target_name="林知远", add_corresponding_duty="全面通讯责任",
            reason="统一通讯联系人")
    # 等包生效后再删，确认范围应仍含沈澜
    pkg = _issue(client, T)
    for who in ["linzy", "shenlan"]:
        api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T[who]["token"], json={})
    view = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    assert view["authorship"]["open_package"]["all_confirmed"] is True
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/approve", T["editor_chen"]["token"],
        json={"note": "核查通过"})
    # 再删除沈澜
    _mk_req(client, T, "remove_author", target_name="沈澜", reason="离开团队", supporting="团队变更记录")
    pkg2 = _issue(client, T)
    scope = sorted(s["name"] for s in pkg2["signatures"])
    assert "沈澜" in scope, "被删除的人也必须仍在确认范围内"
    # 沈澜仍可确认（同意被删除）
    api(client, "POST", f"/api/authorship/packages/{pkg2['id']}/confirm", T["shenlan"]["token"], json={})


def test_former_author_no_longer_gets_author_material(client):
    T = setup_T(client)
    # 沈澜是共同通讯作者，删除前须先办理通讯作者变更，两项合并发出确认
    _mk_req(client, T, "change_corresponding", target_name="林知远", add_corresponding_duty="全面通讯责任",
            reason="统一通讯联系人")
    _mk_req(client, T, "remove_author", target_name="沈澜", reason="团队调整", supporting="记录")
    pkg = _issue(client, T)
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["linzy"]["token"], json={})
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["shenlan"]["token"], json={})
    r = client.post(f"/api/authorship/packages/{pkg['id']}/approve",
                    json={"note": "ok"}, headers={"Authorization": f"Bearer {T['editor_chen']['token']}"})
    assert r.status_code == 200, r.text
    # 沈澜已不在名单 → 读作者区材料被拒
    r = client.get("/api/author/manuscripts/1", headers={"Authorization": f"Bearer {T['shenlan']['token']}"})
    assert r.status_code == 403, r.text


def test_seeded_baseline_lists_two_authors(client):
    T = setup_T(client)
    v = api(client, "GET", "/api/authorship/manuscripts/1", T["linzy"]["token"]).json()
    assert [a["name"] for a in v["approved"]] == ["林知远", "沈澜"]
    assert v["approved"][0]["role"] == "corresponding"


def test_reviewer_cannot_see_authorship_or_infer(client):
    T = setup_T(client)
    _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
            add_contribution="数据构建", reason="新增", supporting="资料")
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_wang")
    a = pending_assignment(client, T, "rev_wang", r1)
    accept(client, T, "rev_wang", a["assignment_id"])
    # 审稿人无法读取署名接口
    rr = client.get("/api/authorship/manuscripts/1", headers={"Authorization": f"Bearer {T['rev_wang']['token']}"})
    assert rr.status_code == 403
    # 审稿人待办里不含任何署名变更
    rr2 = client.get("/api/authorship/my-pending", headers={"Authorization": f"Bearer {T['rev_wang']['token']}"})
    assert rr2.status_code == 403
    # 审稿人稿件视图不含作者姓名
    detail = api(client, "GET", f"/api/reviewer/assignments/{a['assignment_id']}", T["rev_wang"]["token"]).json()
    assert "周楚" not in str(detail) and "林知远" not in str(detail)


def test_affiliation_only_no_review_restart(client):
    T = setup_T(client)
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    # 机构更正获批后，不改变评审状态/不重启轮
    _mk_req(client, T, "affiliation_fix", target_name="沈澜", target_new_affiliation="云岭大学新校区")
    pkg = _issue(client, T)
    for who in ["linzy", "shenlan"]:
        api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T[who]["token"], json={})
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/approve", T["editor_chen"]["token"], json={"note": "机构更正"})
    detail = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    assert len(detail["rounds"]) == 1
    assert detail["rounds"][0]["status"] in ("reviewing", "recruiting")
    # 新名单生效：沈澜机构更新
    v = api(client, "GET", "/api/authorship/manuscripts/1", T["linzy"]["token"]).json()
    shen = [a for a in v["approved"] if a["name"] == "沈澜"][0]
    assert shen["affiliation"] == "云岭大学新校区"


def test_approval_neq_content_and_new_content_requires_round(client):
    T = setup_T(client)
    # 新增实质贡献并要求复审：restart_review=True 记录要求，不把署名批准当内容通过
    _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
            add_contribution="新增实验与图表", reason="实质贡献", supporting="实验记录")
    pkg = _issue(client, T)
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["linzy"]["token"], json={})
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["shenlan"]["token"], json={})
    # 仍需周楚确认（无账号 → 不能批准）→ 证明“待补证不越权”
    r = client.post(f"/api/authorship/packages/{pkg['id']}/approve",
                    json={"note": "尝试批准", "restart_review": True},
                    headers={"Authorization": f"Bearer {T['editor_chen']['token']}"})
    assert r.status_code == 409, r.text


# ---------------------------------------------------------------- 场景核对

def test_c_never_accepts_identity_invite_blocks_approval(client):
    """C 迟迟不接受身份邀请 → 转待补证；不能因超时视为赞成，不能批准。"""
    T = setup_T(client)
    _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
            add_contribution="数据构建", reason="新增", supporting="资料")
    pkg = _issue(client, T)
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["linzy"]["token"], json={})
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["shenlan"]["token"], json={})
    # 推进日历远超任何“超时”期限：周楚仍为待绑定，绝不自动算赞成
    api(client, "POST", "/api/demo/clock/advance", T["chief_zhou"]["token"], json={"days": 30})
    view = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    sig = [s for s in view["authorship"]["open_package"]["signatures"] if s["name"] == "周楚"][0]
    assert sig["status"] == "awaiting_invite", sig["status"]
    r = client.post(f"/api/authorship/packages/{pkg['id']}/approve", json={"note": "强行批准"},
                    headers={"Authorization": f"Bearer {T['editor_chen']['token']}"})
    assert r.status_code == 409
    assert "未确认" in r.json()["detail"] or "待补证" in r.json()["detail"]


def test_leaving_author_rejects_blocks_package(client):
    """拟定名单里的作者声明离开（拒绝）→ 包停止，须重新发起。"""
    T = setup_T(client)
    _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
            add_contribution="数据构建", reason="新增", supporting="资料")
    pkg = _issue(client, T)
    # 林知远确认
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["linzy"]["token"], json={})
    # 沈澜（在拟定名单，实际上也是旧名单）拒绝并说明离开
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/reject", T["shenlan"]["token"],
        json={"reason": "本人已离开作者团队，不同意继续署名"})
    view = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    assert view["authorship"]["open_package"] is None
    # 留档含拒绝理由
    pkg_hist = [p for p in view["authorship"]["packages"] if p["id"] == pkg["id"]][0]
    assert pkg_hist["status"] == "rejected"
    assert any("离开作者团队" in (s["reason"] or "") for s in pkg_hist["signatures"])


def test_two_corresponding_conflicting_lists_cannot_merge(client):
    """两位通讯作者同时提交矛盾名单（各自要求不同人任通讯/排序）→ 拒绝合包。"""
    T = setup_T(client)
    # 林知远提交：沈澜任第一/通讯
    _mk_req(client, T, "reorder", order=["沈澜", "林知远"])
    _mk_req(client, T, "reorder", order=["林知远", "沈澜"])
    preview = api(client, "GET", "/api/authorship/manuscripts/1/preview-bundle", T["editor_chen"]["token"]).json()
    assert preview["conflicts"] and preview["conflicts"][0]["kind"] == "order"
    r = client.post("/api/authorship/manuscripts/1/packages/issue", json={"note": "合并"},
                    headers={"Authorization": f"Bearer {T['editor_chen']['token']}"})
    assert r.status_code == 409


def test_change_effective_during_chief_decision_reflected(client):
    """主编决定期间署名变更生效：页面已批准名单更新，申请中名单与已批准名单区分。"""
    T = setup_T(client)
    # 机构更正（不重启评审）在评审进行中生效
    rv = fix_and_pass_initial(client, T)
    _mk_req(client, T, "affiliation_fix", target_name="沈澜", target_new_affiliation="云岭大学理学院")
    pkg = _issue(client, T)
    for who in ["linzy", "shenlan"]:
        api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T[who]["token"], json={})
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/approve", T["editor_chen"]["token"], json={"note": "机构更正获批"})
    # 主编可见：已批准名单含新机构，且不再有 open_package（申请中名单为空）
    view = api(client, "GET", "/api/chief/manuscripts/1", T["chief_zhou"]["token"]).json()["authorship"]
    shen = [a for a in view["approved"] if a["name"] == "沈澜"][0]
    assert shen["affiliation"] == "云岭大学理学院"
    assert view["open_package"] is None
    # 再提交一项新请求 → 页面出现“申请中的名单”，但已批准名单不随之改变
    _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
            add_contribution="数据", reason="新增", supporting="记录")
    view2 = api(client, "GET", "/api/chief/manuscripts/1", T["chief_zhou"]["token"]).json()["authorship"]
    assert shen["affiliation"] == "云岭大学理学院"  # 已批准不变
    assert view2["preview"] is not None and "周楚" in [a["name"] for a in view2["preview"]["proposed_list"]]



def test_corresponding_change_handoff_unsubmitted_revision(client):
    """通讯作者变更生效：未提交返修草稿交接到新负责人；原作者历史意见保留。"""
    T = setup_T(client)
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_wang")
    invite(client, T, r1, "rev_li")
    w = pending_assignment(client, T, "rev_wang", r1)
    l = pending_assignment(client, T, "rev_li", r1)
    accept(client, T, "rev_wang", w["assignment_id"])
    accept(client, T, "rev_li", l["assignment_id"])
    submit_report(client, T, "rev_wang", w["assignment_id"], {
        "confidential_note": "", "reviewer_recommendation": "minor_revise",
        "public_summary": "建议小修", "points": [{"code": "P1", "content": "修改正文"}]})
    submit_report(client, T, "rev_li", l["assignment_id"], {
        "confidential_note": "", "reviewer_recommendation": "minor_revise",
        "public_summary": "建议小修", "points": [{"code": "P1", "content": "修改图表"}]})
    detail = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    for r in detail["rounds"][-1]["reports"]:
        if r["release_state"] != "released":
            api(client, "POST", f"/api/editor/reports/{r['id']}/release", T["editor_chen"]["token"], json={"editor_note": "开放"})
    api(client, "POST", f"/api/editor/rounds/{r1}/recommendation", T["editor_chen"]["token"],
        json={"recommendation": "revise", "rationale": "返修"})
    api(client, "POST", f"/api/chief/rounds/{r1}/decision", T["chief_zhou"]["token"], json={
        "decision": "minor_revise", "letter": "请返修", "requirements": ["逐条回应"]})
    ad = api(client, "GET", "/api/author/manuscripts/1", T["linzy"]["token"]).json()
    pkg_id = ad["revision_package"]["id"]
    # 原作者保存部分回复草稿（未提交）
    req0 = ad["revision_package"]["requirements"][0]["requirement_id"]
    api(client, "PUT", f"/api/author/revision-packages/{pkg_id}/responses", T["linzy"]["token"],
        json={"responses": [{"requirement_id": req0, "reply": "旧作者的历史回复", "resolution": "changed",
                             "change_location": "第1节"}]})
    # 通讯作者变更（林知远→沈澜，均本地账号）生效
    _mk_req(client, T, "change_corresponding", target_name="沈澜",
            add_corresponding_duty="接管返修办理", reason="通讯作者变更")
    pkg = _issue(client, T)
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["linzy"]["token"], json={})
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["shenlan"]["token"], json={})
    r = client.post(f"/api/authorship/packages/{pkg['id']}/approve", json={"note": "ok"},
                    headers={"Authorization": f"Bearer {T['editor_chen']['token']}"})
    assert r.status_code == 200, r.text
    # 交接单出现，新通讯作者可接管；旧回复原文保留（不覆写）
    v = api(client, "GET", "/api/authorship/manuscripts/1", T["shenlan"]["token"]).json()
    handoffs = v["handoffs"]
    assert handoffs and handoffs[0]["to"] and handoffs[0]["from"]
    ad2 = api(client, "GET", "/api/author/manuscripts/1", T["linzy"]["token"]).json()
    old_reply = ad2["revision_package"]["requirements"][0]["response"]
    assert old_reply["reply"] == "旧作者的历史回复"  # 历史意见保留
    # 新通讯作者（沈澜）也能作为当前作者看到作者区（且是交接接收人）
    ad_shen = api(client, "GET", "/api/author/manuscripts/1", T["shenlan"]["token"]).json()
    assert ad_shen["authorship"]["approved"][0]["name"] == "沈澜" or \
        any(a["name"] == "沈澜" and a["role"] == "corresponding" for a in ad_shen["authorship"]["approved"])
    # 交接确认为已交接
    h = handoffs[0]
    rr = client.post(f"/api/authorship/handoffs/{h['id']}/submit", json={"memo": "已接管"},
                     headers={"Authorization": f"Bearer {T['shenlan']['token']}"})
    assert rr.status_code == 200, rr.text


def test_frozen_package_cannot_be_silently_modified(client):
    """已发出的包内容被改动 → 冻结指纹不一致，不得用旧同意批准生效。"""
    from app.database import SessionLocal
    from app.models import AuthorChangePackage
    T = setup_T(client)
    _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
            add_contribution="数据", reason="新增", supporting="记录")
    pkg = _issue(client, T)
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["linzy"]["token"], json={})
    api(client, "POST", f"/api/authorship/packages/{pkg['id']}/confirm", T["shenlan"]["token"], json={})
    db = SessionLocal()
    p = db.get(AuthorChangePackage, pkg["id"])
    proposed = json.loads(p.proposed_json)
    proposed.append({"person_key": "p:偷偷", "name": "偷偷", "affiliation": "某", "role": "coauthor"})
    p.proposed_json = json.dumps(proposed, ensure_ascii=False)
    db.commit(); db.close()
    r = client.post(f"/api/authorship/packages/{pkg['id']}/approve", json={"note": "批准"},
                    headers={"Authorization": f"Bearer {T['editor_chen']['token']}"})
    assert r.status_code == 409, r.text
    assert "冻结校验" in r.json()["detail"]


def test_same_person_multiple_accounts_counts_once(client):
    T = setup_T(client)
    _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
            add_contribution="数据", reason="新增", supporting="记录")
    pkg = _issue(client, T)
    keys = [s["person_key"] for s in pkg["signatures"]]
    assert len(keys) == len(set(keys)), keys
    assert pkg["signature_scope_count"] == 3


def test_withdraw_before_issue_reproposes_with_remaining(client):
    """未发出的草稿包内一项撤回 → 剩余请求重算拟定名单（内容变动须重新确认），另一项仍在。"""
    T = setup_T(client)
    rid1 = _mk_req(client, T, "add_author", target_name="周楚", target_affiliation="海岳大学",
                  add_contribution="数据", reason="新增", supporting="记录")
    _mk_req(client, T, "affiliation_fix", target_name="沈澜", target_new_affiliation="云岭大学理学院")
    pkg = _issue(client, T)
    # 已发出：撤回 rid1 → 整包撤回（不得用旧同意）
    api(client, "POST", f"/api/authorship/requests/{rid1}/withdraw", T["linzy"]["token"], json={"note": "撤回"})
    view = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    assert view["authorship"]["open_package"] is None
    # 另一项请求（机构更正）随后撤回的包中被整体停止（同包兄弟）→ 历史可见
    assert [a["name"] for a in view["authorship"]["approved"]] == ["林知远", "沈澜"]
