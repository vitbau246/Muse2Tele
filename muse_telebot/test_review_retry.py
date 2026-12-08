"""Tai video duyet loi (2026-11-23, o E: chap chon -> Muse10 #391-393 dung "loi"): loi bot tu thu lai sau 30 phut,
loi Muse nho Muse gui lai link, link moi cung ten bo ban ghi loi cu, o hang doi hong thi hoan khong tinh lan."""
import time
from types import SimpleNamespace

import pytest

import muse_telebot as mt

CHAT = {"profile": "Muse10", "tg": "-100/1", "key": "Muse10", "team": "default"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    state = {"post_reviews": {}}
    said, jobs, spawned = [], [], []
    monkeypatch.setattr(mt, "load_state", lambda tid=None: state)
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    monkeypatch.setattr(mt, "review_say", lambda rec, text, kb=None, m=None: said.append(text))
    monkeypatch.setattr(mt, "put_job", jobs.append)
    monkeypatch.setattr(mt, "tg_target", lambda tg: tg)
    monkeypatch.setattr(mt, "spawn", lambda target, *a, team=None: spawned.append(a))
    monkeypatch.setattr(mt, "SOCIAL_QUEUE_DIR", tmp_path / "q")
    return SimpleNamespace(state=state, said=said, jobs=jobs, spawned=spawned, tmp=tmp_path)


def rec(**kw):
    return dict({"profile": "Muse10", "name": "a.mp4", "url": "https://muse.ai/files/x/a.mp4", "kind": "temp",
                 "chat": CHAT, "t": time.time(), "status": "tai", "gate": True}, **kw)


def test_phan_loai_loi():
    assert mt.review_fault("lỗi OSError: [Errno 22] Invalid argument") == "bot"
    assert mt.review_fault("lỗi FileNotFoundError: [WinError 3] The system cannot find the path specified: 'E:\\\\'") \
        == "bot"
    assert mt.review_fault("lỗi FoxError: [504] Browser did not respond: timed out") == "bot"
    assert mt.review_fault("AutoPost vẫn đang dùng trình duyệt của profile này, thử lại sau") == "bot"
    assert mt.review_fault("link trả về text/html (300 byte), không phải video (link hết hạn?)") == "muse"
    assert mt.review_fault("link chỉ trả về 120 byte (link hết hạn?)") == "muse"
    assert mt.review_fault("không tìm thấy / không mở được file trên Drive") == "muse"


def test_loi_bot_hen_thu_lai_30_phut_bao_chu_1_lan(env):
    env.state["post_reviews"]["1"] = r = rec()
    mt.review_failed("1", dict(r), "lỗi OSError: [Errno 22] Invalid argument")
    assert r["status"] == "loi" and r["fault"] == "bot" and r["auto_tries"] == 0
    assert abs(r["retry_at"] - time.time() - mt.REVIEW_AUTO_RETRY) < 5
    assert len(env.said) == 1 and "tự thử lại sau 30 phút" in env.said[0] and not env.jobs
    mt.review_failed("1", dict(r), "lỗi OSError: [Errno 22] Invalid argument", auto=True)
    assert r["auto_tries"] == 1 and len(env.said) == 1  # lan tu thu loi tiep: khong bao lai


def test_het_luot_thi_dung_va_bao(env):
    env.state["post_reviews"]["1"] = r = rec(auto_tries=mt.REVIEW_AUTO_TRIES - 1)
    mt.review_failed("1", dict(r), "lỗi OSError: x", auto=True)
    assert r["retry_at"] is None and "không tự thử nữa" in env.said[-1]


def test_loi_muse_nho_gui_lai_link_khong_tu_thu(env):
    env.state["post_reviews"]["1"] = r = rec()
    mt.review_failed("1", dict(r), "link chỉ trả về 120 byte (link hết hạn?)")
    assert r["fault"] == "muse" and not r["retry_at"]
    assert len(env.jobs) == 1 and env.jobs[0]["kind"] == "ask" and "a.mp4" in env.jobs[0]["text"]
    r["at"] = 0
    mt.scan_review_retries()
    assert not env.spawned


def test_quet_toi_hen_thi_tai_lai(env):
    env.state["post_reviews"]["1"] = rec(status="loi", fault="bot", error="lỗi OSError", retry_at=time.time() - 1)
    env.state["post_reviews"]["2"] = rec(status="loi", fault="bot", error="lỗi OSError", retry_at=time.time() + 600)
    mt.scan_review_retries()
    assert [a[0] for a in env.spawned] == ["1"] and env.spawned[0][3] is True
    assert env.state["post_reviews"]["1"]["status"] == "tai" and env.state["post_reviews"]["2"]["status"] == "loi"


def test_ban_ghi_cu_chua_co_hen_con_moi_thi_thu_ngay_qua_cu_thi_thoi(env):
    env.state["post_reviews"]["391"] = rec(status="loi", error="lỗi FileNotFoundError: [WinError 3] ... 'E:\\\\'")
    env.state["post_reviews"]["245"] = rec(status="loi", error="lỗi FoxError: [504]", t=time.time() - 3 * 86400)
    mt.scan_review_retries()
    assert [a[0] for a in env.spawned] == ["391"]


def test_o_hang_doi_hong_thi_hoan_khong_tinh_lan(env, monkeypatch):
    env.state["post_reviews"]["1"] = r = rec(status="loi", fault="bot", error="x", retry_at=time.time() - 1)
    monkeypatch.setattr(mt, "review_queue_ok", lambda: False)
    mt.scan_review_retries()
    assert not env.spawned and r["status"] == "loi"


def test_review_queue_ok(env):
    assert mt.review_queue_ok() and not list((env.tmp / "q").iterdir())


def test_ghi_loi_khong_de_lai_part(env, monkeypatch):
    class Fox:
        def __init__(self, *a, **k):
            pass
    monkeypatch.setattr(mt.muse_sync, "FoxProfileBrowser", Fox)
    monkeypatch.setattr(mt.muse_sync, "fetch_media", lambda fox, url, limit: (b"x" * 20000, "video/mp4"))
    monkeypatch.setattr(mt.os, "replace", lambda a, b: (_ for _ in ()).throw(OSError(22, "Invalid argument")))
    with pytest.raises(OSError):
        mt.review_fetch_temp("9", rec())
    assert not list((env.tmp / "q" / "Muse10").glob("*.part"))
