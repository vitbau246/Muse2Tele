"""Anh gui khong chu thich o che do "Tao video" -> bot hoi mo ta; tin mo ta sau phai dung lai cac anh do (loi R5)."""
import pytest

import khach
import muse_telebot as mt


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(khach, "USERS_FILE", tmp_path / "khach_users.json")
    monkeypatch.setattr(khach, "USERS_BAK", tmp_path / "khach_users.bak")
    monkeypatch.setattr(khach, "CONFIG_FILE", tmp_path / "khach_config.json")
    khach._cfg_cache.update(mtime=None, cfg=None)
    sent, cards = [], []
    monkeypatch.setattr(mt, "kh_send", lambda uid, text, kb=None: sent.append(text))
    monkeypatch.setattr(mt, "khach_send_card", lambda uid, did, spec, rec: cards.append(spec))
    imgs = []
    for n in range(2):
        p = tmp_path / f"anh{n}.jpg"
        p.write_bytes(b"x")
        imgs.append({"path": str(p), "kind": "ảnh", "name": p.name, "dur": 0, "facts": ""})
    return sent, cards, imgs


def test_anh_gui_truoc_mo_ta_van_vao_phieu_video(env):
    sent, cards, imgs = env
    uid = 9
    khach.touch(uid, "Khach", "")
    rec = khach.update_user(uid, lambda r: r.update(files=list(imgs)) or dict(r))
    tier = mt.khach_tier(uid, rec)
    mt.khach_quick_turn(uid, rec, tier, "video", "", imgs)  # luot 1: chi co anh
    assert not cards and "Thiếu mô tả" in sent[-1] and "giữ 2 ảnh" in sent[-1]
    rec = khach.get_user(uid)
    mt.khach_quick_turn(uid, rec, tier, rec["quick"], "TVC quảng cáo, mỗi ảnh là 1 cảnh 9:16", [])  # luot 2: chu
    assert cards and cards[-1]["dung_tep"] == [1, 2]
    assert khach.get_user(uid)["quick_files"] == []


def test_anh_dang_giu_duoc_dung_khi_chi_gui_chu(env):
    sent, cards, imgs = env
    uid = 10
    khach.touch(uid, "Khach", "")
    rec = khach.update_user(uid, lambda r: r.update(files=list(imgs), quick_files=[imgs[0]["path"]]) or dict(r))
    mt.khach_quick_turn(uid, rec, mt.khach_tier(uid, rec), "video", "rồng bay 10s", [])
    assert cards[-1]["dung_tep"] == [1]  # anh dang giu duoc dung


def test_don_dep_khong_xoa_tep_cho_cua_khach(tmp_path, monkeypatch):
    monkeypatch.setattr(mt, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(mt, "team_dir", lambda: tmp_path)  # doi mac dinh: cung thu muc
    monkeypatch.setattr(mt, "load_state", lambda tid=None: {"requests": {}})
    monkeypatch.setattr(khach, "prune_logs", lambda now=None: None)
    cho = tmp_path / "khach" / "9208128552"
    cho.mkdir(parents=True)
    (cho / "anh.jpg").write_bytes(b"x")
    cu = tmp_path / "khach" / "R99"  # yeu cau khong con trong state -> xoa
    cu.mkdir()
    mt.khach_cleanup()
    assert (cho / "anh.jpg").is_file() and not cu.exists()


R5_NOTES = [
    "Chưa có video để chấm: thiếu dữ liệu đầu vào từ người dùng R5. Để làm TVC 10s cần tên sản phẩm/thương hiệu và "
    "các ảnh tham chiếu (mỗi ảnh là 1 cảnh). Nhờ người dùng bổ sung tên sản phẩm và ảnh tham chiếu thì mới làm tiếp được.",
    "Vẫn chưa có video để chấm: người dùng R5 chưa gửi tên sản phẩm/thương hiệu và các ảnh tham chiếu.",
]


def test_nhan_ra_thieu_dau_vao():
    assert all(khach.missing_input(n) for n in R5_NOTES)
    assert not khach.missing_input("Nhân vật bị méo tay ở giây 4, ánh sáng hơi tối, chuyển cảnh giật.")
    assert not khach.missing_input("Thiếu chuyển động camera, cảnh 2 hơi tĩnh.")
    # R15: Muse khong nop file -> loi cua Muse, khong phai khach thieu dau vao
    assert not khach.missing_input(
        'Chưa có video để chấm: Muse chỉ nhắn "Đang dựng video, mình sẽ gửi file khi xong" rồi ngừng trả lời sau khi '
        "bot nhắc, không đính kèm file video nào. Cần nộp video 10 giây, khung 9:16, có tiếng, đúng mẫu tủ máy 4U "
        "trong ảnh gốc.")


def test_mo_ta_nhac_anh_tham_chieu():
    assert khach.mentions_refs("Tạo Tvc quảng cáo, mỗi ảnh tham chiếu là 1 cảnh.yêu cầu không lỗi AI")
    assert khach.mentions_refs("làm video từ ảnh của tôi")
    assert not khach.mentions_refs("rồng con bay qua thung lũng mây 16:9")
    assert not khach.mentions_refs("chú mèo cam ngủ trên sofa, ảnh chân thực")


def team_env(monkeypatch, task):
    state = {"tasks": {task["id"]: task}, "requests": {}}
    monkeypatch.setattr(mt, "load_state", lambda tid=None: state)
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    said, dispatched = [], []
    monkeypatch.setattr(mt, "general_send", lambda text, *a, **k: said.append(text))
    monkeypatch.setattr(mt, "topic_send", lambda *a, **k: None)
    monkeypatch.setattr(mt, "team_dispatch", lambda *a, **k: dispatched.append(a))
    return state, said, dispatched


def new_task(**kw):
    t = {"id": "T8", "to": "Muse4", "status": "bao", "round": 0, "files": [], "req": "R5", "parts": 1, "part": 1}
    t.update(kw)
    return t


def test_thieu_dau_vao_dung_ngay_khong_lam_lai(monkeypatch):
    state, said, dispatched = team_env(monkeypatch, new_task())
    mt.team_fail(state["tasks"]["T8"], "0/10", R5_NOTES[0])
    t = state["tasks"]["T8"]
    assert t["status"] == "can_xem" and t["missing"] and not dispatched and "Thiếu đầu vào" in said[-1]


def test_chua_dat_binh_thuong_van_lam_lai(monkeypatch):
    state, said, dispatched = team_env(monkeypatch, new_task())
    mt.team_fail(state["tasks"]["T8"], "4/10", "Nhân vật méo tay, ánh sáng tối.")
    assert state["tasks"]["T8"]["status"] == "cho" and dispatched


R15_NOTE = ('Chưa có video để chấm: Muse chỉ nhắn "Đang dựng video, mình sẽ gửi file khi xong" rồi ngừng trả lời '
            "sau khi bot nhắc, không đính kèm file video nào.")


def test_muse_khong_nop_file_chuyen_muse_khac(monkeypatch):  # R15: khong bao khach "thieu dau vao"
    state, said, dispatched = team_env(monkeypatch, new_task(kind="video"))
    monkeypatch.setattr(mt, "team_workers", lambda chief=None: ["Muse3", "Muse4", "Muse5"])
    mt.team_fail(state["tasks"]["T8"], "0/10", R15_NOTE)
    t = state["tasks"]["T8"]
    assert t["status"] == "hang" and t["to"] == "" and t["avoid"] == ["Muse4"] and not dispatched
    assert not t.get("missing") and "Muse khác" in said[-1]
    # Muse thu 2 cung im -> chuyen tiep; het luot chuyen (KH_MOVE_MAX) thi lam lai nhu cu
    t.update(to="Muse3", status="bao")
    mt.team_fail(t, "0/10", R15_NOTE)
    assert t["status"] == "hang" and t["avoid"] == ["Muse4", "Muse3"]
    t.update(to="Muse5", status="bao")
    mt.team_fail(t, "0/10", R15_NOTE)
    assert t["status"] == "cho" and dispatched


def test_hang_cho_khong_giao_lai_muse_da_bo(monkeypatch):
    task = new_task(kind="video", status="hang", to="", avoid=["Muse4"], prio=2, created=1, text="R15")
    state, said, dispatched = team_env(monkeypatch, task)
    monkeypatch.setattr(mt.khach, "config", lambda: {"pools": {"video": ["Muse4", "Muse3"], "other": [],
                                                                "fallback": []}})
    mt.pm_assign_backlog(["Muse3", "Muse4"], state["tasks"], {"Muse3": 1, "Muse4": 2}, set(), 0)
    assert state["tasks"]["T8"]["to"] == "Muse3"


def test_viec_chu_bot_thieu_dau_vao_khong_dung_som(monkeypatch):  # viec cua chu (khong co req): giu luat cu
    state, said, dispatched = team_env(monkeypatch, new_task(req=""))
    mt.team_fail(state["tasks"]["T8"], "0/10", R5_NOTES[0])
    assert state["tasks"]["T8"]["status"] == "cho" and dispatched


def test_le_tan_thay_yeu_cau_cua_khach():
    text = khach.desk_instructions({"files": []}, "free", reqs="- R5 (21/11 08:47): Tạo video — đang làm (đang làm)")
    assert "R5" in text and "KHÔNG trả lời là chưa thấy tệp" in text


def test_sua_trang_thai_loi_da_giao(monkeypatch):
    state = {"requests": {"R1": {"id": "R1", "status": "loi", "delivered": ["a.webp"]},
                          "R5": {"id": "R5", "status": "loi", "delivered": []}}}
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    monkeypatch.setattr(mt.muse_team, "team_ids", lambda: ["default"])
    mt.khach_heal_status()
    assert state["requests"]["R1"]["status"] == "xong" and state["requests"]["R5"]["status"] == "loi"


def test_mo_lai_phieu_giu_mo_ta(env):
    sent, cards, imgs = env
    uid = 11
    khach.touch(uid, "Khach", "")
    req = {"id": "R5", "inputs": [], "spec": {"loai": "video", "mo_ta": "TVC quảng cáo, mỗi ảnh là 1 cảnh",
                                              "ti_le": "9:16", "thoi_luong_giay": 10, "co_tieng": False}}
    mt.khach_reopen(uid, req)
    rec = khach.update_user(uid, lambda r: r.update(files=list(imgs)) or dict(r))
    assert rec["quick"] == "video" and rec["trial_used"] is False
    mt.khach_quick_turn(uid, rec, mt.khach_tier(uid, rec), rec["quick"], rec["quick_text"], imgs)  # khach gui anh
    assert cards[-1]["dung_tep"] == [1, 2] and cards[-1]["ti_le"] == "9:16" and cards[-1]["thoi_luong_giay"] == 10


def test_chot_phieu_nhac_anh_ma_khong_co_anh(env, monkeypatch):
    sent, cards, imgs = env
    uid = 12
    khach.touch(uid, "Khach", "")
    spec, why = khach.quick_spec("video", "TVC quảng cáo, mỗi ảnh tham chiếu là 1 cảnh 9:16", "free")
    assert not why
    khach.update_user(uid, lambda r: r.update(draft={"id": "d1", "spec": spec, "at": 0}, trial_used=True))
    monkeypatch.setattr(mt, "load_state", lambda tid=None: {"requests": {}, "tasks": {}})
    monkeypatch.setattr(mt, "khach_joined", lambda uid, cfg=None: True)
    created = []
    monkeypatch.setattr(mt, "khach_create", lambda *a, **k: created.append(a))
    assert not mt.khach_confirm(uid, "d1")
    assert not created and "ảnh tham chiếu" in sent[-1] and khach.get_user(uid)["quick"] == "video"
