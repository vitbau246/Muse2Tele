"""Anh / video Muse gui SAU [[xong]] (R1 2026-11-20): van giu cho viec dang cho cham, khong giu trung, bao bo sung."""
from types import SimpleNamespace

import pytest

import muse_telebot as mt


@pytest.fixture
def env(tmp_path, monkeypatch):
    state = {"tasks": {"T1": {"id": "T1", "to": "Muse3", "status": "bao", "files": [], "round": 0, "part": 1,
                              "req": "R1", "updated": 1.0, "last_out": 0, "sent_at": 0}}}
    monkeypatch.setattr(mt, "load_state", lambda tid=None: state)
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    monkeypatch.setattr(mt, "team_files_dir", lambda tid: tmp_path / tid)
    return SimpleNamespace(state=state, t=state["tasks"]["T1"])


def test_anh_toi_sau_xong_van_giu(env):
    for i in range(4):
        assert mt.team_capture_file("Muse3", bytes([i]) * 100, "image.webp") == ("T1", "")
    assert len(env.t["files"]) == 4 and env.t["late_files"]


def test_anh_trung_khong_giu_hai_lan(env):
    assert mt.team_capture_file("Muse3", b"a" * 100, "image.webp")[1] == ""
    assert mt.team_capture_file("Muse3", b"a" * 100, "image.webp")[1] == "dup"
    assert len(env.t["files"]) == 1


def test_viec_da_co_file_tu_truoc_thi_van_bo_anh_muon(env):
    env.t["files"] = ["x.webp"]
    assert mt.team_capture_file("Muse3", b"b" * 100, "image.webp")[1] == "late"


def test_viec_khach_can_anh():
    assert mt.task_wants_media({"req": "R1"})
    assert not mt.task_wants_media({"text": "viết caption"})
