# -*- coding: utf-8 -*-
"""pytest social_post/test_video_names.py"""
import json
from pathlib import Path

import video_names as vn


def touch(p: Path, data: bytes = b"x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def test_parse_variants():
    assert vn.parse("Long Tâm Tập 9 - Làng Không Tên.mp4") == ("long-tam-tap-9-lang-khong-ten", 1)
    assert vn.parse("long-tam-tap-9-lang-khong-ten-v2.mp4") == ("long-tam-tap-9-lang-khong-ten", 2)
    assert vn.parse("duyet16_capybara-di-cho_v3.mp4") == ("capybara-di-cho", 3)
    assert vn.parse("20261118-152427_duyet131_wangxiaomai-1-vi-dub.mp4") == ("wangxiaomai-1-vi-dub", 1)
    assert vn.parse("20261112-234852_bolt-phan-01-the-little-sun-v2.mp4") == ("bolt-phan-01-the-little-sun", 2)
    assert vn.parse("") == ("", 1)
    assert vn.parse("v2.mp4") == ("v2", 1)  # chi co "v2": la ten, khong phai so ban


def test_canonical():
    assert vn.canonical("abc", 1) == "abc.mp4"
    assert vn.canonical("abc", 3, ".MOV") == "abc-v3.mov"


def test_check_new_dup_revision(tmp_path):
    q = tmp_path / "Muse2"
    assert vn.check(q, "Tap 1.mp4")["action"] == "new"
    touch(q / "done" / "20261118-152427_tap-1.mp4")
    r = vn.check(q, "tap-1.mp4")
    assert r["action"] == "dup" and r["suggest"] == "tap-1-v2.mp4" and "đã đăng" in r["why"]
    r = vn.check(q, "tap-1-v2.mp4")
    assert r["action"] == "revision" and r["posted_ver"] == 1 and r["old"] == []
    # ban cu chua dang trong hang doi -> ban sua lay thay
    old = touch(q / "tap-2.mp4")
    r = vn.check(q, "Tap 2 v2.mp4")
    assert r["action"] == "revision" and r["old"] == [(1, old)] and r["name"] == "tap-2-v2.mp4"
    # file vua tai ve khong tu trung voi chinh no
    assert vn.check(q, "tap-2.mp4", exclude=old)["action"] == "new"


def test_check_bump_after_redo(tmp_path):
    q = tmp_path / "Muse2"
    touch(q / "lam_lai" / "20261118-000000_tap-3.mp4")
    r = vn.check(q, "tap-3.mp4")
    assert r["action"] == "bump" and r["ver"] == 2 and r["name"] == "tap-3-v2.mp4"


def test_rename_and_move_aside(tmp_path):
    q = tmp_path / "Muse2"
    v = touch(q / "duyet5_Tap 4.mp4")
    c = touch(q / "duyet5_Tap 4.cover1.jpg")
    new = vn.rename_with_side(v, "tap-4.mp4", [c])
    assert new.name == "tap-4.mp4" and (q / "tap-4.cover1.jpg").is_file() and not c.exists()
    moved = vn.move_aside(new, [q / "tap-4.cover1.jpg"])
    assert moved.parent.name == vn.REPLACED_DIR and not new.exists()
    assert vn.check(q, "tap-4.mp4")["action"] == "bump"


def test_old_posts_and_removed(tmp_path):
    hist = [{"name": "tap-1", "ver": 1, "key": "tt:me", "at": "2026-11-18T10:00"},
            {"name": "tap-1", "ver": 1, "key": "yt:me", "at": "2026-11-18T10:05", "url": "https://youtu.be/x"},
            {"name": "tap-9", "ver": 1, "key": "tt:me", "at": "2026-11-18T11:00"}]
    old = vn.old_posts(hist, [], "tap-1", 2, ["tt:me", "yt:me"])
    assert [o["hkey"] for o in old] == ["tt:me", "yt:me"] and old[1]["url"]
    assert vn.old_posts(hist, [], "tap-1", 1, ["tt:me"]) == []
    f = tmp_path / "removed.json"
    vn.add_removed(f, [{"name": "tap-1", "ver": 1, "hkey": "tt:me"}])
    vn.add_removed(f, [{"name": "tap-1", "ver": 1, "hkey": "tt:me"}])  # khong ghi trung
    assert len(json.loads(f.read_text(encoding="utf-8"))) == 1
    assert [o["hkey"] for o in vn.old_posts(hist, vn.load_removed(f), "tap-1", 2, ["tt:me", "yt:me"])] == ["yt:me"]
    assert vn.same_posted(hist, "tap-1", 1, ["yt:me"]) and not vn.same_posted(hist, "tap-1", 2, ["yt:me"])


def test_write_replace_only_on_change(tmp_path):
    v = touch(tmp_path / "tap-1-v2.mp4")
    data = {"key": "tap-1", "ver": 2, "old": [{"hkey": "tt:me", "ver": 1}]}
    assert vn.write_replace(v, data) is True
    assert vn.write_replace(v, data) is False
    assert vn.read_replace(vn.replace_path(v))["key"] == "tap-1"


def test_auto_post_name_guard(tmp_path, monkeypatch):
    import auto_post
    monkeypatch.setattr(auto_post, "HISTORY_FILE", tmp_path / "hist.json")
    monkeypatch.setattr(auto_post, "REMOVED_FILE", tmp_path / "removed.json")
    monkeypatch.setattr(auto_post, "DRY_RUN", False)
    monkeypatch.setattr(auto_post, "DATA_DIR", tmp_path)
    v1 = touch(tmp_path / "q" / "tap-1.mp4", b"a" * 100)
    auto_post.record_posts("Muse2", "tiktok", "fp1", ["tt:me"], v1)
    v1_reencoded = touch(tmp_path / "q2" / "tap-1.mp4", b"b" * 100)
    assert auto_post.name_status(v1_reencoded, ["tt:me"]) == (True, [])  # khac noi dung, cung ten: van la trung
    v2 = touch(tmp_path / "q" / "tap-1-v2.mp4", b"c" * 100)
    same, old = auto_post.name_status(v2, ["tt:me"])
    assert not same and [o["hkey"] for o in old] == ["tt:me"]
    vn.add_removed(tmp_path / "removed.json", [{"name": "tap-1", "ver": 1, "hkey": "tt:me"}])
    assert auto_post.name_status(v2, ["tt:me"]) == (False, [])
    assert auto_post.superseded(v1, [v1, v2]) == v2 and auto_post.superseded(v2, [v1, v2]) is None
