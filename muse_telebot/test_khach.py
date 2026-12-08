# -*- coding: utf-8 -*-
"""pytest muse_telebot/test_khach.py -- dich vu cho nguoi dung (han muc, goi Pro, phieu, tin #task) va che do PM nhieu
viec / Muse (muse_team: loai viec, cho trong, phan tin theo ma viec)."""
import subprocess
import time

import pytest

import khach
import muse_team
import video_sample


@pytest.fixture
def users_file(tmp_path, monkeypatch):
    monkeypatch.setattr(khach, "USERS_FILE", tmp_path / "khach_users.json")
    monkeypatch.setattr(khach, "USERS_BAK", tmp_path / "khach_users.bak")
    monkeypatch.setattr(khach, "CONFIG_FILE", tmp_path / "khach_config.json")
    khach._cfg_cache.update(mtime=None, cfg=None)
    return tmp_path


def spec(**kw):
    raw = {"loai": "anh", "mo_ta": "Mèo con ngủ trên sofa", "tom_tat": "4 ảnh mèo", "so_luong": 4, "ti_le": "9:16",
           "thoi_luong_giay": 0, "so_tap": 1, "co_tieng": False, "ngon_ngu": "", "che_do": "khong", "giong": "",
           "link": "", "dung_tep": []}
    raw.update(kw)
    return raw


# ---------- phieu + han muc ----------

def test_normalize_free_forces_plan_limits(users_file):
    s = khach.normalize(spec(so_luong=8), "free")
    assert s["so_luong"] == 4
    v = khach.normalize(spec(loai="video", thoi_luong_giay=30, so_tap=5), "free")
    assert (v["thoi_luong_giay"], v["so_tap"]) == (10, 1)
    p = khach.normalize(spec(loai="video", thoi_luong_giay=30, so_tap=5), "pro")
    assert (p["thoi_luong_giay"], p["so_tap"]) == (30, 5)
    big = khach.normalize(spec(loai="video", thoi_luong_giay=999, so_tap=99, ti_le="2:1"), "pro")
    assert (big["thoi_luong_giay"], big["so_tap"], big["ti_le"]) == (60, 20, "9:16")
    d = khach.normalize(spec(loai="longtieng", che_do="khong"), "free")
    assert d["che_do"] == "phude" and d["co_tieng"] is False
    assert khach.normalize(spec(loai="xyz"), "free")["loai"] == "anh"


def test_free_quota_counts_per_day_and_refunds(users_file):
    uid = 111
    s = khach.normalize(spec(), "free")
    for _ in range(10):
        assert khach.check(khach.get_user(uid), "free", s) == ""
        day = khach.charge(uid, khach.cost_of(s))
    assert "hết 10 lượt ảnh" in khach.check(khach.get_user(uid), "free", s)
    assert khach.refund(uid, khach.cost_of(s), day) is True
    assert khach.check(khach.get_user(uid), "free", s) == ""
    assert khach.refund(uid, khach.cost_of(s), "2000-01-01") is False  # ngay khac: khong hoan
    # ngay moi: han muc moi
    tomorrow = time.time() + 86400
    assert khach.check(khach.get_user(uid), "free", s, now=tomorrow) == ""


def test_free_video_and_dub_rules(users_file):
    uid = 112
    rec = khach.get_user(uid)
    series = dict(khach.normalize(spec(loai="video"), "free"), so_tap=3)
    assert "series" in khach.check(rec, "free", series)
    dub = khach.normalize(spec(loai="longtieng", che_do="longtieng"), "free")
    assert "dưới 5 phút" in khach.check(rec, "free", dub, dur=301)
    assert khach.check(rec, "free", dub, dur=200) == ""
    khach.charge(uid, khach.cost_of(dub, 200))
    assert "lượt xử lý video" in khach.check(khach.get_user(uid), "free", dub, dur=60)


def test_pro_minutes_per_day(users_file):
    uid = 113
    khach.grant_pro(uid, 1, "admin")
    rec = khach.get_user(uid)
    assert khach.tier(rec) == "pro"
    v = khach.normalize(spec(loai="video", thoi_luong_giay=60, so_tap=20), "pro")  # 20 phut
    assert khach.check(rec, "pro", v) == ""
    khach.charge(uid, khach.cost_of(v))
    rec = khach.get_user(uid)
    v2 = khach.normalize(spec(loai="video", thoi_luong_giay=60, so_tap=11), "pro")  # them 11 phut > 30
    assert "còn 10:00" in khach.check(rec, "pro", v2)
    dub = khach.normalize(spec(loai="longtieng", che_do="ca_hai"), "pro")
    assert khach.check(rec, "pro", dub, dur=1800) == ""
    assert "tối đa 30 phút" in khach.check(rec, "pro", dub, dur=1801)
    assert khach.check(rec, "admin", v2) == ""


def test_open_and_revision_limits(users_file):
    assert khach.open_limit("free") == 1 and khach.open_limit("pro") == 3
    assert khach.revision_limit("free") == 1 and khach.revision_limit("pro") == 3


def test_config_file_overrides_defaults(users_file):
    (users_file / "khach_config.json").write_text('{"free": {"anh": 3}, "plans": [{"days": 7, "stars": 99}], '
                                                  '"la": 1}', encoding="utf-8")
    cfg = khach.config()
    assert cfg["free"]["anh"] == 3 and cfg["free"]["video"] == 5  # gop sau, giu khoa con lai
    assert khach.plans(cfg) == [{"days": 7, "stars": 99}] and "la" not in cfg


# ---------- goi Pro (Stars) ----------

def test_plans_are_two_thirds_of_first_proposal(users_file):
    assert [(p["days"], p["stars"]) for p in khach.plans()] == [(1, 50), (5, 165), (15, 400), (30, 665)]


def test_payload_checks_plan_price_currency_and_user(users_file):
    payload = khach.invoice_payload(5, 42)
    assert khach.payload_days(payload, 165, "XTR", 42) == 5
    assert khach.payload_days(payload, 100, "XTR", 42) == 0       # sai gia
    assert khach.payload_days(payload, 165, "USD", 42) == 0       # sai tien
    assert khach.payload_days(payload, 165, "XTR", 43) == 0       # hoa don cua nguoi khac
    assert khach.payload_days("pro:7:42:deadbeef", 165, "XTR", 42) == 0  # goi khong ban
    assert khach.payload_days("bad", None, None, None) == 0


def test_grant_pro_stacks_and_ignores_duplicate_charge(users_file):
    uid = 200
    first = khach.grant_pro(uid, 1, "stars", "ch1", 50)
    assert first == pytest.approx(time.time() + 86400, abs=5)
    again = khach.grant_pro(uid, 1, "stars", "ch1", 50)  # Telegram gui lai cung thanh toan
    assert again == first
    stacked = khach.grant_pro(uid, 5, "stars", "ch2", 165)
    assert stacked == pytest.approx(first + 5 * 86400, abs=1)
    assert len(khach.get_user(uid)["pays"]) == 2
    assert khach.revoke_pro(uid, 6) == pytest.approx(time.time(), abs=5)


def test_users_file_falls_back_to_backup(users_file):
    khach.touch(300, "An")
    khach.touch(301, "Binh")  # lan ghi thu 2: ban truoc thanh .bak
    khach.USERS_FILE.write_bytes(b"\x00" * 10)  # file hong (may sap)
    assert "300" in khach.users()


# ---------- tin cho Muse / PM ----------

def test_muse_text_marks_task_and_forbids_posting():
    s = khach.normalize(spec(), "free")
    task = {"id": "T9", "req": "R3", "parts": 1, "spec": s, "inputs": []}
    text = khach.muse_text(task, "giao", "Yêu cầu của người dùng R3 — tạo ảnh")
    assert text.startswith("[T9] #task")
    assert "KHÔNG đăng" in text and "[[xong: T9]]" in text and "Nộp đúng 4 ảnh" in text
    nudge = khach.muse_text(task, "nhac", "Bot chưa thấy dòng xong")
    assert "#task" in nudge and "Nộp đúng" not in nudge


def test_series_video_rule_and_targets():
    s = khach.normalize(spec(loai="video", thoi_luong_giay=15, so_tap=3, co_tieng=True, ti_le="16:9"), "pro")
    task = {"id": "T4", "req": "R1", "parts": 3, "part": 2, "spec": s, "inputs": ["a.png"]}
    rule = khach.submit_rule(task, s)
    assert "video 2/3" in rule and "CÓ tiếng" in rule and "TỪ ảnh" in rule
    assert khach.target_of(s) == {"id": "", "duration": 15, "shape": "ngang", "sound": True}
    dub = khach.normalize(spec(loai="longtieng", che_do="phude"), "pro")
    assert khach.target_of(dub, {"duration": 90, "width": 1080, "height": 1920}) == \
        {"id": "", "duration": 90, "shape": "dọc", "sound": False, "frames": False}


def test_report_note_tells_pm_not_to_ask_captions():
    s = khach.normalize(spec(), "free")
    note = khach.report_note({"id": "R7", "spec": s, "inputs": [], "fixes": ["đổi nền xanh"]})
    assert "R7" in note and "KHÔNG đòi caption" in note and "đổi nền xanh" in note


def test_desk_tool_schema_is_strict():
    params = khach.TOOL["parameters"]
    assert set(params["required"]) == set(params["properties"]) and params["additionalProperties"] is False


# ---------- muse_team: nhieu viec / Muse, phan tin ----------

def make_task(tasks, tid, to, status, text="", kind="", sent=0.0, req="", prio=0, created=None):
    t = muse_team.new_task(tasks, int(tid[1:]), to, text, kind=kind, req=req, prio=prio)
    t.update(status=status, sent_at=sent)
    if created is not None:
        t["created"] = created
    return t


def test_task_kind_guess():
    assert muse_team.task_kind({"text": "Lồng tiếng tiếng Anh cho video này"}) == "longtieng"
    assert muse_team.task_kind({"text": "Làm video 10 giây mèo chạy"}) == "video"
    assert muse_team.task_kind({"text": "Sửa ảnh: xoá nền"}) == "suaanh"
    assert muse_team.task_kind({"text": "Xây dựng bộ nhân vật"}) == "anh"
    assert muse_team.task_kind({"text": "video", "kind": "anh"}) == "anh"


def test_slots_one_per_kind_max_four():
    tasks = {}
    make_task(tasks, "T1", "Muse3", "lam", kind="anh")
    make_task(tasks, "T2", "Muse3", "bao", kind="video")
    load = muse_team.worker_load(tasks)
    assert muse_team.slot_block(load, "Muse3", "anh")["id"] == "T1"
    assert muse_team.slot_block(load, "Muse3", "suaanh") is None
    assert muse_team.free_kinds(load, "Muse3") == ["suaanh", "longtieng"]
    make_task(tasks, "T3", "Muse3", "cho", kind="suaanh")
    make_task(tasks, "T4", "Muse3", "duyet", kind="longtieng")
    load = muse_team.worker_load(tasks)
    assert muse_team.free_kinds(load, "Muse3") == []
    assert muse_team.slot_block(load, "Muse3", "anh", slots=3)["id"] == "T1"
    make_task(tasks, "T5", "Muse3", "dat", kind="anh")  # viec dong khong giu cho
    assert len(muse_team.worker_load(tasks)["Muse3"]) == 4


def test_backlog_orders_by_priority_then_age():
    tasks = {}
    make_task(tasks, "T1", "", "hang", kind="anh", req="R1", prio=2, created=1)
    make_task(tasks, "T2", "", "hang", kind="anh", req="R2", prio=1, created=2)
    make_task(tasks, "T3", "", "hang", kind="anh", prio=0, created=3)
    assert [t["id"] for t in muse_team.backlog(tasks)] == ["T3", "T2", "T1"]


def test_pm_status_shows_slots_and_hides_user_text():
    tasks = {}
    make_task(tasks, "T1", "Muse3", "lam", text="Bí mật của khách", kind="anh", req="R1", sent=time.time() - 120)
    out = muse_team.pm_status(["Muse3", "Muse4"], tasks)
    assert "Muse3: 1/4 việc" in out and "(người dùng)" in out and "Bí mật" not in out
    assert "Muse4: RẢNH" in out and "còn nhận: sửa ảnh, video, lồng tiếng / phụ đề" in out


def test_route_task_by_tag_command_and_latest():
    tasks = {}
    make_task(tasks, "T1", "Muse3", "lam", kind="anh", sent=100)
    make_task(tasks, "T2", "Muse3", "lam", kind="video", sent=200)
    make_task(tasks, "T3", "Muse4", "lam", kind="anh", sent=300)
    assert muse_team.route_task(tasks, "Muse3", "[T1] Đây là 4 ảnh") == "T1"
    assert muse_team.route_task(tasks, "Muse3", "Xong rồi\n[[xong: T1]]") == "T1"
    assert muse_team.route_task(tasks, "Muse3", "Video đây, dùng tiếp ý của T1 nhé") == "T1"
    assert muse_team.route_task(tasks, "Muse3", "Đang làm tiếp...") == "T2"  # khong ma: viec vua gui
    assert muse_team.route_task(tasks, "Muse3", "Dạ em hiểu rồi", chat_at=250) is None  # tra loi chu
    assert muse_team.route_task(tasks, "Muse3", "[T3] nhầm Muse") == "T2"  # T3 khong phai viec cua Muse3
    assert muse_team.route_task(tasks, "Muse5", "[T1]") is None


@pytest.mark.skipif(not video_sample.ffmpeg_exe(), reason="can ffmpeg")
def test_split_video_parts_under_limit(tmp_path):
    src = tmp_path / "big.mp4"
    subprocess.run([video_sample.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=s=640x360:r=25:d=12", "-c:v", "libx264", "-g", "25", "-b:v", "2M", "-pix_fmt",
                    "yuv420p", str(src)], check=True, capture_output=True, timeout=120)
    size = src.stat().st_size
    assert khach.split_video(src, tmp_path / "x", limit=size + 1) == [src]
    parts = khach.split_video(src, tmp_path / "parts", limit=size // 2)
    assert len(parts) >= 2 and all(p.stat().st_size <= size // 2 for p in parts)


# ---------- publish + tang sao + vi ----------

@pytest.fixture
def posts_file(users_file, monkeypatch):
    monkeypatch.setattr(khach, "POSTS_FILE", users_file / "khach_posts.json")
    return users_file


def test_post_caption_keeps_under_telegram_limit(posts_file):
    pid = khach.new_post(1, "R1", "v.mp4", "x" * 3000, [])
    cap = khach.post_caption(khach.get_post(pid))
    assert pid == "P1" and len(cap) <= 1000 and cap.startswith("🎬 P1") and "Tạo tương tự" in cap


def test_tip_payload_and_share_to_wallet(posts_file):
    pid = khach.new_post(7, "R1", "v.mp4", "mèo", [])
    payload = khach.tip_payload(pid, 50, 99)
    assert khach.tip_parts(payload, 50, "XTR", 99) == (pid, 50)
    assert khach.tip_parts(payload, 51, "XTR", 99) is None          # sai so sao
    assert khach.tip_parts(payload, 50, "XTR", 98) is None          # hoa don cua nguoi khac
    assert khach.tip_parts(khach.tip_payload(pid, 33, 99)) is None  # muc khong ban
    post, share = khach.record_tip(pid, 50, 99, "c1")
    assert share == 35 and post["tips"] == 50
    assert khach.record_tip(pid, 50, 99, "c1") == (None, 0)          # Telegram gui lai cung thanh toan
    assert khach.get_user(7)["sao"] == 35
    assert khach.record_tip("P404", 10, 99, "c2") == (None, 0)


def test_wallet_buys_pro_only_when_enough(posts_file):
    khach.update_user(5, lambda r: r.update(sao=60))
    assert khach.spend_wallet_for_pro(5, 5) is None                  # 165 sao > 60
    until = khach.spend_wallet_for_pro(5, 1)
    assert until == pytest.approx(time.time() + 86400, abs=5)
    rec = khach.get_user(5)
    assert rec["sao"] == 10 and khach.tier(rec) == "pro" and rec["pays"][-1]["via"] == "vi"


# ---------- lenh co dinh ----------

def test_quick_spec_parses_options(users_file):
    s, why = khach.quick_spec("anh", "chú mèo cam ngủ trên sofa 16:9 6 ảnh", "pro")
    assert not why and (s["ti_le"], s["so_luong"]) == ("16:9", 6) and s["mo_ta"] == "chú mèo cam ngủ trên sofa"
    s, _ = khach.quick_spec("anh", "chú mèo 6 ảnh", "free")
    assert s["so_luong"] == 4  # Free: 4 anh / luot
    v, why = khach.quick_spec("video", "rồng con bay qua mây 15s 3 tập có tiếng tiếng Anh", "pro")
    assert not why and (v["thoi_luong_giay"], v["so_tap"], v["co_tieng"], v["ngon_ngu"]) == (15, 3, True, "tiếng Anh")
    _, why = khach.quick_spec("video", "rồng 3 tập", "free")
    assert "Pro" in why
    _, why = khach.quick_spec("anh", "", "free")
    assert "Thiếu mô tả" in why


def test_quick_spec_dub_modes_and_language(users_file):
    d, why = khach.quick_spec("longtieng", "sang tiếng Anh giọng nữ trẻ https://youtu.be/x", "pro")
    assert not why and (d["che_do"], d["ngon_ngu"], d["giong"], d["link"]) == \
        ("longtieng", "tiếng Anh", "nữ trẻ", "https://youtu.be/x")
    p, _ = khach.quick_spec("longtieng", "phụ đề tiếng Việt", "free")
    assert (p["che_do"], p["ngon_ngu"]) == ("phude", "tiếng Việt")
    both, _ = khach.quick_spec("longtieng", "lồng tiếng và phụ đề tiếng Nhật", "pro")
    assert both["che_do"] == "ca_hai"
    _, why = khach.quick_spec("longtieng", "làm giúp", "pro")
    assert "ngôn ngữ" in why
