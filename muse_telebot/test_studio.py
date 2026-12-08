"""Xuong phim (studio.py + phan xuong phim trong muse_telebot.py): cai dat, mo du an, chuyen khau, nguoi cham, ho so."""
import subprocess
from types import SimpleNamespace

import pytest

import muse_telebot as mt
import muse_team
import studio
import video_sample

RAW = {"on": True, "storyboard": "Muse9", "camera": "Muse4", "editor": "Muse8", "qa": "Muse9", "lang": "en",
       "shape": "doc", "seconds": 75, "titles": {"Muse4": "🎥 Muse4 · Quay phim"}}


def sc():
    return studio.config(RAW, "Muse3")


# ---------- studio.py ----------

def test_config_mac_dinh_va_tat():
    cfg = sc()
    assert cfg["director"] == "Muse3" and cfg["qa"] == "Muse9" and cfg["final_pass"] == 9
    assert cfg["gate_script"] and cfg["gate_final"]
    assert studio.config({"on": False}, "Muse3") == {}
    assert studio.config(RAW, "") == {}  # khong co chi huy = khong co dao dien
    assert studio.config(dict(RAW, qa="", seconds=999, lang="fr"), "Muse3")["qa"] == "Muse9"
    assert studio.config(dict(RAW, seconds=999), "Muse3")["seconds"] == studio.MAX_SECONDS
    assert studio.config(dict(RAW, lang="fr"), "Muse3")["lang"] == "en"


def test_nguoi_lam_va_nguoi_cham_tung_khau():
    cfg = sc()
    assert [studio.stage_owner(cfg, s) for s in studio.STAGES] == ["Muse3", "Muse9", "Muse4", "Muse8"]
    assert [studio.stage_reviewer(cfg, s) for s in studio.STAGES] == ["owner", "chief", "chief", "Muse9"]
    assert studio.stage_reviewer(dict(cfg, gate_script=False), "kichban") == "auto"
    assert studio.members(cfg) == ["Muse9", "Muse4", "Muse8"]


def test_ten_topic_theo_vai():
    titles = studio.default_titles(sc())
    assert titles == {"Muse3": "🎬 Muse3 · Đạo diễn", "Muse9": "🖼 Muse9 · Storyboard & QA",
                      "Muse4": "🎥 Muse4 · Quay phim", "Muse8": "🎚 Muse8 · Dựng & Âm thanh"}
    assert studio.topic_title(sc(), "Muse4") == "🎥 Muse4 · Quay phim"
    assert studio.topic_title(sc(), "Muse8") == "" and studio.topic_title({}, "Muse4") == ""


@pytest.mark.parametrize("text,want", [
    ("Cô gái và con mèo robot | zh | ngang | 90 giây", ("Cô gái và con mèo robot", "zh", "ngang", 90)),
    ("Một ý tưởng", ("Một ý tưởng", "en", "doc", 75)),
    ("tiếng Anh | 2 phút | dọc | chuyện tình ga tàu", ("chuyện tình ga tàu", "en", "doc", 120)),
    ("ý tưởng | 9:16 | 20s", ("ý tưởng", "en", "doc", studio.MIN_SECONDS)),
    ("", ("", "en", "doc", 75)),
])
def test_doc_lenh_mo_du_an(text, want):
    spec = studio.parse_new(text, sc())
    assert (spec["brief"], spec["lang"], spec["shape"], spec["seconds"]) == want


def test_doc_3_dong_dau_ho_so_phim():
    meta = studio.script_meta("**TÊN PHIM:** Chuyến tàu cuối / The Last Train\n- SỐ CẢNH: 9\nTHỜI LƯỢNG: 80 giây\n"
                              "CẢNH 1: sân ga")
    assert meta == {"title": "Chuyến tàu cuối / The Last Train", "scenes": studio.MAX_SCENES, "seconds": 80}
    assert studio.script_meta("không có gì") == {"title": "", "scenes": 0, "seconds": 0}


def test_ma_du_an():
    assert studio.project_id("p12") == "P12" and studio.project_id(" P 3 ") == "P3"
    assert studio.project_id("T3") is None and studio.project_id("") is None


def test_ngu_canh_dai_han_du_vai_va_khong_qua_6000_ky_tu():
    ctx = studio.contexts(sc())
    assert set(ctx) == {"Muse3", "Muse9", "Muse4", "Muse8"}
    assert all(len(v) <= 6000 for v in ctx.values()), {k: len(v) for k, v in ctx.items()}
    assert "QA CUỐI" in ctx["Muse9"] and "[[danhgia" in ctx["Muse9"]
    assert "THUYẾT MINH" in ctx["Muse8"]
    qa_rieng = studio.contexts(dict(sc(), qa="Muse2"))
    assert "QA CUỐI" not in qa_rieng["Muse9"] and "Muse2" in qa_rieng


def test_loi_giao_va_dau_tin():
    p = {"id": "P1", "brief": "x", "lang": "zh", "shape": "ngang", "seconds": 60, "scenes": 3}
    assert "tiếng Trung" in studio.kichban_text(p) and "1920x1080" in studio.storyboard_text(p)
    assert "3 cảnh" in studio.quay_text(p)
    t = {"id": "T7", "project": "P1", "pstage": "quay", "parts": 3, "part": 2, "round": 1}
    assert studio.head(t, "giao") == "[Việc T7 — Dự án P1 · Quay · cảnh 2/3]"
    assert "[[xong: T7]]" in studio.footer(t)
    assert "CẢNH 2/3" in studio.next_part_text(t, "9/10") and "Cảnh quay cảnh 1" in studio.next_part_text(t, "9/10")


def test_worker_text_du_an_khong_kem_luat_video_mau():
    cfg = {"max_rounds": 3, "lang": "vi"}
    t = {"id": "T7", "project": "P1", "pstage": "storyboard", "parts": 2, "part": 1, "round": 0, "to": "Muse9"}
    text = muse_team.worker_text(t, "giao", "Làm storyboard", cfg, refs="THAM CHIẾU")
    assert text.startswith("[Việc T7 — Dự án P1 · Storyboard · cảnh 1/2]\nLàm storyboard\n\nTHAM CHIẾU")
    assert "[[xong: T7]]" in text


def test_loudness_doc_summary(monkeypatch):
    err = ("...\n[Parsed_ebur128_0 @ x] Summary:\n\n  Integrated loudness:\n    I:         -15.2 LUFS\n"
           "    Threshold: -25.4 LUFS\n\n  True peak:\n    Peak:       -0.6 dBFS\n")
    monkeypatch.setattr(video_sample, "ffmpeg_exe", lambda: "ffmpeg")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stderr=err, returncode=0))
    assert video_sample.loudness("x.mp4") == {"lufs": -15.2, "peak": -0.6}
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stderr="no summary", returncode=1))
    assert video_sample.loudness("x.mp4") == {}


# ---------- muse_telebot.py ----------

@pytest.fixture
def env(tmp_path, monkeypatch):
    state = {"group": -100, "tasks": {}, "task_seq": 0}
    cfg = {"chief": "Muse3", "studio": sc(), "pass_score": 8, "max_rounds": 3, "approval": "auto", "one_video": True,
           "led": True, "post_mode": "off", "post_profile": ""}
    sent, dispatched, calls = [], [], []
    monkeypatch.setattr(mt, "load_state", lambda tid=None: state)
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    monkeypatch.setattr(mt.muse_team, "config", lambda *a, **k: cfg)
    monkeypatch.setattr(mt, "team_dir", lambda: tmp_path / "doi")
    monkeypatch.setattr(mt, "team_files_dir", lambda tid: tmp_path / "viec" / tid)
    monkeypatch.setattr(mt, "general_send", lambda text, *a, **k: sent.append(text))
    monkeypatch.setattr(mt, "team_dispatch", lambda tid, kind, text, announce=True: dispatched.append((tid, kind)))
    monkeypatch.setattr(mt, "team_pass", lambda t, label, note: calls.append(("pass", t["id"], label)))
    monkeypatch.setattr(mt, "team_fail", lambda t, label, note: calls.append(("fail", t["id"], note)))
    monkeypatch.setattr(mt, "studio_final_card", lambda pid, tid: calls.append(("final_card", pid, tid)))
    return SimpleNamespace(state=state, cfg=cfg, sent=sent, dispatched=dispatched, calls=calls, tmp=tmp_path)


def _open(env, text="Chuyện tình ga tàu | 60 giây"):
    p, tid = mt.studio_open(studio.parse_new(text, env.cfg["studio"]), "chủ")
    return p["id"], tid


def _finish(env, tid, files=(), report=()):
    """Gia lap team_pass: viec dat het (status dat), giu file + bao cao."""
    t = env.state["tasks"][tid]
    t.update(status="dat", passed_files=list(files), passed_report=list(report), part=t.get("parts", 1))
    mt.studio_keep(t, list(files))
    return t


def test_mo_du_an_giao_dao_dien_khau_1(env):
    pid, tid = _open(env)
    p, t = env.state["projects"][pid], env.state["tasks"][tid]
    assert pid == "P1" and p["seconds"] == 60 and p["stage"] == "kichban" and p["tasks"] == {"kichban": tid}
    assert t["to"] == "Muse3" and t["project"] == "P1" and t["pstage"] == "kichban" and t["review"] == "owner"
    assert env.dispatched == [(tid, "giao")] and "Mở dự án P1" in env.sent[0]


def test_khong_mo_khi_doi_chua_bat_xuong_phim(env):
    env.cfg["studio"] = {}
    assert mt.studio_open({"brief": "x", "lang": "en", "shape": "doc", "seconds": 60}, "chủ")[0] is None


def test_du_day_chuyen_kich_ban_den_ban_cuoi(env, monkeypatch):
    pid, tid = _open(env)
    script = env.tmp / "kich_ban.txt"
    script.write_text("TÊN PHIM: Ga cuối / Last Stop\nSỐ CẢNH: 3\nTHỜI LƯỢNG: 70\n" + "Cảnh 1 ... " * 40,
                      encoding="utf-8")
    sheet = env.tmp / "nhan_vat.png"
    sheet.write_bytes(b"png")
    _finish(env, tid, [str(script), str(sheet)], ["Hồ sơ phim kèm theo"])
    p = env.state["projects"][pid]
    assert p["title"] == "Ga cuối / Last Stop" and p["scenes"] == 3 and p["seconds"] == 70 and p["script_v"] == 1
    assert len(p["design"]) == 1 and (env.tmp / "doi" / "phim" / pid / "ho_so_phim.txt").is_file()

    mt.studio_advance(tid)  # -> storyboard 3 canh cho Muse9, dao dien cham
    sb = env.state["tasks"][p["tasks"]["storyboard"]]
    assert (sb["to"], sb["parts"], sb["review"], p["stage"]) == ("Muse9", 3, "chief", "storyboard")

    key = env.tmp / "shot.png"
    key.write_bytes(b"k")
    sb["part"] = 3
    sb["passed_report"] = ["Shot 3.1 | 0-4s | toàn"]
    sb["status"] = "dat"
    mt.studio_keep(sb, [str(key)])
    assert p["shots"]["3"]["text"].startswith("Shot 3.1") and len(p["shots"]["3"]["files"]) == 1

    mt.studio_advance(sb["id"])  # -> quay: viec nhieu doan, bot noi doan
    q = env.state["tasks"][p["tasks"]["quay"]]
    assert (q["to"], q["parts"], q["segment"], q["review"]) == ("Muse4", 3, True, "chief")
    assert q["target"] == {"shape": "dọc", "sound": True}

    rough = env.tmp / "ban_dung_tho.mp4"
    rough.write_bytes(b"v")
    monkeypatch.setattr(mt.video_sample, "probe", lambda v: {"duration": 68.0, "width": 1080, "height": 1920})
    mt.studio_advance(q["id"])  # khong co ban dung tho: dung lai, bao chu
    assert "quay" == p["stage"] and "không có bản dựng thô" in env.sent[-1]
    mt.studio_advance(q["id"], rough=str(rough))  # -> dung cho Muse8, QA Muse9 cham
    d = env.state["tasks"][p["tasks"]["dung"]]
    assert (d["to"], d["review"], d["target"]["duration"]) == ("Muse8", "Muse9", 68.0)
    assert p["rough"] == str(rough)

    final = env.tmp / "phim.mp4"
    final.write_bytes(b"f")
    srt = env.tmp / "phim.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nChào\n", encoding="utf-8")
    d["status"] = "dat"
    mt.studio_keep(d, [str(final), str(srt)])
    assert p["final"].endswith("phim.mp4") and p["srt"].endswith("phim.srt")
    mt.studio_advance(d["id"])  # -> cho chu duyet ban cuoi
    assert p["status"] == "cho_chu" and ("final_card", pid, d["id"]) in env.calls


def test_viec_cu_cua_khau_da_giao_lai_khong_chuyen_khau(env):
    pid, tid = _open(env)
    env.state["projects"][pid]["tasks"]["kichban"] = "T99"
    env.state["tasks"][tid]["status"] = "dat"
    mt.studio_advance(tid)
    assert env.state["projects"][pid]["stage"] == "kichban" and len(env.dispatched) == 1


def test_chu_duyet_va_gop_y_ho_so_phim(env):
    pid, tid = _open(env)
    assert "không có gì đang chờ" in mt.studio_approve(pid)
    env.state["tasks"][tid].update(status="bao", reported_at=1)
    assert "Đã duyệt hồ sơ phim" in mt.studio_approve(pid) and ("pass", tid, "chủ duyệt") in env.calls
    mt.studio_revise(pid, "đổi kết")
    assert ("fail", tid, "Chủ góp ý hồ sơ phim: đổi kết") in env.calls


def test_ban_cuoi_cho_chu_gop_y_giao_lai_dung(env):
    pid, tid = _open(env)
    p = env.state["projects"][pid]
    p.update(status="cho_chu", stage="dung")
    new = mt.studio_rework(pid, "phụ đề sai chính tả giây 12")
    t = env.state["tasks"][new]
    assert t["to"] == "Muse8" and t["review"] == "Muse9" and "phụ đề sai chính tả" in t["text"]
    assert p["status"] == "chay" and p["notes"][-1]["note"].startswith("phụ đề")


def test_bo_du_an_dong_viec_dang_mo(env):
    pid, tid = _open(env)
    assert mt.studio_cancel(pid)
    assert env.state["projects"][pid]["status"] == "bo" and env.state["tasks"][tid]["status"] == "bo"
    assert not mt.studio_cancel(pid)


def test_giao_lai_khau_dung_giu_canh_da_dat(env):
    pid, tid = _open(env)
    p = env.state["projects"][pid]
    env.state["tasks"][tid]["status"] = "dat"
    p["scenes"] = 4
    mt.studio_advance(tid)
    old = env.state["tasks"][p["tasks"]["storyboard"]]
    old.update(status="can_xem", part=3, scores=["8/10", "9/10"])
    p["status"] = "dung"
    new = mt.studio_retry(pid)
    t = env.state["tasks"][new]
    assert t["part"] == 3 and t["parts"] == 4 and t["to"] == "Muse9" and p["tasks"]["storyboard"] == new
    assert p["status"] == "chay"
    assert mt.studio_retry(pid) is None  # khau dang chay: khong giao lai


def test_nguoi_cham_va_hang_cham(env, monkeypatch):
    env.state["tasks"] = {
        "T1": {"id": "T1", "to": "Muse8", "status": "bao", "reported_at": 5, "review": "Muse9", "project": "P1"},
        "T2": {"id": "T2", "to": "Muse4", "status": "bao", "reported_at": 5, "review": "chief", "project": "P1"},
        "T3": {"id": "T3", "to": "Muse3", "status": "bao", "reported_at": 5, "review": "owner", "project": "P1"},
        "T4": {"id": "T4", "to": "Muse4", "status": "lam"}}
    assert mt.studio_reviewer(env.state["tasks"]["T1"]) == "Muse9"
    assert mt.studio_reviewer({"review": "Muse3"}) == "chief"  # dao dien = chi huy
    assert mt.studio_reviewer({}) == "chief"
    assert mt.studio_grading(env.state["tasks"]) == {"Muse9": "T1", "Muse3": "T2"}
    monkeypatch.setattr(mt, "_idle", lambda key: True)
    mapped = {"Muse9": 11, "Muse4": 12}
    assert not mt.studio_can_review("Muse9", env.state["tasks"], mapped)  # con T1 cho Muse9 cham
    assert mt.studio_can_review("Muse9", env.state["tasks"], mapped, own="T1")
    assert not mt.studio_can_review("Muse4", env.state["tasks"], mapped)  # Muse4 dang lam T4
    assert not mt.studio_can_review("Muse7", env.state["tasks"], mapped)  # khong co topic
    assert mt.studio_pass_score(env.state["tasks"]["T1"]) == 9 and mt.studio_pass_score(env.state["tasks"]["T2"]) == 8


def test_lenh_cham_chi_nhan_cua_dung_muse_qa(env):
    env.state["tasks"] = {"T1": {"id": "T1", "to": "Muse8", "status": "bao", "review": "Muse9"}}
    text = "Nhận xét...\n[[danhgia: T1 | 9/10 | tốt]]"
    assert mt.studio_review_cmds("Muse9", text) == [("danhgia", ["T1", "9/10", "tốt"])]
    assert mt.studio_review_cmds("Muse4", text) == []
    assert mt.studio_review_cmds("Muse3", text) == []  # dao dien cham qua lenh chi huy
    assert mt.studio_review_cmds("Muse9", "[[danhgia: T2 | 9 | x]]") == []
    env.cfg["studio"] = {}
    assert mt.studio_review_cmds("Muse9", text) == []


def test_giu_file_nop_theo_khau(env):
    env.state["tasks"] = {"T1": {"id": "T1", "to": "Muse3", "status": "lam", "files": [], "round": 0, "part": 1,
                                 "project": "P1", "pstage": "kichban", "updated": 1, "last_out": 0, "sent_at": 0}}
    monkeypatch_dir = env.tmp / "viec"
    for i in range(12):
        tid, why = mt.team_capture_file("Muse3", bytes([i]) * 50, f"anh{i}.png")
        assert tid == "T1"
    assert len(env.state["tasks"]["T1"]["files"]) == studio.FILE_CAP["kichban"] and monkeypatch_dir.exists()


def test_tham_chieu_khau_quay(env, monkeypatch):
    pid, tid = _open(env)
    p = env.state["projects"][pid]
    keys = []
    for i in range(3):
        f = env.tmp / f"k{i}.png"
        f.write_bytes(b"k")
        keys.append(str(f))
    sheet = env.tmp / "nv.png"
    sheet.write_bytes(b"s")
    prev = env.tmp / "canh1.mp4"
    prev.write_bytes(b"v")
    p.update(script="TÊN PHIM: X", script_v=1, design=[str(sheet)],
             shots={"2": {"text": "Shot 2.1 | 0-3s", "files": keys}})
    frame = env.tmp / "last.jpg"
    frame.write_bytes(b"j")
    monkeypatch.setattr(mt.video_sample, "last_frame", lambda v, out: str(frame))
    task = {"id": "T5", "project": pid, "pstage": "quay", "part": 2, "parts": 3, "part_videos": {"1": str(prev)}}
    ref = mt.studio_refs(task, "giao")
    assert ref["files"] == keys + [str(sheet), str(frame)]
    assert "Shot 2.1" in ref["text"] and "HỒ SƠ PHIM P1" in ref["text"] and "CẢNH 2/3" in ref["text"]
    assert "HỒ SƠ PHIM" not in mt.studio_refs(task, "tiep")["text"]
    assert mt.studio_refs(task, "nhac")["files"] == []


def test_chu_duyet_ban_cuoi_hoi_kenh_dang(env, monkeypatch):
    pid, tid = _open(env)
    final = env.tmp / "phim.mp4"
    final.write_bytes(b"f")
    env.state["projects"][pid].update(status="cho_chu", final=str(final), title="Ga cuối")
    asked = []
    monkeypatch.setattr(mt, "team_offer_post", lambda t, part, file, info, ask=False: asked.append((file, ask)))
    assert "Đã duyệt bản cuối" in mt.studio_approve(pid)
    assert env.state["projects"][pid]["status"] == "xong" and asked == [(str(final), True)]


def test_hoi_dang_khi_chu_duyet_bo_qua_auto_queue(env, monkeypatch):
    monkeypatch.setattr(mt.muse_team, "post_channels", lambda: {})
    queued = []
    monkeypatch.setattr(mt, "team_queue_post", lambda *a, **k: queued.append(a) or (True, "ok"))
    mt.team_offer_post({"id": "T9", "to": "Muse8"}, 1, "x.mp4", {}, ask=True)
    assert not queued and "chưa có kênh nào" in env.sent[-1]


def test_vong_du_an_bao_khau_dung(env, monkeypatch):
    pid, tid = _open(env)
    env.state["tasks"][tid]["status"] = "can_xem"
    monkeypatch.setattr(mt, "group_id", lambda: None)
    mt.studio_tick(env.cfg["studio"], {})
    assert env.state["projects"][pid]["status"] == "dung" and "/phim tiep P1" in env.sent[-1]


def test_du_an_dung_chay_tiep_khi_khau_dat(env, monkeypatch):
    # 2026-12-05 P1: dung o khau quay, sau do chi huy cham dat 4/4 canh + bot noi ban dung tho -> chay tiep sang dung
    pid, tid = _open(env)
    p = env.state["projects"][pid]
    env.state["tasks"][tid]["status"] = "dat"
    mt.studio_advance(tid)
    sb = env.state["tasks"][p["tasks"]["storyboard"]]
    mt.studio_advance(sb["id"])  # storyboard chua dat nhung goi thang: -> quay
    q = env.state["tasks"][p["tasks"]["quay"]]
    rough = env.tmp / "ban_dung_tho.mp4"
    rough.write_bytes(b"v")
    monkeypatch.setattr(mt.video_sample, "probe", lambda v: {"duration": 75.0, "width": 1080, "height": 1920})
    monkeypatch.setattr(mt, "group_id", lambda: None)
    p["status"] = "dung"
    q.update(status="dat", final=str(rough))
    mt.studio_tick(env.cfg["studio"], {})
    d = env.state["tasks"][p["tasks"]["dung"]]
    assert p["status"] == "chay" and p["stage"] == "dung" and d["to"] == "Muse8" and p["rough"] == str(rough)
    mt.studio_tick(env.cfg["studio"], {})  # vong sau: khong giao lai lan nua
    assert p["tasks"]["dung"] == d["id"]


def test_bo_cong_chu_duyet_ban_cuoi_xong_luon(env, monkeypatch):
    pid, tid = _open(env)
    p = env.state["projects"][pid]
    final = env.tmp / "phim.mp4"
    final.write_bytes(b"f")
    env.cfg["studio"]["gate_final"] = False
    p.update(stage="dung", final=str(final), tasks={**p["tasks"], "dung": tid})
    env.state["tasks"][tid].update(status="dat", pstage="dung")
    asked = []
    monkeypatch.setattr(mt, "team_offer_post", lambda t, part, file, info, ask=False: asked.append((file, ask)))
    mt.studio_advance(tid)
    assert p["status"] == "xong" and asked == [(str(final), True)]


def test_vong_du_an_doi_ten_topic_1_lan(env, monkeypatch):
    renamed = []
    monkeypatch.setattr(mt, "team_retry_at", {})
    monkeypatch.setattr(mt, "bot", SimpleNamespace(edit_forum_topic=lambda g, t, name=None: renamed.append((t, name))))
    mt.studio_tick(env.cfg["studio"], {"Muse4": 12, "Muse8": 13})
    mt.team_retry_at.clear()
    mt.studio_tick(env.cfg["studio"], {"Muse4": 12, "Muse8": 13})
    assert renamed == [(12, "🎥 Muse4 · Quay phim")]
    assert env.state["topic_titles"] == {"Muse4": [12, "🎥 Muse4 · Quay phim"]}


def test_doi_ten_topic_gap_429_thi_cho(env, monkeypatch):
    calls = []

    def flood(g, t, name=None):
        calls.append(t)
        raise mt.ApiTelegramException("editForumTopic", "", {"error_code": 429, "ok": False,
                                                              "description": "Too Many Requests: retry after 20",
                                                              "parameters": {"retry_after": 20}})
    monkeypatch.setattr(mt, "team_retry_at", {})
    monkeypatch.setattr(mt, "bot", SimpleNamespace(edit_forum_topic=flood))
    sc2 = dict(env.cfg["studio"], titles={"Muse4": "A", "Muse8": "B"})
    mt.studio_tick(sc2, {"Muse4": 12, "Muse8": 13})
    mt.studio_tick(sc2, {"Muse4": 12, "Muse8": 13})
    assert calls == [12] and mt.team_retry_at["studio_titles"] > mt.time.time() + 25
    assert "topic_titles" not in env.state


def test_topic_moi_tao_da_ghi_ten_theo_vai(env):
    mt.studio_named(env.state, "Muse4", 77)
    mt.studio_named(env.state, "Muse1", 78)  # khong co ten theo vai: giu ten profile, khong ghi
    assert env.state["topic_titles"] == {"Muse4": [77, "🎥 Muse4 · Quay phim"]}


def test_bang_du_an(env):
    _open(env)
    assert mt.studio_board().startswith("P1 — đang làm · Kịch bản")
    env.cfg["studio"] = {}
    assert mt.studio_board() == ""


def test_thiet_lap_bo_nho_khong_ep_thoai_tieng_viet():
    cfg = {"studio": sc(), "setup": {p: {"lang": "vi", "context": c} for p, c in studio.contexts(sc()).items()},
           "task_lang": "vi"}
    cfg["setup"]["Muse1"] = {"lang": "vi", "context": "kênh riêng"}
    text = muse_team.setup_text(cfg, "Muse4", False)
    assert "lời thoại và caption bằng tiếng Việt" not in text and "Thoại GỐC" in text and "QUAY PHIM" in text
    assert "[[phim: ...]]" in muse_team.setup_text(cfg, "Muse3", True)
    assert "lời thoại và caption bằng tiếng Việt" in muse_team.setup_text(cfg, "Muse1", False)  # ngoai xuong: nhu cu


def test_cai_dat_xuong_phim_o_file_rieng(tmp_path, monkeypatch):
    import json
    team = {"id": "default", "name": "Đội 1", "default": True, "profiles": None, "mode": "chief", "chief": "Muse3"}
    monkeypatch.setattr(muse_team, "raw_teams", lambda: [dict(team)])
    assert muse_team.config()["studio"] == {}
    studio.FILE.write_text(json.dumps({"default": RAW}), encoding="utf-8")
    assert muse_team.config()["studio"]["camera"] == "Muse4"
    monkeypatch.setattr(muse_team, "raw_teams", lambda: [dict(team, mode="solo")])
    assert muse_team.config()["studio"] == {}  # doi ve solo: tat xuong phim
    monkeypatch.setattr(muse_team, "raw_teams", lambda: [dict(team, studio={"on": False})])
    assert muse_team.config()["studio"] == {}  # khoi trong muse_team.json uu tien
