"""测试辅助：登录、常用流程编排。"""
from app.seed import CLEAN_CONTENT, FIGURES, DEMO_PASSWORD

ALL_USERNAMES = [
    "linzy", "editor_chen", "editor_gu", "chief_zhou",
    "rev_wang", "rev_li", "rev_zhao", "rev_sun", "rev_he",
]


def login(client, username: str, password: str = DEMO_PASSWORD):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, f"login {username}: {r.status_code} {r.text}"
    data = r.json()
    return data["token"], data["user"]


def login_all(client) -> dict:
    out = {}
    for u in ALL_USERNAMES:
        token, user = login(client, u)
        out[u] = {"token": token, "user": user}
    return out


def H(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}"}


def api(client, method: str, path: str, tok: str | None = None, json=None, expect: int | None = 200):
    headers = H(tok) if tok else {}
    r = client.request(method, path, json=json, headers=headers)
    if expect is not None and r.status_code != expect:
        raise AssertionError(f"{method} {path}: 期望 {expect} 实际 {r.status_code}: {r.text[:800]}")
    return r


def fix_and_pass_initial(client, T, mid: int = 1) -> dict:
    """把种子稿件的匿名残留补正并通过检查，创建第1轮。返回 r1/v1。"""
    api(client, "POST", f"/api/author/manuscripts/{mid}/anonymity-fix", T["linzy"]["token"],
        json={"content": CLEAN_CONTENT, "figures": FIGURES, "note": "测试补正"})
    rv = api(client, "POST", f"/api/editor/manuscripts/{mid}/anonymity-review",
             T["editor_chen"]["token"], json={"decision": "pass", "comment": "ok"}).json()
    return rv


def invite(client, T, round_id: int, reviewer_username: str, editor: str = "editor_chen"):
    uid = T[reviewer_username]["user"]["id"]
    return api(client, "POST", f"/api/editor/rounds/{round_id}/invitations",
               T[editor]["token"], json={"reviewer_id": uid}).json()


def pending_assignment(client, T, reviewer: str, round_id: int) -> dict:
    data = api(client, "GET", "/api/reviewer/assignments", T[reviewer]["token"]).json()["assignments"]
    matches = [a for a in data if a["round_id"] == round_id and a["status"] == "pending"]
    assert matches, f"{reviewer} 在轮次 {round_id} 没有待回复任务"
    return matches[0]


def accept(client, T, reviewer: str, assignment_id: int):
    return api(client, "POST", f"/api/reviewer/assignments/{assignment_id}/accept",
               T[reviewer]["token"]).json()


def submit_report(client, T, reviewer: str, assignment_id: int, report: dict):
    return api(client, "POST", f"/api/reviewer/assignments/{assignment_id}/report",
               T[reviewer]["token"], json=report).json()


def release_all_round_reports(client, T, round_id: int, editor: str = "editor_chen"):
    detail = api(client, "GET", "/api/editor/manuscripts/1", T[editor]["token"]).json()
    rnd = [r for r in detail["rounds"] if r["id"] == round_id][0]
    for r in rnd["reports"]:
        if r["release_state"] != "released" and r["formal"]:
            api(client, "POST", f"/api/editor/reports/{r['id']}/release", T[editor]["token"],
                json={"editor_note": "测试开放"})
    return rnd


def simple_report(text: str = "测试意见。", secret: str | None = None) -> dict:
    return {
        "confidential_note": secret or "",
        "reviewer_recommendation": "minor_revise",
        "public_summary": text,
        "points": [{"code": "P1", "content": text + "具体条目。"}],
    }
