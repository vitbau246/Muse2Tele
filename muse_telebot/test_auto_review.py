"""Tu duyet dang theo chu de / tag (auto_review + the duyet / /tuduyet trong muse_telebot)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

import auto_review as ar
import muse_telebot as mt

GOOD = {"duration": 45.0, "width": 1080, "height": 1920, "fps": 30.0, "audio": True, "mean_db": -20.0}
KIT = {"topic": "Long Tâm", "title": "Tập 9", "hashtags": ["#LongTam", "#rong", "#hoathinh"]}


def test_mau_chuan_hoa():
    assert ar.norm_pattern("Long Tâm *") == "long-tam*"
    assert ar.norm_pattern("#Long Tâm") == "#longtam"
    assert ar.norm_pattern("*") == "*"


def test_khop_mo_rong_thu_hep():
    rules = {}
    r = ar.new_rule(rules, "Muse9", "Long Tâm", ["Long Tâm"])
    assert ar.matches(r, "Muse9", "long tâm", [])
    assert not ar.matches(r, "Muse9", "Long Tâm tập 2", [])
    assert not ar.matches(r, "Muse2", "Long Tâm", [])          # quy tac rieng profile
    ar.edit_rule(r, "them", ["long-tam*"])                       # mo rong
    assert ar.matches(r, "Muse9", "Long Tâm tập 2", [])
    ar.edit_rule(r, "them", ["#rong"])                           # mo rong theo hashtag
    assert ar.matches(r, "Muse9", "Chuyện khác", ["#Rồng"])
    ar.edit_rule(r, "tru", ["*-review"])                         # thu hep
    assert not ar.matches(r, "Muse9", "Long Tâm review", [])
    ar.edit_rule(r, "profile", ["*"])
    assert ar.matches(r, "Muse2", "Long Tâm", [])
    ar.edit_rule(r, "tat", [])
    assert not ar.matches(r, "Muse9", "Long Tâm", [])
    with pytest.raises(ValueError):
        ar.edit_rule(r, "bo", r["match"])                        # khong duoc bo het mau


def test_quy_tac_rieng_uu_tien_quy_tac_chung():
    rules = {}
    ar.new_rule(rules, "*", "mọi thứ", ["*"], min_score=6)
    own = ar.new_rule(rules, "Muse9", "Long Tâm", ["long-tam"], min_score=9)
    assert ar.find_rule(rules, "Muse9", "Long Tâm")["id"] == own["id"]
    assert ar.find_rule(rules, "Muse2", "Mèo")["min"] == 6
    assert ar.find_rule(rules, "Muse1", "")["min"] == 6          # "*" khop ca video khong ghi chu de
    assert not ar.matches(own, "Muse9", "", [])


def test_diem_bot():
    assert ar.score(GOOD, [], True, KIT) == (10, [])
    assert ar.score(GOOD, [], False, KIT)[0] == 0
    assert ar.score(GOOD, [(0, 1)], True, KIT)[0] == 0
    assert ar.score(GOOD, [], True, KIT, "trùng tên video đã duyệt #3")[0] == 0
    low = dict(GOOD, width=540, height=960, duration=5.0)
    sc, why = ar.score(low, [], True, {"topic": "x", "hashtags": []})
    assert sc == 10 - 3 - 3 - 1 and len(why) == 3
    # quy chuan q3: 20 giay, 1080p, doc
    sc, why = ar.score(dict(GOOD, duration=15.0), [], True, KIT)
    assert sc == 8 and "chuẩn tối thiểu 20 giây" in why[0]
    sc, why = ar.score(dict(GOOD, width=720, height=1280), [], True, KIT)
    assert sc == 8 and "dưới 1080p" in why[0]
    sc, why = ar.score(dict(GOOD, width=1920, height=1080), [], True, KIT)
    assert sc == 8 and "video ngang" in why[0]
    assert ar.score(dict(GOOD, width=1440, height=2560, duration=20.0), [], True, KIT) == (10, [])
    assert ar.DEFAULT_MIN == 10
    assert ar.score({}, [], False, KIT)[0] == 0


@pytest.fixture
def card_env(tmp_path, monkeypatch):
    state = {"post_reviews": {}}
    monkeypatch.setattr(mt.post_routes, "MAP_FILE", tmp_path / "post_map.json")
    monkeypatch.setattr(mt, "load_state", lambda tid=None: state)
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    folder = tmp_path / "Muse9"
    folder.mkdir()
    video = folder / "long-tam-tap-9.mp4"
    video.write_bytes(b"v")
    review = folder / "long-tam-tap-9.review.json"
    review.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(mt.post_kit, "review_path", lambda v: review)
    monkeypatch.setattr(mt.post_kit, "read_review", lambda v: {} if review.exists() else None)
    monkeypatch.setattr(mt.post_kit, "load_kit", lambda v: dict(KIT))
    monkeypatch.setattr(mt.post_kit, "missing", lambda v, k: [])
    monkeypatch.setattr(mt, "review_targets", lambda p: (["tiktok"], ["TikTok"]))
    monkeypatch.setattr(mt, "trial_active", lambda p: False)
    monkeypatch.setattr(mt, "review_card_where", lambda rec, p: (-100, 5))
    monkeypatch.setattr(mt.video_sample, "probe", lambda v: dict(GOOD))
    monkeypatch.setattr(mt.video_sample, "blank_spans", lambda v: [])
    sent = []

    class Bot:
        def send_message(self, chat, text, **kw):
            sent.append((text, kw.get("reply_markup")))
            return SimpleNamespace(message_id=77)

        def send_media_group(self, *a, **k):
            return [SimpleNamespace(message_id=1)]

        def edit_message_reply_markup(self, *a, **k):
            sent.append(("edit", a))

        def send_video(self, *a, **k):
            pass
    monkeypatch.setattr(mt, "bot", Bot())
    monkeypatch.setattr(mt.post_kit, "covers", lambda v: [])
    monkeypatch.setattr(mt, "review_card_text", lambda *a, **k: "THE DUYET")
    monkeypatch.setattr(mt, "spawn", lambda fn, *a, **k: fn(*a))
    monkeypatch.setattr(mt, "review_chat", lambda rec: {"profile": "Muse9", "key": "Muse9", "tg": "-100/5"})
    monkeypatch.setattr(mt, "put_job", lambda job: sent.append(("job", job)))
    return state, video, review, sent


def test_khong_quy_tac_thi_gui_the_co_nut_chu_de(card_env):
    state, video, review, sent = card_env
    mt.review_card_send("", video, "k")
    text, kb = next(x for x in sent if x[0] == "THE DUYET")
    assert text == "THE DUYET" and any("tự duyệt chủ đề" in b.text for row in kb.keyboard for b in row)
    assert review.exists() and state["post_reviews"]["1"]["status"] == "cho_duyet"


def test_co_quy_tac_du_diem_thi_tu_duyet(card_env):
    state, video, review, sent = card_env
    mt.auto_rules_update(lambda rules: ar.new_rule(rules, "Muse9", "Long Tâm", ["long-tam*"]))
    mt.review_card_send("", video, "k")
    assert not review.exists()
    rec = state["post_reviews"]["1"]
    assert rec["status"] == "duyet" and rec["decided"] == "auto:A1" and state["auto_counts"]["A1"] == 1
    assert "Tự duyệt" in sent[-1][0]


def test_co_quy_tac_thieu_diem_thi_van_gui_the(card_env, monkeypatch):
    state, video, review, sent = card_env
    mt.auto_rules_update(lambda rules: ar.new_rule(rules, "Muse9", "Long Tâm", ["long-tam"], min_score=9))
    monkeypatch.setattr(mt.video_sample, "probe", lambda v: dict(GOOD, width=540, height=960))  # 7 diem (duoi 720p: -3)
    mt.review_card_send("", video, "k")
    card = next(x[0] for x in sent if x[0] != "job")
    assert review.exists() and "chưa tự duyệt" in card and "7/10" in card


def test_nut_duyet_tao_quy_tac_va_quet_the_cho(card_env, monkeypatch):
    state, video, review, sent = card_env
    other = video.with_name("long-tam-tap-10.mp4")
    other.write_bytes(b"v")
    state["post_reviews"] = {"5": {"profile": "Muse9", "name": video.name, "dest": str(video), "status": "cho_duyet"},
                             "6": {"profile": "Muse9", "name": other.name, "dest": str(other), "status": "cho_duyet",
                                   "card": 99}}
    reviews_left = {str(other)}
    monkeypatch.setattr(mt.post_kit, "read_review", lambda v: {} if str(v) in reviews_left else None)
    monkeypatch.setattr(mt.post_kit, "review_path", lambda v: Path(str(v) + ".review"))
    monkeypatch.setattr(mt.post_control, "autopost_status", lambda: {"running": True})
    replies = []
    monkeypatch.setattr(mt.bot, "answer_callback_query", lambda *a, **k: None, raising=False)
    monkeypatch.setattr(mt.bot, "reply_to", lambda m, text, **k: replies.append(text), raising=False)
    monkeypatch.setattr(mt, "_drop_buttons", lambda m: None)
    c = SimpleNamespace(id="1", message=SimpleNamespace(chat=SimpleNamespace(id=-100), message_id=1))
    mt.review_card_decide(c, "gt", "5")
    assert state["post_reviews"]["5"]["status"] == "duyet"
    assert list(mt.auto_rules()) == ["A1"] and "Đã bật tự duyệt" in replies[-1]
    assert state["post_reviews"]["6"]["status"] == "duyet"           # the dang cho cung chu de: tu duyet luon
    assert ("edit", (-100, 99)) in [s for s in sent if s[0] == "edit"]


def test_lenh_tuduyet(card_env, monkeypatch):
    state, video, review, sent = card_env
    replies = []
    monkeypatch.setattr(mt.bot, "reply_to", lambda m, text, **k: replies.append(text), raising=False)

    def run(text):
        mt.tuduyet_command(SimpleNamespace(text=text))
        return replies[-1]
    assert "chưa có quy tắc" in run("/tuduyet")
    assert "A1" in run("/tuduyet moi Muse9 long-tam*")
    assert "#longtam" in run("/tuduyet A1 them #LongTam")
    assert "9" in run("/tuduyet a1 diem 9") and mt.auto_rules()["A1"]["min"] == 9
    assert "trừ" in run("/tuduyet A1 tru *-review")
    assert "Không có quy tắc" in run("/tuduyet A7 tat")
    assert "Đã xoá" in run("/tuduyet A1 xoa") and not mt.auto_rules()


def test_quy_tac_luu_trong_bang_dang_bai_giu_khoa_khac(card_env, tmp_path):
    path = tmp_path / "post_map.json"
    path.write_text('{"profiles": {"Muse9": {}}, "channel_topics": {"tiktok:a": ["long-tam*"]}}', encoding="utf-8")
    mt.auto_rules_update(lambda rules: ar.new_rule(rules, "Muse9", "Long Tâm", ["long-tam"]))
    import json
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["profiles"] == {"Muse9": {}} and raw["channel_topics"] == {"tiktok:a": ["long-tam*"]}
    assert raw["auto_rules"][0]["id"] == "A1" and "count" not in raw["auto_rules"][0]


def test_tag_kenh_dang_mau_dinh_tuyen_rong_hon():
    tags = {"channels": {"tiktok:acc": ["long-tam*"], "youtube:Chan": ["meo"]}, "off": {}}
    assert mt.post_routes.tag_key("Long Tâm *") == "long-tam*"
    assert mt.post_routes.tag_hit("long-tam*", "long-tam-tap-2")
    assert not mt.post_routes.tag_hit("long-tam*", "meo")
    assert mt.post_routes.tag_hit("meo", "meo") and not mt.post_routes.tag_hit("meo", "meo-cam")
    profiles = {"Muse9": {"tiktok": "acc", "youtube": "Chan", "fanpages": []}}
    state, found = mt.post_routes.topic_route(profiles, tags, "Muse9", "Long Tâm tập 2", ["tiktok", "youtube"])
    assert state == "tags" and found


def test_chuyen_quy_tac_tu_state_sang_bang_dang_bai(card_env):
    state, video, review, sent = card_env
    state["auto_rules"] = {"A1": {"id": "A1", "profile": "Muse1", "label": "Phim ngắn", "match": ["phim-ngan"],
                                  "exclude": [], "min": 8, "on": True, "at": 1.0, "count": 1, "last": 2.0}}
    mt.auto_rules_migrate()
    rules = mt.auto_rules()
    assert list(rules) == ["A1"] and rules["A1"]["match"] == ["phim-ngan"] and rules["A1"]["count"] == 1
    assert "auto_rules" not in state and state["auto_counts"] == {"A1": 1}
    raw = mt.post_routes.load_auto_rules()
    assert "count" not in raw[0] and "last" not in raw[0]


def test_khong_tu_duyet_the_chu_vua_duyet(card_env):
    state, video, review, sent = card_env
    state["post_reviews"] = {"9": {"profile": "Muse9", "name": video.name, "status": "duyet", "decided": "go"}}
    rule = mt.auto_rules_update(lambda rules: dict(ar.new_rule(rules, "Muse9", "Long Tâm", ["long-tam*"])))
    mt.review_auto_approve("9", state["post_reviews"]["9"], video, KIT, rule, 10, [], ["TikTok"], card=(-100, 5))
    assert state["post_reviews"]["9"]["decided"] == "go" and not sent and review.exists()
    assert not state.get("auto_counts")


def muse_jobs(sent):
    return [x[1] for x in sent if x[0] == "job"]


def test_the_duyet_tay_bao_muse_dang_cho_kem_diem(card_env, monkeypatch):
    state, video, review, sent = card_env
    mt.auto_rules_update(lambda rules: ar.new_rule(rules, "Muse9", "Long Tâm", ["long-tam"], min_score=9))
    monkeypatch.setattr(mt.video_sample, "probe", lambda v: dict(GOOD, width=540, height=960))
    mt.review_card_send("", video, "k")
    jobs = muse_jobs(sent)
    assert len(jobs) == 1 and jobs[0]["kind"] == "ask" and jobs[0]["chat"]["key"] == "Muse9"
    text = jobs[0]["text"]
    assert "CHƯA ĐĂNG" in text and "#1" in text and "7/10" in text and "A1" in text and "720p" in text
    assert state["post_reviews"]["1"]["muse_told"]
    mt.review_tell_muse("1", state["post_reviews"]["1"], video, KIT)  # gui lai the: khong bao lan 2
    assert len(muse_jobs(sent)) == 1


def test_the_duyet_khong_quy_tac_bao_muse_chua_co_quy_tac(card_env):
    state, video, review, sent = card_env
    mt.review_card_send("", video, "k")
    jobs = muse_jobs(sent)
    assert len(jobs) == 1 and "chưa có quy tắc tự duyệt" in jobs[0]["text"]


def test_tu_duyet_thi_khong_bao_muse(card_env):
    state, video, review, sent = card_env
    mt.auto_rules_update(lambda rules: ar.new_rule(rules, "Muse9", "Long Tâm", ["long-tam*"]))
    mt.review_card_send("", video, "k")
    assert not muse_jobs(sent)


def test_dau_van_tay_quy_tac_bo_qua_so_dem():
    a = [{"id": "A1", "profile": "Muse1", "match": ["x"], "exclude": [], "min": 10, "on": True}]
    b = [dict(a[0], count=5, at=1.0, last=2.0, label="Khác")]
    assert ar.rules_signature(a) == ar.rules_signature(b)
    assert ar.rules_signature(a) != ar.rules_signature([dict(a[0], min=8)])


def test_quy_tac_sua_ngoai_bot_thi_quet_lai_the_cho(card_env, monkeypatch):
    state, video, review, sent = card_env
    mt.auto_rules_update(lambda rules: ar.new_rule(rules, "Muse9", "Long Tâm", ["long-tam"], min_score=10))
    monkeypatch.setattr(mt.video_sample, "probe", lambda v: dict(GOOD, width=720, height=1280))  # 8 diem
    mt.review_card_send("", video, "k")
    assert review.exists() and state["post_reviews"]["1"]["status"] == "cho_duyet"
    rules = mt.post_routes.load_auto_rules()
    rules[0]["min"] = 8
    mt.post_routes.save_auto_rules(rules)  # sua thang file nhu FoxProfile
    monkeypatch.setattr(mt.muse_team, "team_ids", lambda: ["t1"])
    ticks = []

    def sleep(sec):
        ticks.append(sec)
        if len(ticks) >= 1:
            raise SystemExit
    monkeypatch.setattr(mt.time, "sleep", sleep)
    with pytest.raises(SystemExit):
        mt.auto_rules_watch_loop()
    assert not review.exists() and state["post_reviews"]["1"]["status"] == "duyet"
    assert state["post_reviews"]["1"]["decided"] == "auto:A1"
