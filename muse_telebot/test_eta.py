"""Muse bao thoi gian du kien [[eta: T | ...]]: doc gio, quy tac gui kem moi tin giao viec, khong tinh la xong."""
import time
from types import SimpleNamespace

import pytest

import khach
import muse_team
import muse_telebot as mt

NOW = time.mktime((2026, 11, 20, 9, 50, 0, 0, 0, -1))


@pytest.mark.parametrize("text, minutes", [("15 phút", 15), ("1h30", 90), ("2 tiếng", 120), ("10:30", 40),
                                           ("10h30", 40), ("45", 45), ("30p", 30), ("khoảng 20 phút nữa", 20),
                                           ("9:00", 1390)])
def test_doc_gio_du_kien(text, minutes):
    assert round((muse_team.parse_eta(text, NOW) - NOW) / 60) == minutes


def test_khong_doc_duoc():
    assert muse_team.parse_eta("sắp xong", NOW) is None and muse_team.parse_eta("99 giờ", NOW) is None


def test_moi_tin_giao_viec_hoi_gio_du_kien():
    task = {"id": "T7", "to": "Muse3", "text": "Làm ảnh mèo", "parts": 1}
    cfg = {**muse_team.config(), "pm": True}
    assert "[[eta: T7 |" in muse_team.worker_text(task, "giao", "Làm ảnh mèo", cfg)
    assert "[[eta: T7 |" not in muse_team.worker_text(task, "nhan", "Gửi lại ảnh", cfg)
    kt = {**task, "req": "R3", "spec": khach.normalize({"loai": "anh", "mo_ta": "mèo"}, "free")}
    text = khach.muse_text(kt, "giao", "Làm ảnh mèo")
    assert "[[eta: T7 |" in text and "KHÔNG bỏ dở việc trước" in text
    assert "eta" in muse_team.WORKER_VERBS


def test_eta_khong_danh_dau_xong(monkeypatch):
    state = {"tasks": {"T7": {"id": "T7", "to": "Muse3", "status": "lam", "report": [], "done": "", "last_out": 0,
                              "updated": 0}}}
    monkeypatch.setattr(mt, "load_state", lambda tid=None: state)
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    cmds = muse_team.parse("[T7] Em nhận việc. [[eta: T7 | 15 phút]]", muse_team.WORKER_VERBS)
    mt.team_capture_text("Muse3", "Em nhận việc.", cmds, "T7")
    t = state["tasks"]["T7"]
    assert t["done"] == "" and t["eta_at"] > time.time() + 14 * 60


def test_qua_gio_du_kien_thi_nhac_mot_lan(monkeypatch):
    t = {"id": "T7", "to": "Muse3", "status": "lam", "queue": [], "done": "", "sent_at": NOW - 3600,
         "eta_at": NOW - 600}
    state = {"tasks": {"T7": t}}
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    mt.team_eta_check(dict(t), NOW)
    assert t["eta_nudged"] and "Đã quá thời gian dự kiến" in t["queue"][0]["text"]
    mt.team_eta_check(dict(t, queue=[]), NOW)
    assert len(t["queue"]) == 1
