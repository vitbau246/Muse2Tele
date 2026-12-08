# -*- coding: utf-8 -*-
"""Luong ke hoach kenh trong bot (gia lap Telegram, FoxProfile, Muse): de xuat -> the duyet -> duyet -> nho video ->
nhan video -> bo qua video cho qua lau."""
import json
import time

import pytest

import channel_plan
import muse_telebot as mt

ENTRY = {"fanpages": [{"id": "111", "name": "Trang A"}], "tiktok": "tk1", "youtube": "yt1"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    sent, posts, api = [], [], []
    monkeypatch.setattr(channel_plan, "STATE_FILE", tmp_path / "state.json")
    control = tmp_path / "control.json"
    control.write_text(json.dumps({"profiles": ["Muse2"], "reset": [], "videos_per_day": 2,
                                   "fixed": {"Muse2": [{"channel": "tiktok:tk1", "topic": "Thần Y",
                                                        "kind": "longtieng"}]}}), encoding="utf-8")
    real_load = channel_plan.load_control
    monkeypatch.setattr(channel_plan, "load_control", lambda path=None: real_load(control))
    map_file = tmp_path / "post_map.json"
    map_file.write_text(json.dumps({"profiles": {"Muse2": ENTRY}, "channel_topics": {"youtube:yt1": ["cu"]}}),
                        encoding="utf-8")
    monkeypatch.setattr(mt.post_routes, "MAP_FILE", map_file)
    monkeypatch.setattr(mt, "CHANNEL_REQ_DIR", tmp_path / "rebrand_requests")
    monkeypatch.setattr(mt.muse_team, "host_channels", lambda: {"Muse2": ENTRY})
    monkeypatch.setattr(mt, "general_send", lambda text, kb=None: sent.append((text, kb)))
    monkeypatch.setattr(mt, "topic_send", lambda w, text: sent.append((text, None)))
    monkeypatch.setattr(mt, "topics", lambda: {"Muse2": 5})
    monkeypatch.setattr(mt, "team_of_profile", lambda p: None)
    monkeypatch.setattr(mt, "put_job", lambda job: posts.append(job))
    monkeypatch.setattr(mt, "_idle", lambda key: True)
    monkeypatch.setattr(mt, "rebrands", lambda: {})
    monkeypatch.setattr(mt, "plan_drop_team_tasks", lambda p: [])
    monkeypatch.setattr(mt, "plan_stats", lambda p: {})
    monkeypatch.setattr(mt, "trial_events", lambda: [])
    reviews = {}
    monkeypatch.setattr(mt, "trial_reviews", lambda p: reviews)

    def fox(method, path, **kw):
        api.append((method, path, kw.get("json")))
        return {"profiles": {"Muse2": {**ENTRY, "max_per_day": 1}}} if method == "GET" else {}
    monkeypatch.setattr(mt, "fox_api", fox)
    return {"sent": sent, "posts": posts, "api": api, "reviews": reviews, "map": map_file}


def run_jobs(env, monkeypatch):
    """Chay cac viec plan_send dang xep (Muse gia lap nhan tin)."""
    monkeypatch.setattr(mt.muse_sync, "status", lambda b: {})
    monkeypatch.setattr(mt.muse_sync, "chat_browser", lambda c: None)
    monkeypatch.setattr(mt, "muse_free", lambda chat, st: True)
    monkeypatch.setattr(mt.muse_sync, "send", lambda chat, text, seen=None: (True, "ok"))
    monkeypatch.setattr(mt, "relay", lambda *a, **k: None)
    jobs, env["posts"][:] = list(env["posts"]), []
    for job in jobs:
        assert job["kind"] == "plan_send"
        mt.run_plan_send(job)
    return jobs


def test_full_flow(env, monkeypatch):
    chat = {"profile": "Muse2", "key": "Muse2", "tg": "-100/5", "team": None}
    mt.scan_channel_plans([chat])
    rec = mt.plan_records()["Muse2"]
    assert rec["stage"] == "propose" and rec["code"]
    jobs = run_jobs(env, monkeypatch)
    assert jobs[0]["what"] == "propose" and channel_plan.MARK in jobs[0]["text"]
    assert mt.plan_records()["Muse2"]["sends"] == 1
    # Muse tra loi ke hoach
    body = {"channels": [{"channel": "fanpage:111", "topic": "Mèo Cam", "kind": "video", "per_day": 1,
                          "ideas": ["mèo ngủ"]},
                         {"channel": "youtube:yt1", "skip": True}],
            "rebrand": [{"channel": "fanpage:111", "name": "Tiệm Mèo"}]}
    mt.plan_take_text("Muse2", f"{channel_plan.MARK} {rec['code']}\n{json.dumps(body, ensure_ascii=False)}")
    rec = mt.plan_records()["Muse2"]
    assert rec["stage"] == "review" and len(rec["rebrand_props"]) == 1
    card, kb = next((t, k) for t, k in env["sent"] if k is not None)
    assert "Mèo Cam" in card and "Thần Y" in card
    datas = [b.callback_data for row in kb.inline_keyboard for b in row]
    assert f"{mt.PLAN_DATA}ok:Muse2" in datas and f"{mt.PLAN_DATA}rb:Muse2:0" in datas
    assert all(len(d.encode()) <= 64 for d in datas)
    # chu duyet
    ok, _ = mt.plan_approve("Muse2")
    assert ok
    tags = json.loads(env["map"].read_text(encoding="utf-8"))["channel_topics"]
    assert set(tags) == {"fanpage:111", "tiktok:tk1"}  # youtube bo: het tag cu
    assert ("PATCH", "/profiles/Muse2", {"auto_post_fanpage": True, "auto_post_tiktok": True}) in env["api"]
    put = [x for x in env["api"] if x[0] == "PUT"]
    assert put and put[0][2]["profiles"]["Muse2"]["max_per_day"] == 2
    # duyet doi nhan dien -> yeu cau rebrand 1 kenh qua dashboard
    assert mt.plan_rebrand("Muse2", 0) == "Đã gửi yêu cầu đổi nhận diện."
    rb = json.loads(next(mt.CHANNEL_REQ_DIR.glob("fanpage_111.json")).read_text(encoding="utf-8"))
    assert rb["platform"] == "fanpage" and rb["key"] == "111" and rb["topic"] == "Mèo Cam"
    # lam video: nho video dau
    monkeypatch.setattr(channel_plan, "WORK_HOURS", (0, 24))
    mt.scan_channel_plans([chat])
    jobs = run_jobs(env, monkeypatch)
    assert jobs[0]["what"] == "video"
    first = mt.plan_records()["Muse2"]["pending"]
    # Muse nop video -> tinh cho kenh dang cho
    env["reviews"]["7"] = {"profile": "Muse2", "t": time.time() + 1, "status": "cho", "name": "v1.mp4"}
    mt.scan_channel_plans([chat])
    rec = mt.plan_records()["Muse2"]
    day = channel_plan.today()
    assert rec["pending"] is None and rec["days"][day][first["channel"]]["got"] == 1
    # video tiep cho qua lau -> bo qua
    mt.scan_channel_plans([chat])
    run_jobs(env, monkeypatch)
    mt.plan_update("Muse2", lambda r: r["pending"].__setitem__("at", time.time() - channel_plan.VIDEO_GIVEUP_SECONDS - 5))
    mt.scan_channel_plans([])
    rec = mt.plan_records()["Muse2"]
    assert rec["pending"] is None and sum(c.get("skipped", 0) for c in rec["days"][day].values()) == 1
    assert "Kế hoạch kênh" in mt.plan_status_text()
    # chu doi chu de kenh TikTok trong Bang dang bai -> bo kenh khoi ke hoach, khong nho video chu de cu nua
    raw = json.loads(env["map"].read_text(encoding="utf-8"))
    raw["channel_topics"]["tiktok:tk1"] = ["nhac-hoa-hat-moc"]
    env["map"].write_text(json.dumps(raw), encoding="utf-8")
    mt.plan_update("Muse2", lambda r: r.update(days={}, pending={"channel": "tiktok:tk1", "at": time.time()}))
    mt.scan_channel_plans([chat])
    rec = mt.plan_records()["Muse2"]
    assert [i["channel"] for i in rec["plan"]["channels"]] == ["fanpage:111"]
    assert rec["plan"]["skip"][-1]["channel"] == "tiktok:tk1"
    jobs = run_jobs(env, monkeypatch)
    assert [j["extra"]["channel"] for j in jobs if j["what"] == "video"] == ["fanpage:111"]
    assert any("Thần Y" in t and "bỏ kênh khỏi kế hoạch" in t for t, _ in env["sent"])


def test_removed_from_list_pauses_and_resumes(env, monkeypatch):
    mt.scan_channel_plans([])
    assert mt.plan_records()["Muse2"]["stage"] == "propose"
    real = channel_plan.load_control
    monkeypatch.setattr(channel_plan, "load_control", lambda path=None: {**real(), "profiles": []})
    mt.scan_channel_plans([])
    assert mt.plan_records()["Muse2"]["stage"] == "paused"
    monkeypatch.setattr(channel_plan, "load_control", real)
    mt.scan_channel_plans([])
    assert mt.plan_records()["Muse2"]["stage"] == "propose"
