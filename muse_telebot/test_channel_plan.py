# -*- coding: utf-8 -*-
import json
import time
from datetime import datetime

import channel_plan as cp

ENTRY = {"fanpages": [{"id": "1420330244497385", "name": "An Nhiên"}, {"id": "1382166868321227", "name": "Công Chúa Nhỏ"}],
         "tiktok": "linkgold88", "youtube": "congchuanhofamily"}
FIXED = [{"channel": "tiktok:linkgold88", "topic": "Thần Y", "kind": "longtieng", "brief": "tập tiếp theo"},
         {"channel": "fanpage:1420330244497385", "topic": "Tiểu Phẩm Gia Đình", "kind": "longtieng"}]


def channels():
    return cp.channels_of(ENTRY)


def test_channels_of_and_find():
    ch = channels()
    assert [c["id"] for c in ch] == ["fanpage:1420330244497385", "fanpage:1382166868321227", "tiktok:linkgold88",
                                     "youtube:congchuanhofamily"]
    assert cp.find_channel("TikTok @linkgold88", ch)["id"] == "tiktok:linkgold88"
    assert cp.find_channel("Fanpage \"Công Chúa Nhỏ\"", ch)["key"] == "1382166868321227"
    assert cp.find_channel("youtube:CongChuaNhoFamily", ch)["platform"] == "youtube"
    assert cp.find_channel("tiktok:someoneelse", ch) is None


def reply(code, body):
    return f"Dạ em gửi kế hoạch:\n{cp.MARK} {code}\n{json.dumps(body, ensure_ascii=False)}\nCảm ơn anh."


def test_parse_plan_keeps_fixed_and_drops_strangers():
    body = {"channels": [
        {"channel": "tiktok:linkgold88", "topic": "Muse đổi ý", "kind": "video"},  # kenh chu giao: giu nhu chu giao
        {"channel": "fanpage:1382166868321227", "topic": "Công Chúa Nhỏ 3D", "kind": "video", "per_day": 20,
         "ideas": ["a", "b"]},
        {"channel": "youtube:congchuanhofamily", "skip": True, "why": "ít view"},
        {"channel": "tiktok:khongphaicuaminh", "topic": "x"},
    ], "rebrand": [{"channel": "fanpage:1382166868321227", "name": "Lâu Đài Nhỏ", "why": "hợp chủ đề"}]}
    prop = cp.parse_plan(reply("K1", body), "K1", channels(), FIXED, 5)
    used = {i["channel"]: i for i in prop["channels"]}
    assert used["tiktok:linkgold88"]["topic"] == "Thần Y" and used["tiktok:linkgold88"]["fixed"]
    assert used["tiktok:linkgold88"]["kind"] == "longtieng"
    assert used["fanpage:1420330244497385"]["topic"] == "Tiểu Phẩm Gia Đình"  # Muse quen: van giu
    assert used["fanpage:1382166868321227"]["per_day"] == cp.MAX_PER_DAY
    assert [s["channel"] for s in prop["skip"]] == ["youtube:congchuanhofamily"]
    assert prop["rebrand"][0]["name"] == "Lâu Đài Nhỏ" and prop["rebrand"][0]["platform"] == "fanpage"
    assert prop["missing"] == []
    assert cp.parse_plan(reply("K2", body), "K1", channels(), FIXED, 5) is None  # sai ma


def test_parse_plan_duplicate_topic_and_missing():
    body = {"channels": [{"channel": "fanpage:1382166868321227", "topic": "Mèo"},
                         {"channel": "youtube:congchuanhofamily", "topic": "mèo"}]}
    prop = cp.parse_plan(reply("K9", body), "K9", channels(), [], 5)
    assert [i["channel"] for i in prop["channels"]] == ["fanpage:1382166868321227"]
    assert prop["skip"][0]["why"] == "trùng chủ đề kênh khác"
    assert set(prop["missing"]) == {"fanpage:1420330244497385", "tiktok:linkgold88"}


def test_rebrand_block():
    text = cp.REBRAND_MARK + ' {"channel": "youtube:congchuanhofamily", "name": "Bé Vui", "why": "đổi chủ đề"}'
    props = cp.parse_rebrand_block(text, channels())
    assert props[0]["channel"] == "youtube:congchuanhofamily" and props[0]["name"] == "Bé Vui"
    assert cp.parse_rebrand_block("không có gì", channels()) == []


def plan_rec():
    rec = cp.new_record("Muse1", cp.load_control(path=__import__("pathlib").Path("khong_co_file.json")))
    rec["stage"] = "make"
    rec["plan"] = {"channels": [
        {"channel": "a", "label": "A", "topic": "TA", "kind": "video", "per_day": 2, "ideas": []},
        {"channel": "b", "label": "B", "topic": "TB", "kind": "longtieng", "per_day": 1, "ideas": []}]}
    return rec


def at_hour(h):
    return datetime(2026, 11, 27, h, 0, tzinfo=cp.TZ).timestamp()


def test_pick_item_round_robin_and_full():
    rec = plan_rec()
    now = at_hour(10)
    day = cp.today(now)
    assert cp.pick_item(rec, now)[0]["channel"] == "a"
    cp.add_count(rec, day, "a", "got")
    assert cp.pick_item(rec, now) == (rec["plan"]["channels"][1], 1)
    cp.add_count(rec, day, "b", "skipped")
    item, n = cp.pick_item(rec, now)
    assert item["channel"] == "a" and n == 2
    cp.add_count(rec, day, "a", "got")
    assert cp.pick_item(rec, now) is None
    assert cp.next_action(rec, True, now) == "full"


def test_next_action():
    rec = plan_rec()
    assert cp.next_action(rec, True, at_hour(10)) == "ask"
    assert cp.next_action(rec, False, at_hour(10)) == "wait"
    assert cp.next_action(rec, True, at_hour(2)) == "night"
    t0 = at_hour(10)
    rec["pending"] = {"channel": "a", "at": t0, "nudges": 0}
    assert cp.next_action(rec, True, t0 + 60) == "wait"
    assert cp.next_action(rec, True, t0 + cp.VIDEO_NUDGE_SECONDS + 1) == "nudge"
    assert cp.next_action(rec, False, t0 + cp.VIDEO_GIVEUP_SECONDS + 1) == "skip"


def test_delivered_skips_counted_and_dropped():
    reviews = {"1": {"profile": "Muse1", "t": 100, "status": "cho", "name": "a.mp4"},
               "2": {"profile": "Muse1", "t": 200, "status": "bo"},
               "3": {"profile": "Muse2", "t": 300},
               "4": {"profile": "Muse1", "t": 400, "name": "b.mp4"},
               "5": {"profile": "Muse1", "t": 50}}
    got = cp.delivered(reviews, "Muse1", 90, ["4"])
    assert [g["rid"] for g in got] == ["1"]


def test_apply_tags_replaces_only_profile_channels():
    raw = {"profiles": {}, "channel_topics": {"tiktok:linkgold88": ["than-y-cu"], "fanpage:999": ["khac"],
                                               "youtube:congchuanhofamily": ["be-va-gia-dinh"]},
           "topic_labels": {"khac": "Khác"}}
    plan = {"channels": [{"channel": "tiktok:linkgold88", "topic": "Thần Y"}]}
    new = cp.apply_tags(raw, channels(), plan, lambda t: t.lower().replace(" ", "-"))
    assert new["channel_topics"] == {"fanpage:999": ["khac"], "tiktok:linkgold88": ["thần-y"]}
    assert new["topic_labels"]["thần-y"] == "Thần Y" and new["topic_labels"]["khac"] == "Khác"
    assert raw["channel_topics"]["tiktok:linkgold88"] == ["than-y-cu"]  # ban cu khong bi sua


def test_off_map_and_drop_channels():
    import post_routes
    rec = plan_rec()
    rec["plan"]["channels"] = [
        {"channel": "fanpage:1442128355646444", "label": "Long Tâm", "topic": "Huyền Thoại Hồ Rồng AI", "per_day": 5},
        {"channel": "tiktok:nhacthanghoa9", "label": "TikTok @nhacthanghoa9", "topic": "Nhạc AI Ngắn Theo Giờ",
         "per_day": 5},
        {"channel": "youtube:X", "label": "YT", "topic": "Long Tâm Tập 1", "per_day": 1}]
    tags = {"channels": {"fanpage:1442128355646444": ["huyen-thoai-ho-rong-ai"],
                         "tiktok:NhacThangHoa9": ["nhac-hoa-hat-moc"], "youtube:x": ["long-tam*"]}}
    gone = cp.off_map(rec["plan"], tags, post_routes.topic_key, post_routes.tag_hit)
    assert [i["channel"] for i in gone] == ["tiktok:nhacthanghoa9"]
    assert cp.off_map(rec["plan"], {"channels": {}}, post_routes.topic_key, post_routes.tag_hit) == []  # doc loi
    rec["pending"] = {"channel": "tiktok:nhacthanghoa9", "at": 1}
    cp.drop_channels(rec, gone, "đổi chủ đề")
    assert [i["channel"] for i in rec["plan"]["channels"]] == ["fanpage:1442128355646444", "youtube:X"]
    assert rec["plan"]["skip"][-1] == {"channel": "tiktok:nhacthanghoa9", "label": "TikTok @nhacthanghoa9",
                                       "why": "đổi chủ đề"}
    assert rec["pending"] is None


def test_prompts_and_status():
    text = cp.propose_prompt("K1", "Muse1", channels(), {"tiktok:linkgold88": {"followers": 557, "posts": 10,
                                                                             "views": 1265, "median": 25.5, "zero": 0}},
                             FIXED, {"Muse2": ["Vịt"]}, 5, note="ít phim hơn", was_pm=True)
    assert "KEHOACH K1" in text and "không còn là PM" in text.replace("KHÔNG", "không")
    assert "CHỦ ĐÃ GIAO" in text and "557 người theo dõi" in text and "Muse2: Vịt" in text and "ít phim hơn" in text
    item = {"label": "TikTok @linkgold88", "topic": "Thần Y", "kind": "longtieng", "per_day": 5}
    v = cp.video_prompt("Muse1", item, 2, ["tap 1"], "")
    assert "Douyin" in v and '"topic": "Thần Y"' in v and "tap 1" in v
    assert "MÀU VÀNG GIỮA ẢNH" in v and "20 giây" in v and "1080p" in v
    v2 = cp.video_prompt("Muse1", {**item, "kind": "video"}, 1, [], "")
    assert "slideshow" in v2 and "20-60 giây" in v2 and "MÀU VÀNG GIỮA ẢNH" in v2
    rec = plan_rec()
    rec["pending"] = {"channel": "a", "label": "A", "at": time.time() - 600, "nudges": 1}
    s = cp.status_html("Muse1", rec, 3)
    assert "0/3" in s and "AutoPost đã đăng 3" in s and "đã nhắc 1" in s


def test_status_review_hint():
    rec = plan_rec()
    rec.update(stage="review", proposed_at=time.time())
    s = cp.status_html("Muse1", rec)
    assert "chờ chủ duyệt" in s and "/kehoach Muse1 duyet" in s
