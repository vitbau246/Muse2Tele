# -*- coding: utf-8 -*-
"""pytest social_post/test_delete_post.py (phan khong can trinh duyet)"""
import json
from datetime import date, datetime

import delete_post as dp


def test_snippet_and_norm():
    assert dp.snippet("Chân váy dài thả áo ngoài là mất eo 😍 #ootd") == "chân váy dài thả áo ngoài"
    assert dp.snippet("#a #b\nNàng thấy bước nào thay đổi nhiều nhất?") == "nàng thấy bước nào thay đổi"
    assert dp.snippet("") == ""
    assert "chân váy dài thả áo ngoài" in dp.norm("Chân váy dài thả áo ngoài là mất eo, thêm cái đai")


def test_fb_row_time_formats():
    today = date(2026, 11, 18)
    row = "Không có nội dung văn bản | \xa0 | Đã đăng\xa0•\xa0 | Hôm nay lúc 19:33 | 69 | 64"
    assert dp.fb_row_time(row, today) == datetime(2026, 11, 18, 19, 33)
    assert dp.fb_row_time("x | Hôm qua lúc 22:40", today) == datetime(2026, 11, 17, 22, 40)
    assert dp.fb_row_time("x | 16 tháng 11 lúc 21:35", today) == datetime(2026, 11, 16, 21, 35)
    assert dp.fb_row_time("x | 20 tháng 12 lúc 08:00", today) == datetime(2025, 12, 20, 8, 0)
    assert dp.fb_row_time("x | November 3 at 9:05 PM", today) == datetime(2026, 11, 3, 21, 5)
    assert dp.fb_row_time("x | 24 tháng 5, 2025 | 11", today) is None  # khong co gio: khong khop


def test_fb_match_skips_story_and_other_text():
    today = date(2026, 11, 18)
    exp = [(datetime(2026, 11, 18, 19, 33), {"caption": "Cùng 1 chiếc chân váy kaki dáng A"})]
    assert dp.fb_match("Không có nội dung văn bản | | Hôm nay lúc 19:31", exp, today)
    assert not dp.fb_match("Tin dạng ảnh | | Hôm nay lúc 19:33", exp, today)
    assert not dp.fb_match("Không có nội dung văn bản | | Hôm nay lúc 19:20", exp, today)
    assert not dp.fb_match("Bài khác hẳn về nấu ăn | | Hôm nay lúc 19:33", exp, today)
    assert dp.fb_match("Cùng 1 chiếc chân váy kaki dáng A thả áo | | Hôm nay lúc 19:33", exp, today)


def test_posts_to_delete_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(dp, "DATA_DIR", tmp_path)
    monkeypatch.setattr(dp, "QUEUE_DIR", tmp_path / "q")
    (tmp_path / "posted_history.json").write_text(json.dumps([
        {"name": "tap-1", "ver": 1, "key": "yt:me", "at": "2026-11-18T10:05", "file": "20261118-101000_tap-1.mp4",
         "profile": "M"},
        {"name": "tap-1", "ver": 2, "key": "yt:me", "at": "2026-11-19T10:05", "profile": "M"}]), encoding="utf-8")
    (tmp_path / "auto_post_events.jsonl").write_text(json.dumps(
        {"file": "tap-1.mp4", "platform": "youtube", "result": "done", "detail": "https://youtu.be/abcdefghijk",
         "caption": "Tiêu đề tập một\nmô tả"}) + "\n", encoding="utf-8")
    got = dp.posts_to_delete("tap-1", 1, "yt:me")
    assert len(got) == 1 and got[0]["url"] == "https://youtu.be/abcdefghijk"
    assert got[0]["caption"].startswith("Tiêu đề tập một")
