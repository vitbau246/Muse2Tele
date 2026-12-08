# -*- coding: utf-8 -*-
import json
from pathlib import Path

import pytest

import douyin_fetch as df
import media_fetch as mf


def page(item=None, reason=None):
    res = {"item_list": [item]} if item else {"item_list": [], "filter_list": [{"filter_reason": reason}]}
    data = {"loaderData": {"video_layout": None, "video_(id)/page": {"videoInfoRes": res}}}
    return f"<script>window._ROUTER_DATA = {json.dumps(data)}</script>"


EMPTY = '<script>window._ROUTER_DATA = {"loaderData":{"video_(id)/page":{"itemId":"1","isVideoOptimize":true}}}</script>'


class Resp:
    def __init__(self, text="", headers=None):
        self.text, self.headers = text, headers or {}


class Sess:
    def __init__(self, pages):
        self.pages, self.headers, self.calls = list(pages), {}, []

    def get(self, url, **kw):
        self.calls.append(url)
        return Resp(self.pages.pop(0))


def test_aweme_id_forms():
    assert df.aweme_id("https://www.douyin.com/video/7706491631684149395") == "7706491631684149395"
    assert df.aweme_id("https://www.douyin.com/note/7622527958444108657?x=1") == "7622527958444108657"
    assert df.aweme_id("https://www.douyin.com/discover?modal_id=7639973086950853951") == "7639973086950853951"


def test_aweme_id_short_link_redirect():
    class S(Sess):
        def get(self, url, **kw):
            return Resp(headers={"Location": "https://www.iesdouyin.com/share/slides/7635876375336879226/?from=x"})
    assert df.aweme_id("https://v.douyin.com/YCL6_W0Dpk8/", S([])) == "7635876375336879226"


def test_aweme_id_user_link_rejected():
    class S(Sess):
        def get(self, url, **kw):
            return Resp(headers={"Location": "https://www.iesdouyin.com/share/user/MS4wLjAB/"} if "v.douyin" in url
                        else {})
    with pytest.raises(mf.FetchError, match="trang cá nhân"):
        df.aweme_id("https://v.douyin.com/abc/", S([]))


def test_share_item_needs_second_hit(monkeypatch):
    monkeypatch.setattr(df.time, "sleep", lambda s: None)
    s = Sess([EMPTY, page({"desc": "hi", "video": {"play_addr": {"uri": "v0200"}}})])
    assert df.share_item("1", s)["desc"] == "hi"
    assert len(s.calls) == 2


def test_share_item_deleted_is_gone(monkeypatch):
    monkeypatch.setattr(df.time, "sleep", lambda s: None)
    with pytest.raises(df.Gone, match="xoá"):
        df.share_item("1", Sess([page(reason="status_deleted")]))


def test_via_share_video_uses_original_no_watermark(tmp_path, monkeypatch):
    item = {"desc": "Thần y", "author": {"nickname": "A"},
            "video": {"duration": 25750, "play_addr": {"uri": "v0200xyz", "url_list": ["https://x/playwm/?video_id=v"]}}}
    monkeypatch.setattr(df, "share_item", lambda aid, s=None: item)
    got = []
    monkeypatch.setattr(mf, "http_download", lambda url, dest, **k: got.append(url) or Path(dest))
    files, meta = df.via_share("1", tmp_path, "video")
    assert got == ["https://aweme.snssdk.com/aweme/v1/play/?video_id=v0200xyz&ratio=default&line=0"]
    assert "playwm" not in got[0] and meta["duration"] == 25.75 and meta["uploader"] == "A"


def test_via_share_images_clean_and_music(tmp_path, monkeypatch):
    item = {"desc": "", "images": [{"url_list": ["a.webp?x", "https://p/clean1.jpeg"],
                                    "download_url_list": ["https://p/water1.jpeg"]}],
            "video": {"play_addr": {"uri": "https://music/bgm.mp3"}}}
    monkeypatch.setattr(df, "share_item", lambda aid, s=None: item)
    got = []
    monkeypatch.setattr(mf, "http_download", lambda url, dest, **k: got.append(url) or Path(dest))
    files, _ = df.via_share("1", tmp_path, "anh")
    assert got == ["https://p/clean1.jpeg", "https://music/bgm.mp3"]
    assert [f.name for f in files] == ["img_01.jpg", "goc_nhac.mp3"]


def test_fetch_stops_on_gone(tmp_path, monkeypatch):
    def gone(*a, **k):
        raise df.Gone("bài đã bị xoá")
    called = []
    monkeypatch.setattr(df, "via_share", gone)
    monkeypatch.setattr(df, "via_snapvidbox", lambda *a, **k: called.append(1))
    with pytest.raises(mf.FetchError, match="xoá"):
        df.fetch("https://www.douyin.com/video/7706491631684149395", tmp_path, "video")
    assert not called


def test_fetch_falls_through_to_snapvidbox(tmp_path, monkeypatch):
    def bad(*a, **k):
        raise mf.FetchError("trang chia sẻ Douyin không trả dữ liệu")
    monkeypatch.setattr(df, "via_share", bad)
    monkeypatch.setattr(df, "via_snapvidbox", lambda *a, **k: ([tmp_path / "goc.mp4"], {"title": "t"}))
    files, meta, method = df.fetch("https://www.douyin.com/video/7706491631684149395", tmp_path, "video")
    assert method == "Douyin/SnapVidBox"


def test_best_play_prefers_highest_h264():
    detail = {"aweme_detail": {"video": {"bit_rate": [
        {"is_h265": 1, "bit_rate": 9, "play_addr": {"height": 1920, "url_list": ["h265_1080"]}},
        {"is_h265": 0, "bit_rate": 5, "play_addr": {"height": 1920, "url_list": ["h264_1080"]}},
        {"is_h265": 0, "bit_rate": 3, "play_addr": {"height": 1280, "url_list": ["h264_720"]}}]}}}
    assert df.best_play(detail) == "h264_1080"


# ---------- danh sach trang ca nhan ----------

SEC = "MS4wLjABAAAApB3JkVBJg8SDxqV9Xg9G1998LOemBsgiZ2n22a2LXu7W3y2bGV88oAFca8rruimj"


def test_user_sec_uid_forms():
    assert df.user_sec_uid(f"https://m.douyin.com/share/user/{SEC}?scene_from=douyin_h5_search") == SEC
    assert df.user_sec_uid(f"https://www.douyin.com/user/{SEC}") == SEC
    assert df.user_sec_uid("https://www.douyin.com/video/7706491631684149395") is None
    assert df.user_sec_uid("https://www.bilibili.com/video/BV1x") is None


def test_user_sec_uid_short_link():
    class S(Sess):
        def get(self, url, **kw):
            return Resp(headers={"Location": f"https://www.iesdouyin.com/share/user/{SEC}/?from=x"})
    assert df.user_sec_uid("https://v.douyin.com/abc/", S([])) == SEC

    class V(Sess):
        def get(self, url, **kw):
            return Resp(headers={"Location": "https://www.iesdouyin.com/share/video/7635876375336879226/"})
    assert df.user_sec_uid("https://v.douyin.com/abc/", V([])) is None


def test_parse_card_and_author():
    assert df.author_of("骆米团的抖音 - 抖音") == "骆米团"
    it = df.parse_card({"href": "/video/7620764602204370374", "text": "置顶\n20.4万\n\nmô tả #tag",
                        "alt": "骆米团：mô tả #tag"}, "骆米团")
    assert it == {"id": "7620764602204370374", "type": "video", "url": "https://www.douyin.com/video/7620764602204370374",
                  "pinned": True, "likes": "20.4万", "desc": "mô tả #tag"}
    note = df.parse_card({"href": "/note/7622527958444108657", "text": "675\n\nbài ảnh", "alt": ""})
    assert note["type"] == "ảnh" and not note["pinned"] and note["likes"] == "675" and note["desc"] == "bài ảnh"
    assert df.parse_card({"href": "/user/x", "text": ""}) is None


class FakeBrowser:
    def __init__(self, pages):
        self.pages, self.nav = list(pages), []

    def navigate(self, url, wait_until="load"):
        self.nav.append(url)

    def evaluate(self, js):
        return self.pages.pop(0) if len(self.pages) > 1 else self.pages[0]


class FakeDB:
    def __init__(self, fb):
        self.fb = fb

    def __call__(self, log=None):
        return self

    def __enter__(self):
        return self.fb

    def __exit__(self, *exc):
        return False


def card(i):
    return {"href": f"/video/77000000000000000{i:02d}", "text": f"{i}\n\nclip {i}", "alt": f"Tác giả：clip {i}"}


def test_list_user_scrolls_until_stable(monkeypatch):
    p1 = {"ready": True, "title": "Tác giả的抖音 - 抖音", "items": [card(1), card(2)], "tail": "", "info": "x"}
    p2 = {**p1, "items": [card(1), card(2), card(3)]}
    fb = FakeBrowser([{"ready": False}, p1, p2])
    monkeypatch.setattr(mf, "DownloadBrowser", FakeDB(fb))
    res = df.list_user(f"https://www.douyin.com/user/{SEC}", sleep=lambda s: None)
    assert fb.nav == [f"https://www.douyin.com/user/{SEC}"]
    assert [x["desc"] for x in res["items"]] == ["clip 1", "clip 2", "clip 3"]
    assert res["author"] == "Tác giả" and not res["login_wall"]
    assert "1. https://www.douyin.com/video/7700000000000000001" in df.format_list(res)


def test_list_user_stops_at_login_wall(monkeypatch):
    p = {"ready": True, "title": "A的抖音 - 抖音", "items": [card(1)], "tail": "登录后查看更多作品\n立即登录"}
    fb = FakeBrowser([p])
    calls = []
    fb.evaluate = lambda js: calls.append(1) or p
    monkeypatch.setattr(mf, "DownloadBrowser", FakeDB(fb))
    res = df.list_user(f"https://www.douyin.com/user/{SEC}", sleep=lambda s: None)
    assert res["login_wall"] and len(calls) == 1 and len(res["items"]) == 1


def test_list_user_never_ready(monkeypatch):
    monkeypatch.setattr(mf, "DownloadBrowser", FakeDB(FakeBrowser([{"ready": False, "title": "验证码"}])))
    with pytest.raises(mf.FetchError, match="không hiện danh sách"):
        df.list_user(f"https://www.douyin.com/user/{SEC}", sleep=lambda s: None)
