"""net_slot (kenh mang dung chung) + chong nghen trong auto_post: 1 viec tai len / tai ve moi luc, nghi khi treo lien tiep."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import auto_post
import net_slot


@pytest.fixture(autouse=True)
def slot_files(tmp_path, monkeypatch):
    monkeypatch.setattr(net_slot, "DATA_DIR", tmp_path)
    monkeypatch.setattr(net_slot, "SLOT_FILE", tmp_path / "net_slot.json")
    monkeypatch.setattr(net_slot, "LAST_FILE", tmp_path / "net_slot_last.json")
    monkeypatch.setattr(net_slot, "POLL_SECONDS", 0.05)
    monkeypatch.setattr(auto_post, "log", lambda msg: None)
    monkeypatch.setattr(auto_post, "add_event", lambda *a, **k: None)
    monkeypatch.setattr(auto_post, "NET", {"stalls": 0, "pause_until": 0.0, "told": 0.0})


def test_chi_mot_viec_giu_kenh():
    a = net_slot.acquire("auto_post Muse9")
    assert a
    assert net_slot.acquire("stats Muse3", wait=0.2) == ""
    assert net_slot.holder()["who"] == "auto_post Muse9"
    net_slot.release(a)
    assert net_slot.holder() == {}
    assert net_slot.last_release() > 0
    b = net_slot.acquire("stats Muse3")
    assert b
    net_slot.release(b)


def test_nha_kenh_sai_token_khong_xoa():
    a = net_slot.acquire("auto_post")
    net_slot.release("khac")
    assert net_slot.holder()["who"] == "auto_post"
    net_slot.release(a)


def test_ban_ghi_cua_tien_trinh_da_chet_coi_nhu_trong(tmp_path):
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    net_slot.SLOT_FILE.write_text(json.dumps({"token": "x", "who": "cu", "pid": dead.pid, "child": 0,
                                              "at": time.time()}), encoding="utf-8")
    assert net_slot.holder() == {}
    tok = net_slot.acquire("moi")
    assert tok
    net_slot.release(tok)


def test_script_con_con_chay_thi_kenh_van_giu():
    """AutoPost bi khoi dong lai giua chung: pid AutoPost chet nhung script dang bai con chay -> chua duoc tai len khac."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    try:
        net_slot.SLOT_FILE.write_text(json.dumps({"token": "x", "who": "auto_post cu", "pid": dead.pid,
                                                  "child": child.pid, "at": time.time()}), encoding="utf-8")
        assert net_slot.holder()["who"] == "auto_post cu"
        assert net_slot.acquire("auto_post moi", wait=0.2) == ""
    finally:
        child.kill()
        child.wait()
    assert net_slot.acquire("auto_post moi")


def test_giu_qua_lau_coi_nhu_trong():
    net_slot.SLOT_FILE.write_text(json.dumps({"token": "x", "who": "treo", "pid": os.getpid(), "child": 0,
                                              "at": time.time() - net_slot.MAX_HOLD_SECONDS - 5}), encoding="utf-8")
    assert net_slot.holder() == {}


def test_set_child_ghi_pid():
    tok = net_slot.acquire("auto_post")
    net_slot.set_child(tok, 4321)
    assert net_slot.holder()["child"] == 4321
    net_slot.set_child("khac", 1)
    assert net_slot.holder()["child"] == 4321
    net_slot.release(tok)


def test_treo_lien_tiep_thi_nghi_dang():
    item = Path("v.mp4")
    for _ in range(auto_post.NET_STALL_LIMIT - 1):
        auto_post.note_upload(1, auto_post.STALL_SECONDS + 1, "Muse9", item, "tiktok", "Muse9")
    assert auto_post.NET["pause_until"] == 0
    auto_post.note_upload(1, auto_post.STALL_SECONDS + 1, "Muse9", item, "fanpage", "Muse9")
    assert auto_post.NET["pause_until"] > time.time() + 60
    assert auto_post.NET["stalls"] == 0


def test_loi_nhanh_hoac_thanh_cong_khong_tinh_la_nghen():
    item = Path("v.mp4")
    auto_post.note_upload(1, auto_post.STALL_SECONDS + 1, "Muse9", item, "tiktok", "Muse9")
    auto_post.note_upload(1, 5, "Muse4", item, "tiktok", "Muse4")  # loi ngay (trinh duyet chua mo...)
    auto_post.note_upload(auto_post.EXIT_NOT_LOGGED_IN, 900, "Muse4", item, "tiktok", "Muse4")
    assert auto_post.NET["stalls"] == 1
    auto_post.note_upload(0, 900, "Muse9", item, "youtube", "Muse9")
    assert auto_post.NET["stalls"] == 0
    assert auto_post.NET["pause_until"] == 0


def test_dang_nghi_thi_scan_khong_lay_yeu_cau_dang_lai(monkeypatch):
    auto_post.NET["pause_until"] = time.time() + 600
    monkeypatch.setattr(auto_post, "enabled_profiles", lambda: [{"name": "Muse9"}])
    monkeypatch.setattr(auto_post, "load_state", lambda: {})
    monkeypatch.setattr(auto_post, "save_state", lambda s: None)
    monkeypatch.setattr(auto_post, "write_status", lambda *a: None)
    called = []
    monkeypatch.setattr(auto_post, "take_retries", lambda c: called.append("retry") or [])
    monkeypatch.setattr(auto_post, "process_profile", lambda *a, **k: called.append("post"))
    auto_post.scan(False)
    assert called == []


def test_kenh_profile_khac_bo_tick_thi_khong_dang(monkeypatch, tmp_path):
    """Video Muse5 chu de phim-ngan: Fanpage Muse5 (checkpoint, bo tick) bo qua o profile chinh no van giu (tick cua
    nguon quyet dinh), con kenh cua profile khac da bo tick nen tang do thi bo."""
    pm = tmp_path / "post_map.json"
    pm.write_text(json.dumps({
        "profiles": {"Muse5": {"tiktok": ".bap.bi", "youtube": "nangluyremix", "fanpages": []},
                     "Muse3": {"tiktok": "quynhvit9287", "fanpages": [{"id": "111", "name": "5 phut"}]},
                     "Muse1": {"tiktok": "linkgold88", "fanpages": [{"id": "222", "name": "CCN"}]}},
        "channel_topics": {"tiktok:.bap.bi": ["phim-ngan"], "tiktok:quynhvit9287": ["phim-ngan"],
                           "tiktok:linkgold88": ["phim-ngan"], "fanpage:111": ["phim-ngan"],
                           "fanpage:222": ["phim-ngan"]}}), encoding="utf-8")
    monkeypatch.setattr(auto_post, "MAP_FILE", pm)
    monkeypatch.setattr(auto_post, "topic_of", lambda item: "Phim ngắn")
    monkeypatch.setattr(auto_post, "HOLDER_TICKS", {
        "Muse5": {"fanpage": False, "tiktok": True, "youtube": True},
        "Muse3": {"fanpage": True, "tiktok": False, "youtube": True},
        "Muse1": {"fanpage": True, "tiktok": True, "youtube": True}})
    src = {"name": "Muse5", "auto_post_tiktok": True, "auto_post_fanpage": True, "auto_post_youtube": True}
    got = auto_post.targets_for(Path("tap-1.mp4"), src)
    assert "tiktok:quynhvit9287" not in got
    assert {"tiktok", "tiktok:linkgold88", "fanpage@Muse3", "fanpage@Muse1"} <= set(got)
