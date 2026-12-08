# -*- coding: utf-8 -*-
"""Lenh [[tai: ...]] cua Muse trong bot: xep viec, tai (gia lap), gui file vao dung chat Muse, tat profile Download."""
from pathlib import Path

import pytest

import media_fetch
import muse_telebot as mt

CHAT = {"profile": "Muse2", "key": "Muse2", "tg": "-100/5", "url": "u", "team": None}


@pytest.fixture
def env(tmp_path, monkeypatch):
    state, jobs, notes, spawned = {}, [], [], []
    monkeypatch.setattr(mt, "load_state", lambda tid=None: state)
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    monkeypatch.setattr(mt, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(mt, "put_job", lambda job: jobs.append(job))
    monkeypatch.setattr(mt, "send_text", lambda target, text, kb=None, parse_mode="HTML": notes.append(text))
    monkeypatch.setattr(mt, "spawn", lambda fn, *a, team=None: spawned.append((fn, a)))
    return state, jobs, notes, spawned


def test_take_text_queues_each_link(env):
    state, jobs, notes, spawned = env
    mt.fetch_take_text("Muse2", CHAT, "Em không tải được.\n[[tai: https://v.douyin.com/Jpheg7B1sw0/ | video]]\n"
                                      "[[Tải: https://youtu.be/x | mp3]]\n[[tai: không có link]]")
    assert sorted(state["fetches"]) == ["D1", "D2"]
    assert state["fetches"]["D1"]["kind"] == "video" and state["fetches"]["D2"]["kind"] == "mp3"
    assert [a[0] for _, a in spawned] == ["D1", "D2"]
    assert jobs == []  # [[tai: khong co link]] = Muse trich mau lenh: bo qua, khong nhan lai (tranh lap)
    assert any("D1" in n for n in notes)


def test_quoted_template_is_ignored(env):
    state, jobs, notes, spawned = env
    mt.fetch_take_text("Muse2", CHAT, "Đã lưu. Khi cần em gửi [[tai: <link thật> | video]] hoặc [[tai: …]].")
    assert jobs == [] and spawned == [] and notes == [] and not state.get("fetches")


def test_run_success_sends_files_to_same_muse(env, tmp_path, monkeypatch):
    state, jobs, notes, _ = env
    state["fetches"] = {"D1": {"url": "https://x.com/a/status/1", "kind": "video", "status": "tai", "at": 1}}
    video = tmp_path / "video.mp4"
    video.write_bytes(b"x" * 2000)
    monkeypatch.setattr(media_fetch, "fetch", lambda url, folder, kind, log=None: {
        "files": [str(video)], "meta": {"title": "T", "duration": 30}, "method": "yt-dlp"})
    mt.fetch_run("D1", CHAT, "https://x.com/a/status/1", "video")
    assert state["fetches"]["D1"]["status"] == "gui"
    job = jobs[-1]
    assert job["kind"] == "fetch_send" and job["chat"] is CHAT and job["files"] == [str(video)]
    assert "[Bot — D1]" in job["text"]


def test_run_failure_tells_muse(env, monkeypatch):
    state, jobs, notes, _ = env
    state["fetches"] = {"D1": {"url": "u", "kind": "", "status": "tai", "at": 1}}

    def boom(*a, **k):
        raise media_fetch.FetchError("Douyin: bài đã bị xoá")
    monkeypatch.setattr(media_fetch, "fetch", boom)
    mt.fetch_run("D1", CHAT, "https://www.douyin.com/video/1234567890123456789", "")
    assert state["fetches"]["D1"]["status"] == "loi"
    assert "bài đã bị xoá" in jobs[-1]["text"] and jobs[-1]["files"] == []


def test_reuse_recent_result(env, tmp_path, monkeypatch):
    state, jobs, _, _ = env
    f = tmp_path / "old.mp4"
    f.write_bytes(b"x" * 2000)
    state["fetches"] = {"D1": {"url": "u1", "kind": "video", "status": "xong", "at": mt.time.time(),
                               "files": [str(f)]},
                        "D2": {"url": "u1", "kind": "video", "status": "tai", "at": mt.time.time()}}
    monkeypatch.setattr(media_fetch, "fetch", lambda *a, **k: pytest.fail("khong duoc tai lai"))
    mt.fetch_run("D2", CHAT, "u1", "video")
    assert jobs[-1]["files"] == [str(f)] and state["fetches"]["D2"]["status"] == "gui"


def test_send_waits_while_muse_busy(env, monkeypatch):
    timers = []
    monkeypatch.setattr(mt.muse_sync, "chat_browser", lambda chat: None)
    monkeypatch.setattr(mt.muse_sync, "status", lambda fox: {"busy": True, "status": ""})

    class T:
        def __init__(self, secs, fn, args):
            timers.append(args[0])
            self.daemon = False

        def start(self):
            pass
    monkeypatch.setattr(mt.threading, "Timer", T)
    monkeypatch.setattr(mt.muse_sync, "send", lambda *a, **k: pytest.fail("Muse ban, khong gui"))
    mt.run_fetch_send({"kind": "fetch_send", "chat": CHAT, "code": "D1", "files": [], "text": "x", "tries": 0})
    assert timers and timers[0]["tries"] == 1


def test_close_idle_download_profile(env, monkeypatch):
    stopped = []
    monkeypatch.setattr(media_fetch, "profile_running", lambda name=None: True)
    monkeypatch.setattr(media_fetch, "stop_profile", lambda name=None: stopped.append(1))
    monkeypatch.setattr(mt, "fetch_idle", {"seen_open": 0.0, "used": 0.0, "cleaned": mt.time.time()})
    mt.fetch_close_idle()  # vua thay mo: chua tat
    assert not stopped
    mt.fetch_idle["seen_open"] -= mt.FETCH_IDLE_CLOSE + 1
    mt.fetch_close_idle()
    assert stopped


def test_run_douyin_user_link_sends_list(env, monkeypatch):
    import douyin_fetch
    state, jobs, notes, _ = env
    url = "https://m.douyin.com/share/user/MS4wLjABAAAApB3JkVBJg8SDxqV9Xg9G1998LOemBsgiZ2n22a2LXu7W3y2bGV88oAFca8rruimj"
    state["fetches"] = {"D1": {"url": url, "kind": "", "status": "tai", "at": 1}}
    items = [{"id": str(i), "type": "video", "url": f"https://www.douyin.com/video/{i}", "pinned": False,
              "likes": "1", "desc": f"clip {i}"} for i in range(45)]
    monkeypatch.setattr(douyin_fetch, "list_user", lambda u, log=None: {
        "sec_uid": "s", "url": "https://www.douyin.com/user/s", "author": "A", "info": "", "items": items,
        "login_wall": True})
    monkeypatch.setattr(media_fetch, "fetch", lambda *a, **k: pytest.fail("khong duoc tai nhu video"))
    mt.fetch_run("D1", CHAT, url, "")
    rec = state["fetches"]["D1"]
    assert rec["status"] == "gui" and rec["kind"] == "danhsach"
    job = jobs[-1]
    assert job["files"][0].endswith("danh_sach_douyin_D1.txt") and Path(job["files"][0]).is_file()
    assert "45 bài" in job["text"] and "còn 5 bài nữa" in job["text"] and "chưa đăng nhập" in job["text"]
    assert "https://www.douyin.com/video/39" in job["text"] and "https://www.douyin.com/video/40" not in job["text"]


def test_download_profile_is_not_a_muse(monkeypatch):
    import muse_sync

    class F:
        def __init__(self, *a, **k):
            pass

        def _call(self, *a, **k):
            class R:
                def json(self):
                    return {"profiles": [{"name": "Muse1"}, {"name": "Download"}, {"name": "Muse2"}]}
            return R()
    monkeypatch.setattr(muse_sync, "FoxProfileBrowser", F)
    assert muse_sync.fox_profiles() == ["Muse1", "Muse2"]


def test_cookie_command_sends_files_only_to_muse(env, tmp_path, monkeypatch):
    state, jobs, notes, spawned = env
    mt.cookie_recent.clear()
    mt.cookie_take_text("Muse2", CHAT, "Bị đòi đăng nhập.\n[[cookie: youtube, bili]]")
    (fn, args), = spawned
    assert fn is mt.cookie_run and args[2] == ["youtube", "bilibili"]
    code = args[0]
    assert state["fetches"][code]["kind"] == "cookie"
    f = tmp_path / "cookies_youtube.txt"
    f.write_text("SECRET_VALUE", encoding="utf-8")
    calls = []

    def fake(sites, folder, log=None):
        calls.append(sites)
        return [{"site": "youtube", "path": str(f), "count": 5, "logged_in": True, "fresh": True},
                {"site": "bilibili", "path": "", "count": 0, "logged_in": False, "fresh": True}]
    monkeypatch.setattr(media_fetch, "make_cookies", fake)
    mt.cookie_run(code, CHAT, ["youtube", "bilibili"])
    job = jobs[-1]
    assert job["files"] == [str(f)] and "yt-dlp --cookies" in job["text"] and "đã đăng nhập" in job["text"]
    assert all("SECRET_VALUE" not in n for n in notes)  # khong dang noi dung cookie len Telegram
    mt.cookie_run(code, CHAT, ["youtube"])  # trong 10 phut: dung lai file, khong mo trinh duyet lai
    assert len(calls) == 1 and jobs[-1]["files"] == [str(f)]


def test_cookie_template_ignored(env):
    state, jobs, notes, spawned = env
    mt.cookie_take_text("Muse2", CHAT, "Khi cần em viết [[cookie: <nền tảng>]].")
    assert spawned == [] and notes == [] and not state.get("fetches")


def test_deliver_waits_until_text_stops_changing(env, monkeypatch):
    """Muse4 2026-12-03: khung tin da tat co 'dang viet' nhung chu con hien tiep -> bot doc cut mat [[cookie: ...]]."""
    state, _, _, _ = env
    sent, reads = [], [
        "Mình báo bot gửi cookie.\n\n[[cookie:",
        "Mình báo bot gửi cookie.\n\n[[cookie: bilibili]]",
        "Mình báo bot gửi cookie.\n\n[[cookie: bilibili]]",
    ]
    msg = lambda t: [{"id": "m1", "role": "assistant", "text": t, "media": [], "streaming": False}]
    monkeypatch.setattr(mt.muse_sync, "messages", lambda fox: msg(reads.pop(0)))
    monkeypatch.setattr(mt, "send_reply", lambda fox, m, target, key, chat=None: sent.append(m["text"]))
    monkeypatch.setattr(mt, "activity_moved", lambda key: None)
    r = {"seen": set(), "waiting": {}, "reloaded": 0}
    assert mt.deliver_new(None, CHAT, r, "t", False) is True and sent == []   # lan dau thay: cho
    assert mt.deliver_new(None, CHAT, r, "t", False) is True and sent == []   # chu doi: cho tiep
    assert mt.deliver_new(None, CHAT, r, "t", False) is False
    assert sent == ["Mình báo bot gửi cookie.\n\n[[cookie: bilibili]]"]


def test_cookie_daily_schedules_then_sends_every_muse(env, tmp_path, monkeypatch):
    state, jobs, notes, spawned = env
    mt.cookie_recent.clear()
    chats = [CHAT, {**CHAT, "profile": "Muse4", "key": "Muse4", "tg": "-100/7"}, {**CHAT, "key": "X", "tg": ""}]
    mt.scan_cookie_daily(chats)  # lan dau: chi hen gio, khong gui ngay
    assert spawned == [] and state["cookie_daily"]["next_at"] > mt.time.time()
    mt.scan_cookie_daily(chats)
    assert spawned == []
    state["cookie_daily"]["next_at"] = mt.time.time() - 1  # toi gio
    mt.scan_cookie_daily(chats)
    (fn, (targets,)), = spawned
    assert fn is mt.cookie_daily_run and [c["key"] for c in targets] == ["Muse2", "Muse4"]  # bo chat khong topic
    assert state["cookie_daily"]["next_at"] > mt.time.time()  # hen ngay mai, khong chay lai
    paths = {s: tmp_path / f"cookies_{s}.txt" for s in mt.COOKIE_DAILY_SITES}
    for p in paths.values():
        p.write_text("SECRET_VALUE", encoding="utf-8")
    calls = []

    def fake(sites, folder, log=None):
        calls.append(sites)
        return [{"site": s, "path": str(paths[s]), "count": 3, "logged_in": True, "fresh": True} for s in sites]
    monkeypatch.setattr(media_fetch, "make_cookies", fake)
    mt.cookie_daily_run(targets)
    assert calls == [["facebook", "tiktok", "youtube", "bilibili"]]  # xuat 1 lan cho moi Muse
    assert [j["chat"]["key"] for j in jobs] == ["Muse2", "Muse4"]
    assert all(j["kind"] == "fetch_send" and len(j["files"]) == 4 and "hằng ngày" in j["text"] for j in jobs)
    assert all("SECRET_VALUE" not in n for n in notes)
    last = state["cookie_daily"]["last"]
    assert last["sent"] == ["Muse2", "Muse4"] and not last["error"]
    assert ("Muse4", "bilibili") in mt.cookie_recent  # [[cookie: bilibili]] sau do dung lai file nay


def test_cookie_daily_failure_records_error(env, monkeypatch):
    state, jobs, notes, _ = env

    def boom(*a, **k):
        raise media_fetch.FetchError("FoxProfile tắt")
    monkeypatch.setattr(media_fetch, "make_cookies", boom)
    mt.cookie_daily_run([CHAT])
    assert jobs == [] and state["cookie_daily"]["last"]["error"] == "FoxProfile tắt"
