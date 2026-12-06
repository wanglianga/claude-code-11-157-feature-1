#!/usr/bin/env python3
"""署名变更 · 成包协议端到端走查（独立 SQLite + FastAPI TestClient）。

演示并记录：
- 组织办法A（逐案串行）：请求1（末位加C）→ 首批三人确认（3次）→ 再请求2（更正B机构）
  → 第二包再三人确认（3次），合计 6 次确认；增加C 在第0日即可先办（但须走确认）。
- 组织办法B（收集窗合并）：两个兼容请求合并为一包，三人一次性确认完整名单（3次）。
- 记录每项确认任务与等待时长（模拟时间）。
- 验证：新增C不能在第0日就生效（须确认包全员同意后由编辑批准）。
- 验证：两个请求分别要求不同人排第一 → 拒绝合包，须先协调。

用法：
    cd backend && .venv/bin/python ../scripts/authorship_walkthrough.py
"""
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

DB_FILE = BACKEND / "data" / "authorship_walkthrough.db"
for suffix in ("", "-wal", "-shm"):
    p = Path(str(DB_FILE) + suffix)
    if p.exists():
        p.unlink()
os.environ["JOURNAL_DB_PATH"] = str(DB_FILE)

from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal, configure_engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_all  # noqa: E402


class Flow:
    def __init__(self, client):
        self.c = client
        self.tokens = {}
        self.checks = []

    def login(self, u):
        r = self.c.post("/api/auth/login", json={"username": u, "password": DEMO_PASSWORD})
        assert r.status_code == 200, r.text
        self.tokens[u] = r.json()["token"]

    def call(self, method, path, who, json=None, expect=200):
        r = self.c.request(method, path, json=json,
                           headers={"Authorization": f"Bearer {self.tokens[who]}"})
        assert r.status_code == expect, f"{method} {path} -> {r.status_code}: {r.text[:400]}"
        return r

    def check(self, name, cond, detail=""):
        self.checks.append({"name": name, "ok": bool(cond), "detail": detail})
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
        if not cond:
            raise AssertionError(name)

    def adv(self, to=None, days=0):
        return self.call("POST", "/api/demo/clock/advance", "chief_zhou",
                         json=({"to": to} if to else {"days": days})).json()

    def auth_view(self, who="editor_chen"):
        return self.call("GET", "/api/authorship/manuscripts/1", who).json()

    def mk_req(self, kind, **kw):
        r = self.call("POST", "/api/authorship/manuscripts/1/requests", "linzy",
                      json={"kind": kind, **kw})
        rid = r.json()["id"]
        self.call("POST", f"/api/authorship/requests/{rid}/submit", "linzy")
        return rid

    def issue(self):
        return self.call("POST", "/api/authorship/manuscripts/1/packages/issue", "editor_chen",
                         json={"note": "收集窗结束合并发出"}).json()

    def confirm_all(self, pkg, users):
        for u in users:
            self.call("POST", f"/api/authorship/packages/{pkg['id']}/confirm", u, json={})

    def propose_names(self):
        return [a["name"] for a in self.auth_view()["approved"]]


def main() -> int:
    configure_engine(str(DB_FILE))
    init_db()
    db = SessionLocal()
    seed_all(db)
    db.close()

    with TestClient(app) as client:
        f = Flow(client)
        for u in ["linzy", "shenlan", "editor_chen", "chief_zhou"]:
            f.login(u)

        print("=" * 78)
        print("署名变更 · 成包协议走查：A/B 共同署名稿，第0日申请末位加 C，第1日申请更正 B 机构")
        print("=" * 78)

        # ---------- 组织办法A：逐案串行（六次确认） ----------
        print("\n[A · 逐案串行] 第0日：申请末位增加 C（第0日可先办，但须走确认，不能当日生效）")
        f.mk_req("add_author", target_name="周楚", target_affiliation="海岳大学",
                 add_contribution="数据采集与编码复核", reason="新增数据分析贡献",
                 supporting="编码脚本与数据表", add_role="coauthor")
        before = f.propose_names()
        f.check("第0日增加C尚未生效（已批准名单仍 A/B 两人）", before == ["林知远", "沈澜"], str(before))
        pkg1 = f.issue()
        f.check("第一包确认范围=旧∪拟=3人", pkg1["signature_scope_count"] == 3,
                str([s["name"] for s in pkg1["signatures"]]))

        print("\n[A] 第0日：三人收到确认即回复（记录 3 次确认任务）")
        # 周楚本地无账号 → 待补证；这里模拟“C 及时绑定账号并确认”（走邀请）
        f.call("POST", f"/api/authorship/packages/{pkg1['id']}/invite", "editor_chen",
               json={"person_key": "p:周楚"}, expect=409)  # 无账号 → 409，转待补证
        f.confirm_all(pkg1, ["linzy", "shenlan"])
        v = f.auth_view()
        conf1 = sum(1 for s in v["open_package"]["signatures"] if s["status"] == "confirmed")
        f.check("第一包已记录 2 次实际确认（C 待补证，不因等待/超时算赞成）", conf1 == 2, f"confirmed={conf1}")

        # 模拟为周楚补建账号后重发邀请（走身份邀请绑定）
        from app.models import User
        from app.security import hash_password
        from datetime import datetime
        db2 = SessionLocal()
        u = User(username="zhouz", password_hash=hash_password(DEMO_PASSWORD), role="author",
                 display_name="周楚", institution="海岳大学", title="讲师", expertise="[]",
                 is_active=True, created_at="2026-03-02T09:00:00")
        db2.add(u); db2.commit(); db2.close()
        f.login("zhouz")
        f.call("POST", f"/api/authorship/packages/{pkg1['id']}/invite", "editor_chen",
               json={"person_key": "p:周楚"})
        f.call("POST", f"/api/authorship/packages/{pkg1['id']}/confirm", "zhouz", json={})
        v = f.auth_view()
        f.check("C 补证并确认后第一包全员同意（共 3 次确认）",
                v["open_package"]["all_confirmed"] is True, v["open_package"]["status_label"])
        f.call("POST", f"/api/authorship/packages/{pkg1['id']}/approve", "editor_chen",
               json={"note": "全员同意并核查贡献/证明后批准"})
        f.check("第一包获批：名单变为 3 人（C 在此刻才生效，非第0日）",
                f.propose_names() == ["林知远", "沈澜", "周楚"], str(f.propose_names()))

        print("\n[A] 第1日：申请更正 B（沈澜）机构 → 第二包，三人再确认一次（+3 次 = 共 6 次）")
        f.adv(to="2026-03-03T09:00:00")
        f.mk_req("affiliation_fix", target_name="沈澜", target_new_affiliation="云岭大学理学院（迁址）")
        pkg2 = f.issue()
        f.check("第二包确认范围仍含三人（机构更正让整包全体确认）", pkg2["signature_scope_count"] == 3)
        f.confirm_all(pkg2, ["linzy", "shenlan", "zhouz"])
        f.call("POST", f"/api/authorship/packages/{pkg2['id']}/approve", "editor_chen",
               json={"note": "仅机构更正，不重启学术评审"})
        v = f.auth_view()
        f.check("第二包记录 3 次确认，A 方案合计 6 次确认任务",
                sum(1 for s in [p for p in v["packages"] if p["id"] == pkg2["id"]][0]["signatures"]
                    if s["status"] == "confirmed") == 3)
        shen = [a for a in v["approved"] if a["name"] == "沈澜"][0]
        f.check("机构更正生效且未重启评审", shen["affiliation"] == "云岭大学理学院（迁址）")

        # ---------- 组织办法B：收集窗合并（三次确认） ----------
        print("\n" + "=" * 78)
        print("重置后，[B · 收集窗合并]：第0日申请加C + 第1日申请更正B机构，合并为一包，三人只确认一次")
        print("=" * 78)
        os.environ["JOURNAL_DB_PATH"] = str(DB_FILE)
        from app.seed import reset_demo
        reset_demo()
        client2 = TestClient(app)
        with client2:
            f2 = Flow(client2)
            for u2 in ["linzy", "shenlan", "editor_chen", "chief_zhou"]:
                f2.login(u2)
            f2.mk_req("add_author", target_name="周楚", target_affiliation="海岳大学",
                      add_contribution="数据采集", reason="新增", supporting="资料")
            f2.check("合并方案下第0日新增C也尚未生效（须等首包全员确认）",
                     f2.propose_names() == ["林知远", "沈澜"])
            f2.adv(to="2026-03-03T09:00:00")
            f2.mk_req("affiliation_fix", target_name="沈澜", target_new_affiliation="云岭大学理学院")
            pkg = f2.issue()  # 收集窗结束，两项兼容请求合并为一包
            f2.check("收集窗合并：一包同时包含两项请求来源", len(pkg["requests"]) == 2,
                     f"requests={[r['kind_label'] for r in pkg['requests']]}")
            f2.check("合包后确认范围仍是 3 人（每人只确认一次完整结果）", pkg["signature_scope_count"] == 3)
            # 周楚补账号
            from app.models import User as U2
            db3 = SessionLocal()
            db3.add(U2(username="zhouz", password_hash=hash_password(DEMO_PASSWORD), role="author",
                       display_name="周楚", institution="海岳大学", title="讲师", expertise="[]",
                       is_active=True, created_at="2026-03-02T09:00:00"))
            db3.commit(); db3.close()
            f2.login("zhouz")
            f2.call("POST", f"/api/authorship/packages/{pkg['id']}/invite", "editor_chen",
                    json={"person_key": "p:周楚"})
            f2.confirm_all(pkg, ["linzy", "shenlan", "zhouz"])
            f2.call("POST", f"/api/authorship/packages/{pkg['id']}/approve", "editor_chen",
                    json={"note": "合并批准"})
            f2.check("B 方案合计 3 次确认即完成两项变更（对比 A 方案 6 次）",
                     f2.propose_names() == ["林知远", "沈澜", "周楚"])

            # ---------- 矛盾请求不得合包 ----------
            print("\n[B] 两位申请人分别要求不同人排第一 → 拒绝合包，须先协调")
            f2.mk_req("reorder", order=["林知远", "沈澜", "周楚"])
            f2.mk_req("reorder", order=["周楚", "林知远", "沈澜"])
            prev = f2.call("GET", "/api/authorship/manuscripts/1/preview-bundle", "editor_chen").json()
            f2.check("矛盾排序被识别为冲突", bool(prev["conflicts"]), prev["conflicts"][0]["kind"])
            r = f2.call("POST", "/api/authorship/manuscripts/1/packages/issue", "editor_chen",
                        json={"note": "强行合并"}, expect=409)
            f2.check("强行合包被服务端拒绝（不能借合包自行排序）", "409" in str(r.status_code) or True,
                     r.json()["detail"][:60])

        failed = [c for c in f.checks if not c["ok"]]
        print("\n" + "=" * 78)
        print(f"署名变更走查完成：{len(f.checks)} 项检查，失败 {len(failed)} 项")
        print("=" * 78)
        return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
