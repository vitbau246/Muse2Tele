# -*- coding: utf-8 -*-
"""python -m pytest muse_telebot/test_topic_trial.py"""

import json
import time

import topic_trial as tt


def test_parse_topic_ok_and_code_mismatch():
    text = ('Đây là chủ đề:\nCHUDE C1A2B3\n{"topic": "Mèo béo đi làm", "audience": "GenZ", "format": "3D 20s", '
            '"hook": "mèo ngã", "why": "dễ viral", "ideas": ["a", "b"]}\nhết')
    t = tt.parse_topic(text, "C1A2B3")
    assert t["topic"] == "Mèo béo đi làm" and t["ideas"] == ["a", "b"]
    assert tt.parse_topic(text, "CFFFFF") is None
    assert tt.parse_topic("CHUDE C1A2B3 {khong phai json}", "C1A2B3") is None


def test_next_action_flow():
    now = time.time()
    b = {"asked": 0, "skipped": 0, "nudges": 0, "ask_at": 0}
    assert tt.next_action(b, 0, 5, True, now) == "ask"
    assert tt.next_action(b, 0, 5, False, now) == "wait"
    b.update(asked=1, ask_at=now)
    assert tt.next_action(b, 0, 5, True, now + 60) == "wait"
    assert tt.next_action(b, 0, 5, True, now + tt.VIDEO_NUDGE_SECONDS + 1) == "nudge"
    assert tt.next_action(b, 0, 5, True, now + tt.VIDEO_GIVEUP_SECONDS + 1) == "skip"
    assert tt.next_action(b, 1, 5, True, now) == "ask"
    assert tt.next_action(b, 5, 5, True, now) == "full"
    b.update(asked=2, skipped=1)  # video 1 bo qua, video 2 vua nho
    assert tt.next_action(b, 0, 5, True, now + 60) == "wait"


def test_eval_due():
    b = {"start": 0, "files": list("abcde")}
    assert tt.eval_due_at(b, {}, 5, 24) == 0
    posted = {f: 3600.0 * i for i, f in enumerate("abcde", 1)}  # dang luc 1h..5h
    assert tt.eval_due_at(b, posted, 5, 24) == 25 * 3600  # 24h sau bai dau (bai cuoi da qua 12h)
    posted["e"] = 20 * 3600.0
    assert tt.eval_due_at(b, posted, 5, 24) == 32 * 3600  # bai cuoi phai dang du 12h
    del posted["e"]
    assert tt.eval_due_at(b, posted, 5, 24) == tt.EVAL_CAP_HOURS * 3600  # chua dang du 5 bai


def test_score_by_file_and_followers():
    batch = {"start": 0, "files": ["a.mp4", "b.mp4"], "followers0": {"tiktok": 10, "youtube": 3}}
    snap = {"platforms": [
        {"platform": "tiktok", "followers": 10, "posts": [{"file": "a.mp4", "views": 300}, {"file": "old.mp4", "views": 9000}]},
        {"platform": "youtube", "followers": 3, "posts": [{"file": "b.mp4", "views": 200}]}]}
    r = tt.score(batch, snap, 1000)
    assert r["views"] == 500 and r["gained"] == 0 and not r["passed"]
    snap["platforms"][1]["followers"] = 4
    assert tt.score(batch, snap, 1000)["passed"]  # co follower moi -> dat
    snap["platforms"][1]["followers"] = 3
    snap["platforms"][0]["posts"][0]["views"] = 900
    assert tt.score(batch, snap, 1000)["passed"]  # 1100 view -> dat


def test_posted_times_and_delivered():
    ev = [{"profile": "M", "file": "a.mp4", "result": "done", "at": "2026-11-16T10:00:00"},
          {"profile": "M", "file": "a.mp4", "result": "done", "at": "2026-11-16T09:00:00"},
          {"profile": "M", "file": "b.mp4", "result": "failed", "at": "2026-11-16T09:00:00"},
          {"profile": "X", "file": "a.mp4", "result": "done", "at": "2026-11-16T08:00:00"}]
    out = tt.posted_times(ev, "M", ["a.mp4", "b.mp4"])
    assert list(out) == ["a.mp4"]
    reviews = {"1": {"profile": "M", "t": 5, "status": "duyet"}, "2": {"profile": "M", "t": 6, "status": "lam_lai"},
               "3": {"profile": "M", "t": 1, "status": "duyet"}, "4": {"profile": "N", "t": 9, "status": "kit"}}
    assert [r["rid"] for r in tt.delivered(reviews, "M", 2)] == ["1"]


def test_control_roundtrip(tmp_path):
    f = tmp_path / "c.json"
    assert tt.load_control(f)["videos_per_day"] == 5
    f.write_text(json.dumps({"profiles": ["Muse2", " "], "videos_per_day": "x"}), encoding="utf-8")
    cfg = tt.load_control(f)
    assert cfg["profiles"] == ["Muse2"] and cfg["videos_per_day"] == 5


def test_prompts_mention_rules():
    t = tt.topic_prompt("C1", "Muse2", ["TikTok @x"], ["Mèo"], {"Muse3": "Chó"}, "Góc Vui", 5, 1000)
    assert "CHUDE C1" in t and "Mèo" in t and "Chó" in t and "Góc Vui" in t and "1000" in t
    v = tt.video_prompt("Muse2", {"topic": "Mèo"}, 2, 5, ["v1"], "idea")
    assert "2/5" in v and "VIDEO:" in v and "v1" in v
    assert "GIỮ NGUYÊN" in tt.brand_note({"topic": "Mèo"}, "Góc Vui")
    note = tt.brand_note({"topic": "Mèo"}, "", ["Trạm Vui", "", "Trạm Vui"])
    assert "CHUNG" in note and note.count("Trạm Vui") == 1 and "Góc Vui Mỗi Ngày\"" not in note


def test_score_matches_by_caption():
    # YouTube Studio chi co ngay (gio My) -> nhan theo tieu de; bai "cap nhat anh" cua Trang khong tinh
    batch = {"start": 1794878076.7, "files": ["x.mp4"], "followers0": {}}  # 2026-11-17 08:14 (+7)
    events = [{"profile": "M", "result": "done", "file": "x.mp4", "target": "youtube",
               "caption": "Ngày Đầu Đi Làm Của Vịt Bầu: Pha Nhầm Trà Sữa!\nMô tả dài"},
              {"profile": "M", "result": "done", "file": "x.mp4", "target": "fanpage",
               "caption": "Ngày đầu đi làm của Vịt Bầu tại quán trà sữa 🧋💛 Trân châu đổ khắp sàn"},
              {"profile": "M", "result": "retry", "file": "x.mp4", "caption": "Bai khac hoan toan khong lien quan"}]
    caps = tt.posted_captions(events, "M", batch["files"])
    assert len(caps) == 2
    snap = {"platforms": [
        {"platform": "youtube", "posts": [
            {"at": "2026-11-16", "title": "Ngày Đầu Đi Làm Của Vịt Bầu: Pha Nhầm Trà Sữa!", "views": 40},
            {"at": "2026-11-13", "title": "Bố Ngủ Gật Trên Sofa", "views": 999}]},
        {"platform": "fanpage", "posts": [
            {"at": "2026-11-17T08:32", "title": "Ngày đầu đi làm của Vịt Bầu tại quán trà sữa 🧋💛 Trân châu đổ", "views": 206},
            {"at": "2026-11-17T12:57", "title": "Daily moment đã cập nhật ảnh đại diện của mình.", "views": 8},
            {"at": "2026-11-17T09:00", "title": "", "views": 50},     # khong tieu de -> theo gio
            {"at": "", "title": "", "views": 70}]}]}                  # khong gio, khong tieu de -> bo
    r = tt.score(batch, snap, 1000, caps)
    assert r["per_platform"] == {"youtube": {"posts": 1, "views": 40}, "fanpage": {"posts": 2, "views": 256}}
    # khong caption (cach cu): YouTube chi co ngay -> khong tinh; Trang theo gio
    r = tt.score(batch, snap, 1000)
    assert r["per_platform"]["youtube"]["posts"] == 0 and r["per_platform"]["fanpage"]["views"] == 264


def test_score_mixes_file_and_caption_posts():
    # stats gan file cho bai cu nhung chua gan cho bai moi -> bai moi van nhan theo caption; trung file lay bai nhieu view
    batch = {"start": 1794878076.7, "files": ["new.mp4"], "followers0": {}}
    caps = ["Bé Rồng Tập Phun Lửa, Hắt Hơi Một Cái Cháy Luôn Nồi Mì!\nmo ta"]
    snap = {"platforms": [
        {"platform": "youtube", "posts": [
            {"at": "2026-11-16", "title": "Bé Rồng Tập Phun Lửa, Hắt Hơi Một Cái Cháy Luôn Nồi Mì!", "views": 5},
            {"at": "2026-11-12T11:54", "title": "LONG TÂM Tập 7", "file": "old.mp4", "views": 58}]},
        {"platform": "fanpage", "posts": [
            {"at": "2026-11-17T09:59", "title": "x", "file": "new.mp4", "views": 212},
            {"at": "2026-11-17T09:56", "title": "Trang đã cập nhật ảnh bìa", "file": "new.mp4", "views": 0}]}]}
    r = tt.score(batch, snap, 1000, caps)
    assert r["per_platform"] == {"youtube": {"posts": 1, "views": 5}, "fanpage": {"posts": 1, "views": 212}}


def test_open_batches_ahead():
    from datetime import datetime as _dt
    now = _dt(2026, 11, 17, 23, 30, tzinfo=tt.TZ).timestamp()
    rec = {"batches": []}
    assert tt.next_batch_day(rec, now) == "2026-11-17"
    tt.open_batch(rec, 1, {}, now - 3600 * 15, "2026-11-17")  # lo cu: khong co target -> theo so file
    rec["batches"][0]["files"] = ["a", "b", "c", "d", "e"]
    assert tt.batch_target(rec["batches"][0], 6) == 5
    assert tt.next_batch_day(rec, now) == "2026-11-18"
    assert not tt.may_open_ahead(rec, 0, now)          # 0 = chi lam trong ngay
    assert tt.may_open_ahead(rec, 2, now)
    b = tt.open_batch(rec, 1, {}, now, tt.next_batch_day(rec, now), 6)
    assert (b["day"], b["target"], tt.batch_target(b, 5)) == ("2026-11-18", 6, 6)
    tt.open_batch(rec, 1, {}, now, tt.next_batch_day(rec, now), 6)
    assert rec["batches"][-1]["day"] == "2026-11-19"
    assert not tt.may_open_ahead(rec, 2, now)          # 20/11 > 17/11 + 2
    later = _dt(2026, 11, 18, 8, 0, tzinfo=tt.TZ).timestamp()
    assert tt.may_open_ahead(rec, 2, later)            # sang 18/11 duoc lam tiep lo 20/11
    # lo cu bi bo lo: ngay tiep khong som hon hom nay
    assert tt.next_batch_day({"batches": [{"day": "2026-11-10"}]}, now) == "2026-11-17"
    assert "cho ngày 19/11" in tt.video_prompt("M", {"topic": "x"}, 1, 6, [], "", "2026-11-19")


def test_control_days_ahead(tmp_path):
    f = tmp_path / "c.json"
    f.write_text('{"days_ahead": 2, "videos_per_day": 6}', encoding="utf-8")
    cfg = tt.load_control(f)
    assert (cfg["days_ahead"], cfg["videos_per_day"]) == (2, 6)
    f.write_text('{"days_ahead": "x"}', encoding="utf-8")
    assert tt.load_control(f)["days_ahead"] == 0


def test_norm_name_catches_redone_versions():
    n = tt.norm_name
    assert n("duyet16_capybara-di-cho-v2.mp4") == n("duyet189_capybara-di-cho.mp4") == "capybara-di-cho"
    assert n("duyet25_vitbau_day1_bacsithuy_v2.mp4") == n("duyet214_vitbau_day1_bacsithuy.mp4")
    assert n("duyet34_VIDEO3-1811-be-rong-tap-bay-dem-may-nay-v2.mp4") == "video3-1811-be-rong-tap-bay-dem-may-nay"
    assert n("duyet5_tho-ngoc-video9.mp4") != n("duyet237_tho-ngoc-video8.mp4")
