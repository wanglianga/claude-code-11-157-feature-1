"""黄金样例剧本（73 项断言）作为端到端回归。"""
from app.scenario import run_golden_flow


def test_golden_scenario_all_checks_pass(client):
    flow = run_golden_flow(client, log=lambda *_args, **_kw: None)
    failed = [c for c in flow.checks if not c["ok"]]
    assert not failed, f"黄金剧本失败项：{[c['name'] for c in failed]}"
    assert len(flow.checks) >= 70


def test_golden_ends_accepted_with_two_rounds(client):
    flow = run_golden_flow(client, log=lambda *_args, **_kw: None)
    ad = flow.author_detail()
    assert ad["status"] == "accepted"
    assert len(ad["rounds"]) == 2
    assert [d["decision"] for d in ad["decisions"]] == ["minor_revise", "accept"]
    # 作者可见 4 份报告（两轮各两份），且全部为已开放
    assert sum(len(r["reports"]) for r in ad["rounds"]) == 4
