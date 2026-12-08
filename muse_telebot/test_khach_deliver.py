"""khach_deliver: thu lai khi gui loi, ghi muc gui lai sau, xoa video da gui xong, publish bang file_id."""
from types import SimpleNamespace

import pytest
from telebot.apihelper import ApiTelegramException

import muse_telebot as mt


class FakeBot:
    def __init__(self, fail_video=0, code=None):
        self.fail_video, self.code, self.videos, self.n = fail_video, code, [], 0

    def _msg(self, **kw):
        self.n += 1
        return SimpleNamespace(message_id=self.n, **kw)

    def send_video(self, uid, h, **kw):
        if self.fail_video:
            self.fail_video -= 1
            if self.code:
                raise ApiTelegramException("sendVideo", None, {"error_code": self.code, "description": "x"})
            raise ConnectionError("mang chap chon")
        self.videos.append(h if isinstance(h, str) else h.name)
        return self._msg(video=SimpleNamespace(file_id=f"FID{self.n}", file_size=1234))

    def send_photo(self, uid, h, **kw):
        return self._msg()

    def send_document(self, uid, h, **kw):
        return self._msg()


@pytest.fixture
def env(tmp_path, monkeypatch):
    state = {"requests": {"R1": {"user": 7, "status": "dang", "tasks": ["T1"]}}, "tasks": {}}
    monkeypatch.setattr(mt, "load_state", lambda tid=None: state)

    def update_state(change, tid=None):
        return change(state)
    monkeypatch.setattr(mt, "update_state", update_state)
    monkeypatch.setattr(mt, "kh_send", lambda *a, **k: SimpleNamespace(message_id=0))
    sent_admin = []
    monkeypatch.setattr(mt, "general_send", lambda text, kb=None: sent_admin.append(text))
    monkeypatch.setattr(mt, "khach_tier", lambda uid, rec=None: "free")
    monkeypatch.setattr(mt, "team_files_dir", lambda tid: tmp_path / "team" / tid)
    monkeypatch.setattr(mt.time, "sleep", lambda s: None)
    video = tmp_path / "team" / "T1" / "kq.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"v" * 100)
    return SimpleNamespace(state=state, video=video, admin=sent_admin, monkeypatch=monkeypatch)


def test_gui_xong_thi_xoa_video_va_giu_file_id(env):
    env.monkeypatch.setattr(mt, "bot", FakeBot(fail_video=2))  # 2 lan dau loi mang, lan 3 duoc
    assert mt.khach_deliver("T1", "R1", [str(env.video)]) == []
    r = env.state["requests"]["R1"]
    assert not env.video.exists()
    assert r["videos"] == [str(env.video)] and r["video_tg"]["0"]["id"].startswith("FID")
    assert "resend" not in r


def test_loi_het_luot_thi_giu_file_va_hen_gui_lai(env):
    env.monkeypatch.setattr(mt, "bot", FakeBot(fail_video=mt.KH_SEND_TRIES))
    mt.khach_deliver("T1", "R1", [str(env.video)])
    r = env.state["requests"]["R1"]
    assert env.video.exists() and not r.get("delivered")
    (item,) = r["resend"]
    assert item["files"] == [str(env.video)] and item["tries"] == 1
    # den gio: khach_tick gui lai (spawn chay ngay trong test), lan nay duoc -> xoa video, bo muc gui lai
    env.monkeypatch.setattr(mt, "bot", FakeBot())
    env.monkeypatch.setattr(mt, "spawn", lambda fn, *a, **k: fn(*a))
    mt.khach_resend_due(item["next_at"] + 1)
    assert not env.video.exists() and "resend" not in r and r["delivered"] == [str(env.video)]


def test_het_lan_gui_lai_thi_bo_va_bao_chu(env):
    env.monkeypatch.setattr(mt, "bot", FakeBot(fail_video=10 ** 6))
    env.monkeypatch.setattr(mt, "spawn", lambda fn, *a, **k: fn(*a))
    mt.khach_deliver("T1", "R1", [str(env.video)])
    r = env.state["requests"]["R1"]
    for _ in range(len(mt.KH_RESEND_MINUTES)):
        mt.khach_resend_due(r["resend"][0]["next_at"] + 1)
    assert "resend" not in r and env.video.exists()
    assert any("vẫn không gửi được" in t for t in env.admin)


def test_khach_chan_bot_khong_gui_lai(env):
    env.monkeypatch.setattr(mt, "bot", FakeBot(fail_video=1, code=403))
    mt.khach_deliver("T1", "R1", [str(env.video)])
    r = env.state["requests"]["R1"]
    assert "resend" not in r and env.video.exists()
    assert any("chặn bot" in t for t in env.admin)


def test_drop_false_tra_video_de_xoa_sau(env):
    env.monkeypatch.setattr(mt, "bot", FakeBot())
    assert mt.khach_deliver("T1", "R1", [str(env.video)], drop=False) == [str(env.video)]
    assert env.video.exists()
    mt.khach_drop_videos("T1", [str(env.video)])
    assert not env.video.exists()


def test_ket_qua_dat_kem_diem_va_ban_tam(env, monkeypatch):
    said = []
    monkeypatch.setattr(mt, "kh_send", lambda uid, text, kb=None, **k: said.append((text, kb)) or
                        SimpleNamespace(message_id=0))
    env.monkeypatch.setattr(mt, "bot", FakeBot())
    mt.khach_deliver("T1", "R1", [str(env.video)], score="6/10", interim=True)
    assert "Bản tạm R1" in said[0][0] and "6/10" in said[0][0] and "đang làm lại" in said[0][0]
    assert said[-1][1] is None  # ban tam: khong nut sua / publish
    assert env.state["gone_video_md5"]  # da xoa video nhung giu md5 chong nop lai file cu
    said.clear()
    env.video.write_bytes(b"w" * 100)
    mt.khach_deliver("T1", "R1", [str(env.video)], score="9/10")
    assert said[0][0].startswith("✅ <b>Kết quả R1</b>") and "điểm chấm <b>9/10</b>" in said[0][0]


@pytest.mark.parametrize("label, sends", [("6/10", True), ("5/10", True), ("4/10", False)])
def test_chua_dat_tu_5_diem_van_gui_khach(env, monkeypatch, label, sends):
    env.state["tasks"]["T1"] = {"id": "T1", "to": "Muse3", "req": "R1", "status": "bao", "files": [str(env.video)],
                                "round": 0, "parts": 1, "part": 1, "queue": [], "history": []}
    calls = []
    monkeypatch.setattr(mt, "spawn", lambda fn, *a, **k: calls.append((fn, a)))
    for name in ("general_send", "topic_send"):
        monkeypatch.setattr(mt, name, lambda *a, **k: None)
    monkeypatch.setattr(mt, "team_dispatch", lambda *a, **k: None)
    mt.team_fail(dict(env.state["tasks"]["T1"]), label, "Thiếu tiếng")
    if sends:
        fn, args = calls[0]
        assert fn.keywords == {"score": label, "interim": True} and args[2] == [str(env.video)]
        assert env.state["requests"]["R1"]["sending"]
    else:
        assert not calls


def test_gui_tiep_khi_bot_khoi_dong_lai_giua_chung(env, monkeypatch):
    env.state["requests"]["R1"]["sending"] = 1000.0  # dau "dang gui" con lai tu tien trinh truoc
    env.state["tasks"]["T1"] = {"id": "T1", "to": "Muse3", "req": "R1", "status": "dat", "score": "10/10",
                                "passed_files": [str(env.video)], "files": []}
    env.monkeypatch.setattr(mt, "bot", FakeBot())
    env.monkeypatch.setattr(mt, "spawn", lambda fn, *a, **k: fn(*a))
    mt.kh_sending_now.discard("R1")
    mt.khach_resume_sending(5000.0)
    r = env.state["requests"]["R1"]
    assert r["delivered"] == [str(env.video)] and "sending" not in r and not env.video.exists()
    mt.khach_resume_sending(9000.0)  # da giao: khong gui lan nua
    assert r["delivered"] == [str(env.video)]


def test_publish_dung_file_id_khi_video_da_xoa(env, monkeypatch):
    env.monkeypatch.setattr(mt, "bot", FakeBot())
    mt.khach_deliver("T1", "R1", [str(env.video)])
    monkeypatch.setattr(mt.muse_team, "in_team", lambda t: __import__("contextlib").nullcontext())
    monkeypatch.setattr(mt, "khach_team", lambda: "k")
    req, video = mt.khach_pub_video(7, "R1", 0)
    assert req and video.startswith("FID")
