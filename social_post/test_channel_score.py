# -*- coding: utf-8 -*-
import json
from datetime import datetime, timedelta

import channel_score as cs

NOW = datetime(2026, 12, 2, 10, 0)


def snap(at, account, platform, views, followers):
    return {"at": at.isoformat(timespec="minutes"), "platforms": [
        {"platform": platform, "account": account, "followers": followers,
         "posts": [{"views": v} for v in views]}]}


def write(tmp_path, profile, snaps):
    (tmp_path / f"{profile}.jsonl").write_text("\n".join(json.dumps(s) for s in snaps), encoding="utf-8")


def hist(key, days_ago_list):
    return [{"key": key, "at": (NOW - timedelta(days=d)).isoformat(timespec="minutes")} for d in days_ago_list]


PM = {"profiles": {"M1": {"youtube": "Good", "tiktok": "dead", "fanpages": [{"id": "111", "name": "Page"}]}}}


def board(tmp_path, history, post_map=PM, ticks=None):
    return {r["platform"]: r for r in cs.scoreboard(NOW, post_map=post_map, history=history, stats_dir=tmp_path,
                                                    ticks=ticks)}


def test_verdicts(tmp_path):
    write(tmp_path, "M1", [
        {"at": "2026-11-25T08:00", "platforms": [
            {"platform": "youtube", "account": "good", "followers": 2, "posts": []},
            {"platform": "tiktok", "account": "dead", "followers": 0, "posts": []}]},
        {"at": "2026-12-02T08:00", "platforms": [
            {"platform": "youtube", "account": "good", "followers": 10, "posts": [{"views": v} for v in (900, 700, 500)]},
            {"platform": "tiktok", "account": "dead", "followers": 0, "posts": [{"views": 0}] * 10},
            {"platform": "fanpage", "account": "111", "followers": 1, "posts": [{"views": v} for v in (80, 60, 40)]}]}])
    history = hist("yt:good", [1, 2]) + hist("tt:dead", [1, 5, 10]) + hist("fb:111", [1, 2])
    rows = board(tmp_path, history)
    assert rows["youtube"]["verdict"] == "scale" and rows["youtube"]["follow_gain"] == 8
    assert rows["tiktok"]["verdict"] == "cut" and rows["tiktok"]["zero"] == 10
    assert rows["fanpage"]["verdict"] == "keep"


def test_new_channel_is_watch_not_cut(tmp_path):
    write(tmp_path, "M1", [snap(NOW, "dead", "tiktok", [0] * 10, 0)])
    rows = board(tmp_path, hist("tt:dead", [1, 2]))  # moi dang 2 ngay: chua du CUT_MIN_DAYS
    assert rows["tiktok"]["verdict"] == "watch"


def test_paused_by_map_tick_or_idle(tmp_path):
    write(tmp_path, "M1", [snap(NOW, "dead", "tiktok", [0] * 10, 0)])
    history = hist("tt:dead", [1, 9]) + hist("yt:good", [5, 9])
    pm = dict(PM, paused_20261202={"tiktok:dead": ["x"]})
    rows = board(tmp_path, history, pm)
    assert rows["tiktok"]["verdict"] == "paused" and rows["tiktok"]["stopped"] == "chủ tạm dừng"
    rows = board(tmp_path, history, ticks={"M1": {"tiktok": False, "youtube": True, "fanpage": True}})
    assert rows["tiktok"]["stopped"] == "tắt tự đăng" and rows["tiktok"]["verdict"] == "paused"
    assert rows["youtube"]["verdict"] == "paused"  # khong dang 5 ngay, khong co so lieu
    assert rows["fanpage"]["verdict"] == "nodata"


def test_rising_and_report(tmp_path):
    write(tmp_path, "M1", [snap(NOW, "good", "youtube", [120, 90, 80, 2, 1, 0, 0, 3, 1, 2], 5)])
    rows = cs.scoreboard(NOW, post_map=PM, history=hist("yt:good", [1, 3, 8]), stats_dir=tmp_path)
    yt = next(r for r in rows if r["platform"] == "youtube")
    assert yt["rising"] and yt["verdict"] == "watch"
    text = cs.report_html(rows, now=NOW)
    assert "Bảng hiệu quả kênh" in text and "📈 đang lên" in text and "<b>YT @Good</b>" in text
    assert cs.lookup(rows)["youtube:good"] is yt
    assert "Theo dõi" in cs.verdict_line(yt)


def test_ticks_from_profiles():
    t = cs.ticks_from_profiles([{"name": "M1", "auto_post_tiktok": True, "auto_post_youtube": False}])
    assert t == {"M1": {"tiktok": True, "youtube": False, "fanpage": False}}
