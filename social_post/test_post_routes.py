# -*- coding: utf-8 -*-
"""python -m pytest social_post/test_post_routes.py  (Bang dang bai co routes: dang lien profile)"""

import json
from datetime import datetime, timedelta

import pytest

import auto_post
import post_routes as pr

PROFILES = {
    "A": {"fanpages": [{"id": "111", "name": "Trang A"}], "tiktok": "acc_a", "youtube": "ChanA", "max_per_day": 0},
    "B": {"fanpages": [{"id": "222", "name": "Trang B"}, {"id": "333", "name": "Trang B2"}], "tiktok": "acc_b",
          "youtube": "ChanB", "max_per_day": 1},
}


def test_without_routes_targets_keep_the_old_ids():
    t = pr.targets(PROFILES, {}, "A", ["tiktok", "fanpage", "youtube"])
    assert {k: (v["holder"], v["keys"]) for k, v in t.items()} == {
        "fanpage": ("A", ["111"]), "tiktok": ("A", ["acc_a"]), "youtube": ("A", ["ChanA"])}
    # unticked platform: no target; platform with nothing held: placeholder (waits as "chua map")
    assert pr.targets(PROFILES, {}, "C", ["tiktok"]) == {"tiktok": {"platform": "tiktok", "holder": "C", "keys": []}}


def test_routes_add_channels_of_other_profiles():
    routes = {"A": {"youtube": ["chanb", "ChanA"], "fanpage": ["222", "333", "111"], "tiktok": []}}
    t = pr.targets(PROFILES, routes, "A", ["tiktok", "fanpage", "youtube"])
    assert t["youtube:ChanB"] == {"platform": "youtube", "holder": "B", "keys": ["ChanB"]}
    assert t["youtube"]["keys"] == ["ChanA"]
    assert t["fanpage@B"]["keys"] == ["222", "333"] and t["fanpage"]["keys"] == ["111"]
    assert t["tiktok"]["keys"] == []  # routed to nothing
    assert pr.target_label("youtube:ChanB", "B") == "YouTube @ChanB (B)"
    assert pr.target_label("fanpage@B") == "Fanpage (B)" and pr.target_label("tiktok") == "TikTok"
    e = pr.resolved_entry(PROFILES, routes, "A")
    assert e["youtube"] == "ChanB, @ChanA" and e["holders"] == ["A", "B"]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    queue = tmp_path / "queue"
    for name, value in {"DATA_DIR": data, "QUEUE_DIR": queue, "JOBS_DIR": data / "jobs", "LOG_DIR": tmp_path / "logs",
                        "MAP_FILE": data / "post_map.json", "HISTORY_FILE": data / "hist.json",
                        "STATE_FILE": data / "state.json", "EVENTS_FILE": data / "events.jsonl",
                        "CONTROL_FILE": data / "control.json", "STATUS_FILE": data / "status.json",
                        "GAP_FILE": data / "gaps.json", "REQUIRE_KIT": False, "STABLE_SECONDS": 0,
                        "MIN_GAP_MIN": 0, "GLOBAL_GAP_SEC": 0}.items():
        monkeypatch.setattr(auto_post, name, value)
    # kenh mang dung chung (net_slot): file rieng cua test, khong cho AutoPost that dang chay tren may
    monkeypatch.setattr(auto_post.net_slot, "SLOT_FILE", data / "net_slot.json")
    monkeypatch.setattr(auto_post.net_slot, "LAST_FILE", data / "net_slot_last.json")
    monkeypatch.setattr(auto_post, "HOLDER_TICKS", {})
    calls = []

    def fake(platform):
        def post(profile, holder, keys, item, caption, dry, tag=""):
            calls.append((profile, holder, platform, list(keys), tag))
            prefix = {"fanpage": "fb:", "tiktok": "tt:", "youtube": "yt:"}[platform]
            auto_post.record_posts(profile, platform, auto_post.fingerprint(item),
                                   [prefix + (k if platform == "fanpage" else k.lower()) for k in keys])
            return 0
        return post

    monkeypatch.setattr(auto_post, "POSTERS", {p: fake(p) for p in pr.PLATFORMS})
    (queue / "A").mkdir(parents=True)
    return {"data": data, "queue": queue, "calls": calls}


def write_map(env, routes):
    (env["data"] / "post_map.json").write_text(json.dumps({"profiles": PROFILES, "routes": routes}), encoding="utf-8")


def run_all(profile, state):
    for _ in range(6):  # 1 dich moi vong
        auto_post.process_profile(profile, state, dry=False)


def test_video_goes_to_routed_channels_in_their_holders_browser(env):
    write_map(env, {"A": {"youtube": ["ChanA", "ChanB"], "fanpage": ["222"]}})
    (env["queue"] / "A" / "v1.mp4").write_bytes(b"video-1")
    profile = {"name": "A", "auto_post_tiktok": True, "auto_post_fanpage": True, "auto_post_youtube": True}
    state = {}
    run_all(profile, state)
    assert sorted(env["calls"]) == sorted([
        ("A", "A", "tiktok", ["acc_a"], ""),
        ("A", "B", "fanpage", ["222"], "fanpage@B"),
        ("A", "A", "youtube", ["ChanA"], ""),
        ("A", "B", "youtube", ["ChanB"], "youtube:ChanB"),
    ])
    assert (env["queue"] / "A" / "done").is_dir() and not (env["queue"] / "A" / "v1.mp4").exists()
    events = [json.loads(x) for x in (env["data"] / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    yt_b = next(e for e in events if e["target"] == "youtube:ChanB")
    assert yt_b["holder"] == "B" and yt_b["platform"] == "youtube" and yt_b["result"] == "done"


def test_limits_belong_to_the_channel_and_are_shared_by_sources(env):
    write_map(env, {"A": {"youtube": ["ChanB"], "tiktok": [], "fanpage": []}})
    # B's channel already got a video today (max_per_day 1, from B itself)
    (env["data"] / "hist.json").write_text(json.dumps([{"fp": "x", "profile": "B", "platform": "youtube",
                                                         "key": "yt:chanb",
                                                         "at": datetime.now().isoformat(timespec="minutes")}]))
    (env["queue"] / "A" / "v2.mp4").write_bytes(b"video-2")
    profile = {"name": "A", "auto_post_youtube": True}
    state = {}
    auto_post.process_profile(profile, state, dry=False)
    target = state["A"]["v2.mp4"]["youtube:ChanB"]
    assert env["calls"] == [] and target["status"] == "pending" and "bai/ngay" in target["error"]
    assert datetime.fromisoformat(target["next_at"]) > datetime.now() + timedelta(hours=0)


def test_route_removed_drops_the_pending_target(env):
    write_map(env, {"A": {"youtube": ["ChanB"]}})
    (env["queue"] / "A" / "v3.mp4").write_bytes(b"video-3")
    (env["data"] / "control.json").write_text(json.dumps({"paused": ["B"]}))  # B paused: A's video waits
    profile = {"name": "A", "auto_post_youtube": True}
    state = {}
    auto_post.process_profile(profile, state, dry=False)
    assert list(state["A"]["v3.mp4"]) == ["youtube:ChanB"] and env["calls"] == []
    write_map(env, {})  # back to A's own channel
    auto_post.process_profile(profile, state, dry=False)
    assert env["calls"] == [("A", "A", "youtube", ["ChanA"], "")]


# ---------- chu de / tag ----------

def write_kit(item, topic):
    item.with_name(item.stem + ".post.json").write_text(
        json.dumps({"topic": topic, "title": "t", "description": "d"}), encoding="utf-8")


def test_topic_key_matches_foxprofile():
    assert pr.topic_key("Mèo Cam 3D!") == "meo-cam-3d"
    assert pr.topic_key("  Đường phố  #Vịt bầu ") == "duong-pho-vit-bau"


def test_new_topic_waits_then_goes_to_its_tagged_channels(env):
    write_map(env, {})
    item = env["queue"] / "A" / "v4.mp4"
    item.write_bytes(b"video-4")
    write_kit(item, "Mèo Cam")
    profile = {"name": "A", "auto_post_tiktok": True, "auto_post_fanpage": True, "auto_post_youtube": True}
    state = {}
    auto_post.process_profile(profile, state, dry=False)
    assert env["calls"] == []
    assert all("chu de" in t["error"] for t in state["A"]["v4.mp4"].values())
    # the owner tags B's Page 333 and A's YouTube channel with the topic; no TikTok
    mf = env["data"] / "post_map.json"
    assert pr.pin_topic("A", "Mèo Cam", "Mèo Cam", {"fanpage": ["333"], "youtube": ["ChanA"]}, mf) == "meo-cam"
    tags = pr.load_tags(mf)
    assert tags["channels"] == {"fanpage:333": ["meo-cam"], "youtube:ChanA": ["meo-cam"]}
    assert pr.source_topics(PROFILES, {}, tags, "A") == ["Mèo Cam"]
    for t in state["A"]["v4.mp4"].values():
        t["next_at"] = None
    run_all(profile, state)
    assert sorted(env["calls"]) == sorted([("A", "B", "fanpage", ["333"], "fanpage@B"),
                                           ("A", "A", "youtube", ["ChanA"], "")])
    raw = json.loads(mf.read_text(encoding="utf-8"))
    assert raw["profiles"] == PROFILES


def test_topic_tag_is_per_channel_for_every_source(env):
    write_map(env, {})
    mf = env["data"] / "post_map.json"
    pr.pin_topic("A", "Mèo", "Mèo", {"youtube": ["ChanB"]}, mf)
    # B's video of the same topic goes to the tagged channel too; a platform B does not tick is left out
    st, found = pr.topic_route(PROFILES, pr.load_tags(mf), "B", "meo", ["youtube", "tiktok"])
    assert st == "tags" and found == {"youtube": {"platform": "youtube", "holder": "B", "keys": ["ChanB"]}}
    st, found = pr.topic_route(PROFILES, pr.load_tags(mf), "B", "meo", ["tiktok"])
    assert (st, found) == ("skip", {})
    assert pr.topic_route(PROFILES, pr.load_tags(mf), "B", "", ["tiktok"]) == ("", None)


def test_topic_marked_not_posted_is_set_aside(env):
    write_map(env, {})
    pr.pin_topic("A", "Vịt", "Vịt", {}, env["data"] / "post_map.json")
    item = env["queue"] / "A" / "v5.mp4"
    item.write_bytes(b"video-5")
    write_kit(item, "vit")
    auto_post.process_profile({"name": "A", "auto_post_tiktok": True}, {}, dry=False)
    assert env["calls"] == [] and (env["queue"] / "A" / "khong_dang").is_dir() and not item.exists()
    # another source has not decided: it still waits
    assert pr.topic_route(PROFILES, pr.load_tags(env["data"] / "post_map.json"), "B", "vit", ["tiktok"])[0] == "wait"


def test_youtube_more_channels_are_held():
    profiles = {"A": {"youtube": "ChanA", "youtube_more": ["ChanA2"]}}
    t = pr.targets(profiles, {"B": {"youtube": ["chana2"]}}, "B", ["youtube"])
    assert t == {"youtube:ChanA2": {"platform": "youtube", "holder": "A", "keys": ["ChanA2"]}}
