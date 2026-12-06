"""席位竞争、重复接受幂等、超时与邀约撤回。"""
import threading

from app.database import SessionLocal
from app.models import ReviewAssignment, User
from app.services import WorkflowError, accept_assignment
from tests.helpers import (
    accept,
    api,
    fix_and_pass_initial,
    invite,
    login,
    pending_assignment,
)


def _start_round_with_one_seat(client, T):
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_wang")
    wang_a = pending_assignment(client, T, "rev_wang", r1)
    accept(client, T, "rev_wang", wang_a["assignment_id"])
    # 最后一席的两份并行邀约（赵、李）
    invite(client, T, r1, "rev_zhao")
    invite(client, T, r1, "rev_li")
    zhao_a = pending_assignment(client, T, "rev_zhao", r1)
    li_a = pending_assignment(client, T, "rev_li", r1)
    return r1, wang_a["assignment_id"], zhao_a["assignment_id"], li_a["assignment_id"]


def test_last_seat_race_creates_exactly_two_formal_tasks(client, T):
    r1, _wang, zhao_id, li_id = _start_round_with_one_seat(client, T)

    results: dict[int, tuple] = {}
    barrier = threading.Barrier(2)

    def worker(aid: int, uid: int, idx: int):
        db = SessionLocal()
        try:
            a = db.get(ReviewAssignment, aid)
            u = db.get(User, uid)
            barrier.wait()
            try:
                a2, created = accept_assignment(db, a, u)
                results[idx] = ("ok", a2.status, a2.slot_no, created)
            except WorkflowError as e:
                results[idx] = ("error", e.status, e.message)
        finally:
            db.close()

    t1 = threading.Thread(target=worker, args=(zhao_id, T["rev_zhao"]["user"]["id"], 1))
    t2 = threading.Thread(target=worker, args=(li_id, T["rev_li"]["user"]["id"], 2))
    t1.start(); t2.start(); t1.join(timeout=30); t2.join(timeout=30)

    outcomes = list(results.values())
    winners = [o for o in outcomes if o[0] == "ok"]
    losers = [o for o in outcomes if o[0] == "error"]
    assert len(winners) == 1, outcomes
    assert winners[0][1] == "accepted" and winners[0][2] == 2
    assert len(losers) == 1 and losers[0][1] == 409

    db = SessionLocal()
    try:
        formal = db.query(ReviewAssignment).filter(
            ReviewAssignment.round_id == r1,
            ReviewAssignment.status.in_(["accepted", "submitted"]),
        ).all()
        assert len(formal) == 2
        slots = sorted(a.slot_no for a in formal)
        assert slots == [1, 2]
        loser_row = db.get(ReviewAssignment, zhao_id if results[1][0] == "error" else li_id)
        assert loser_row.status == "closed_full"
    finally:
        db.close()

    # 编辑视角：正式任务仍恰好两份
    detail = api(client, "GET", "/api/editor/manuscripts/1", T["editor_chen"]["token"]).json()
    rnd = [r for r in detail["rounds"] if r["id"] == r1][0]
    assert rnd["seat_filled"] == 2


def test_duplicate_accept_is_idempotent_no_third_task(client, T):
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_wang")
    a = pending_assignment(client, T, "rev_wang", r1)
    first = accept(client, T, "rev_wang", a["assignment_id"])
    second = accept(client, T, "rev_wang", a["assignment_id"])
    assert first["accepted_new"] is True
    assert second["accepted_new"] is False
    db = SessionLocal()
    try:
        rows = db.query(ReviewAssignment).filter(ReviewAssignment.round_id == r1).all()
        assert len(rows) == 1  # 同一审稿人只有一条邀约记录
    finally:
        db.close()


def test_timeout_sweep_closes_pending_invitation(client, T):
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_zhao")
    a = pending_assignment(client, T, "rev_zhao", r1)
    # 邀请时限为 5 个模拟日；推进 6 天触发自动超时清扫
    api(client, "POST", "/api/demo/clock/advance", T["chief_zhou"]["token"], json={"days": 6})
    after = api(client, "GET", "/api/reviewer/assignments", T["rev_zhao"]["token"]).json()["assignments"]
    row = [x for x in after if x["assignment_id"] == a["assignment_id"]][0]
    assert row["status"] == "timed_out"
    # 超时后接受被拒
    api(client, "POST", f"/api/reviewer/assignments/{a['assignment_id']}/accept",
        T["rev_zhao"]["token"], expect=409)


def test_editor_can_withdraw_pending_invitation(client, T):
    rv = fix_and_pass_initial(client, T)
    r1 = rv["round_id"]
    invite(client, T, r1, "rev_zhao")
    a = pending_assignment(client, T, "rev_zhao", r1)
    api(client, "POST", f"/api/editor/assignments/{a['assignment_id']}/withdraw",
        T["editor_chen"]["token"], json={"reason": "编辑调整候选"})
    row = api(client, "GET", f"/api/reviewer/assignments/{a['assignment_id']}",
              T["rev_zhao"]["token"]).json()
    assert row["status"] == "withdrawn"
    api(client, "POST", f"/api/reviewer/assignments/{a['assignment_id']}/accept",
        T["rev_zhao"]["token"], expect=409)
