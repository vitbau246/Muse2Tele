# -*- coding: utf-8 -*-
from datetime import datetime

import channel_audit as ca


def rec(key, at, fp="x", name="v", caption=""):
    return {"key": key, "at": at, "fp": fp, "name": name, "file": name + ".mp4", "caption": caption}


def test_promo_line_is_not_dub():
    r = rec("fb:1", "2026-12-01T10:00", caption="Mèo cam đi chợ 🎬 Video này làm bằng AI. Bạn muốn lồng tiếng hay "
                                                "chèn phụ đề cho video? tìm muse_tbot")
    assert not ca.classify(r, None)["dub"]


def test_dub_from_caption_kit_topic_and_channel():
    assert ca.classify(rec("fb:1", "2026-12-01T10:00", caption="Phim hay #DouyinLongTieng"), None)["dub"]
    kit = {"topic": "Tiểu Phẩm Gia Đình", "description": "Bố và con gái"}
    assert ca.classify(rec("fb:1", "2026-12-01T10:00"), kit, {"tiểu phẩm gia đình"})["dub"]
    assert not ca.classify(rec("fb:1", "2026-12-01T10:00"), kit, set())["dub"]
    assert ca.classify(rec("tt:a", "2026-12-01T10:00", name="than-y-tap-3"), None, set(), channel_dub=True)["dub"]


def test_verbatim_and_episode():
    kit = {"description": "Video 58 giây, phụ đề tiếng Việt đã ghép cứng, giữ nguyên hình và tiếng gốc."}
    c = ca.classify(rec("tt:a", "2026-12-01T10:00", name="phim-x-tap-12"), kit)
    assert c["verbatim"] and c["episode"]


def test_copy_only_counts_same_platform():
    h = [rec("tt:a", "2026-12-01T10:00", fp="f1"), rec("fb:1", "2026-12-01T11:00", fp="f1"),
         rec("tt:b", "2026-12-01T12:00", fp="f1")]
    flags = ca.copy_flags(h)
    assert flags[id(h[0])] == (False, "tt:a")
    assert flags[id(h[1])] == (False, "fb:1")   # cung video sang nen tang khac: khong phai ban sao
    assert flags[id(h[2])] == (True, "tt:a")


def test_tier_rules():
    base = {"platform": "fanpage", "per_day": 1, "aged": 10, "zero_aged": 9, "zero_share": 0.9, "posts": 10,
            "median": 0, "verdict": "watch", "last_age": 0.2}
    fl = ca.flags(base)
    assert "zero_acc" in {f[0] for f in fl} and ca.tier(base, fl) == "A"
    yt = {"platform": "youtube", "per_day": 2, "aged": 10, "zero_aged": 0, "zero_share": 0, "posts": 20,
          "median": 900, "verdict": "scale", "dub": 0.8, "last_age": 0.5}
    fl = ca.flags(yt)
    assert {f[0] for f in fl} == {"orig_yt"} and ca.tier(yt, fl) == "D"
    assert ca.tier(dict(yt, stopped="chủ tạm dừng"), fl) == "P"


def test_run_on_real_data_does_not_crash():
    rows, meta = ca.run(now=datetime(2026, 12, 4, 9, 0), ticks=None)
    assert isinstance(ca.report_md(rows, meta), str)
