# -*- coding: utf-8 -*-
from pathlib import Path

import pytest

import media_fetch as mf


def test_parse_request_kinds():
    assert mf.parse_request(["https://v.douyin.com/abc123/", "video"]) == ("https://v.douyin.com/abc123/", "video")
    assert mf.parse_request(["https://youtu.be/x1 | mp3"]) == ("https://youtu.be/x1", "mp3")
    assert mf.parse_request(["https://www.instagram.com/p/AbC/", "Ảnh"]) == ("https://www.instagram.com/p/AbC/", "anh")
    assert mf.parse_request(["https://www.tiktok.com/@a/video/1."]) == ("https://www.tiktok.com/@a/video/1", "")
    assert mf.parse_request(["không có link", "video"]) == (None, "")
    # link Douyin chia se kem chu (copy tu app): lay dung link
    raw = "7.66 复制打开抖音，看看【某某的作品】 https://v.douyin.com/iRNBho6u/ ZzG:/ 08/11"
    assert mf.parse_request([raw, "âm thanh"]) == ("https://v.douyin.com/iRNBho6u/", "mp3")


def test_platform():
    assert mf.platform("https://v.douyin.com/abc/") == "douyin"
    assert mf.platform("https://www.iesdouyin.com/share/video/1/") == "douyin"
    assert mf.platform("https://vt.tiktok.com/ZS1/") == "tiktok"
    assert mf.platform("https://youtu.be/x") == "youtube"
    assert mf.platform("https://fb.watch/x") == "facebook"
    assert mf.platform("https://x.com/a/status/1") == "x"
    assert mf.platform("https://www.xiaohongshu.com/explore/1") == "xiaohongshu"
    assert mf.platform("https://example.com/v.mp4") == "web"
    assert mf.platform("https://notdouyin.com/v") == "web"


def test_needs_login():
    assert mf.needs_login("Sign in to confirm you're not a bot")
    assert mf.needs_login("Fresh cookies (not necessarily logged in) are needed")
    assert not mf.needs_login("HTTP Error 404: Not Found")


def test_ytdlp_retry_uses_cookie_then_drops_subs(tmp_path, monkeypatch):
    calls = []

    def fake(url, folder, kind, cookie, log, subs):
        calls.append((cookie, subs))
        if len(calls) == 1:
            raise mf.FetchError("Sign in to confirm you're not a bot")
        if len(calls) == 2:
            raise mf.FetchError("Unable to download video subtitles for 'vi': HTTP Error 429")
        return [tmp_path / "goc.mp4"], {"title": "t"}
    monkeypatch.setattr(mf, "ytdlp_fetch", fake)
    monkeypatch.setattr(mf, "cookie_file", lambda refresh=False, log=None: Path("c.txt"))
    files, meta = mf.ytdlp_with_retry("https://youtu.be/x", tmp_path, "video", sleep=lambda s: None)
    assert meta["title"] == "t"
    assert calls == [(None, True), (Path("c.txt"), True), (Path("c.txt"), False)]


def test_ytdlp_retry_stops_on_too_long(tmp_path, monkeypatch):
    def fake(*a):
        raise mf.FetchError("video dài 90 phút, quá giới hạn 60 phút")
    monkeypatch.setattr(mf, "ytdlp_fetch", fake)
    with pytest.raises(mf.FetchError, match="quá giới hạn"):
        mf.ytdlp_with_retry("https://youtu.be/x", tmp_path, "video", sleep=lambda s: None)


def test_finalize_names_and_rejects_zero_file(tmp_path, monkeypatch):
    monkeypatch.setattr(mf, "ffmpeg_exe", lambda: None)
    (tmp_path / "goc.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"x" * 5000)
    (tmp_path / "goc.vi.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nxin chao\n", encoding="utf-8")
    out = mf.finalize(tmp_path, [tmp_path / "goc.mp4", tmp_path / "goc.vi.srt"], "video")
    assert [p.name for p in out] == ["video.mp4", "phude_vi.srt"]
    (tmp_path / "x.jpg").write_bytes(b"\x00" * 5000)
    with pytest.raises(mf.FetchError, match="hỏng"):
        mf.finalize(tmp_path, [tmp_path / "x.jpg"], "anh")


def test_finalize_images_and_music(tmp_path, monkeypatch):
    monkeypatch.setattr(mf, "ffmpeg_exe", lambda: None)
    for name in ("p1.webp", "p2.jpg", "bgm.mp3"):
        (tmp_path / name).write_bytes(b"\xff" * 3000)
    out = mf.finalize(tmp_path, [tmp_path / "p1.webp", tmp_path / "p2.jpg", tmp_path / "bgm.mp3"], "anh")
    assert [p.name for p in out] == ["anh_01.webp", "anh_02.jpg", "audio.mp3"]


def test_fetch_falls_back_to_gallery_for_image_posts(tmp_path, monkeypatch):
    img = tmp_path / "gallery" / "01.jpg"
    img.parent.mkdir()
    img.write_bytes(b"\xff" * 3000)

    def no_video(*a, **k):
        raise mf.FetchError("No video formats found")
    monkeypatch.setattr(mf, "ytdlp_with_retry", no_video)
    monkeypatch.setattr(mf, "gallery_fetch", lambda url, folder, log=None: [img])
    res = mf.fetch("https://www.instagram.com/p/AbC/", tmp_path, "")
    assert res["method"] == "gallery-dl" and Path(res["files"][0]).name == "anh_01.jpg"
    assert (tmp_path / "info.json").is_file()


def test_fetch_error_collects_reasons(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise mf.FetchError("HTTP Error 404")
    monkeypatch.setattr(mf, "ytdlp_with_retry", boom)
    with pytest.raises(mf.FetchError, match="yt-dlp: HTTP Error 404"):
        mf.fetch("https://youtu.be/x", tmp_path, "video")


class _FakeFox:
    running = True

    def __init__(self, profile, log=None):
        self.tab, self.calls, self.open = None, [], [{"index": 0, "url": "https://muse.ai/", "active": True}]
        _FakeFox.last = self

    def ensure(self):
        return not _FakeFox.running

    def supports_tab(self):
        return True

    def tab_new(self, url=None):
        self.open = [{**t, "active": False} for t in self.open] + [{"index": 1, "url": url, "active": True}]
        return self.open

    def tabs(self):
        return self.open

    def tab_close(self, idx):
        self.calls.append(("close", idx))
        self.open = [t for t in self.open if t["index"] != idx]
        return self.open

    def stop(self):
        self.calls.append(("stop",))


def _fake_fox(monkeypatch, running):
    import sys
    import types
    mod = types.ModuleType("foxprofile_client")
    mod.FoxProfileBrowser = _FakeFox
    monkeypatch.setitem(sys.modules, "foxprofile_client", mod)
    _FakeFox.running = running
    monkeypatch.setattr(mf, "profile_running", lambda name=None: False)
    monkeypatch.setattr(mf, "cookie_file", lambda refresh=False, log=None: None)


def test_download_browser_running_profile_uses_own_tab(monkeypatch):
    _fake_fox(monkeypatch, running=True)
    with mf.DownloadBrowser() as fb:
        assert fb.tab == 1  # moi thao tac vao tab rieng, khong dung tab chat Muse
    assert fb.calls == [("close", 1)] and fb.tab is None  # dong tab rieng, KHONG tat profile
    assert not mf.browser_busy()


def test_download_browser_launched_profile_is_stopped(monkeypatch):
    _fake_fox(monkeypatch, running=False)
    with mf.DownloadBrowser() as fb:
        assert fb.tab is None
    assert fb.calls == [("stop",)]
    assert not mf.browser_busy()


# ---------- cookie gui Muse ----------

JAR = "\n".join([
    "# Netscape HTTP Cookie File", "",
    ".youtube.com\tTRUE\t/\tTRUE\t0\tLOGIN_INFO\ta",
    ".google.com\tTRUE\t/\tTRUE\t0\tSID\tg",
    "#HttpOnly_.www.youtube.com\tTRUE\t/\tTRUE\t0\tVISITOR_INFO1_LIVE\tv",
    ".notyoutube.com\tTRUE\t/\tTRUE\t0\tX\tx",
    ".bilibili.com\tTRUE\t/\tFALSE\t0\tbuvid3\tb",
])


def test_parse_cookie_sites():
    assert mf.parse_cookie_sites(["YouTube, tiktok / FB + bili"]) == ["youtube", "tiktok", "facebook", "bilibili"]
    assert mf.parse_cookie_sites(["<nền tảng>"]) == []
    assert mf.parse_cookie_sites(["yt yt douyin"]) == ["youtube", "douyin"]


def test_filter_cookies_keeps_only_platform_domains():
    body, n, names = mf.filter_cookies(JAR, ("youtube.com",))
    assert n == 2 and names == ["LOGIN_INFO", "VISITOR_INFO1_LIVE"]
    assert "google.com" not in body and "notyoutube" not in body and body.startswith("# Netscape")


def test_make_cookies_refreshes_and_splits(tmp_path, monkeypatch):
    jar = tmp_path / "jar.txt"
    monkeypatch.setattr(mf, "COOKIE_FILE", jar)
    visited = []

    class B:
        def __init__(self, log=None, stop=False):
            assert stop  # phai tat profile moi xuat duoc cookie moi

        def __enter__(self):
            class F:
                def navigate(self, url, wait_until="load"):
                    visited.append(url)
            return F()

        def __exit__(self, *exc):
            jar.write_text(JAR, encoding="utf-8")  # gia lap: tat profile -> xuat cookie
    monkeypatch.setattr(mf, "DownloadBrowser", B)
    res = mf.make_cookies(["youtube", "tiktok", "bilibili"], tmp_path / "out", sleep=lambda s: None)
    assert visited == ["https://www.youtube.com/", "https://www.tiktok.com/", "https://www.bilibili.com/"]
    yt, tt, bl = res
    assert yt["count"] == 2 and yt["logged_in"] and yt["fresh"] and Path(yt["path"]).name == "cookies_youtube.txt"
    assert tt["count"] == 0 and not tt["path"]
    assert bl["count"] == 1 and not bl["logged_in"]
    assert "google.com" not in Path(yt["path"]).read_text(encoding="utf-8")
