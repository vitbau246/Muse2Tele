"""Posting map (profile -> Facebook Page IDs + TikTok account + YouTube channel) and the Muse team
task language."""

import json

import pytest
from fastapi import HTTPException

from src.core import muse_team, post_map


@pytest.fixture()
def root(tmp_path, monkeypatch):
    data = tmp_path / "social_post" / "data"
    data.mkdir(parents=True)
    (tmp_path / "muse_telebot").mkdir()
    monkeypatch.setattr(post_map, "data_dir", lambda: data)
    monkeypatch.setattr(post_map, "config_file", lambda: data / post_map.FILE_NAME)
    monkeypatch.setattr(muse_team, "config_file", lambda: tmp_path / "muse_telebot" / muse_team.FILE_NAME)
    return tmp_path


@pytest.fixture()
def pm(tmp_path, monkeypatch):
    import src.services.profile.manager as mgr_mod

    monkeypatch.setattr(mgr_mod, "DATA_DIR", str(tmp_path / "camoufox_data"))
    monkeypatch.setattr(mgr_mod, "PROFILES_FILE", str(tmp_path / "profiles.json"))
    m = mgr_mod.ProfileManager()
    m.add_profile("p1", "", "windows")
    m.add_profile("p2", "", "windows")
    m.set_auto_post("p1", fanpage=True, tiktok=True, youtube=True)
    return m


def test_save_reads_ids_links_and_names(root):
    (root / "social_post" / "data" / "fb_pages_p1.json").write_text(
        json.dumps([{"name": "Trang A", "asset_id": "123456"}]), encoding="utf-8"
    )
    cfg = post_map.save({
        "p1": {"fanpages": "123456, https://www.facebook.com/profile.php?id=7654321",
               "tiktok": "https://www.tiktok.com/@Abc.Def?lang=vi",
               "youtube": "https://www.youtube.com/@LongTamHoRong/videos"},
        "p2": {"fanpages": "", "tiktok": ""},
    })
    assert cfg.profiles == {"p1": {"fanpages": [{"id": "123456", "name": "Trang A"},
                                                {"id": "7654321", "name": ""}], "tiktok": "abc.def",
                                   "youtube": "LongTamHoRong", "max_per_day": 0, "hours": "", "caption_lang": ""}}


@pytest.mark.parametrize("bad", [
    {"p1": {"fanpages": "123456"}, "p2": {"fanpages": "123456"}},
    {"p1": {"tiktok": "@abc"}, "p2": {"tiktok": "ABC"}},
    {"p1": {"youtube": "@LongTamHoRong"}, "p2": {"youtube": "https://youtube.com/@longtamhorong"}},
    {"p1": {"youtube": "ab"}},
    {"p1": {"youtube": "has space"}},
    {"p1": {"youtube": "@" + "x" * 31}},
    {"p1": {"fanpages": "my page"}},
])
def test_save_refuses_shared_or_bad_targets(root, bad):
    with pytest.raises(post_map.PostMapError):
        post_map.save(bad)
    assert post_map.current().profiles == {}


@pytest.mark.parametrize("raw", [
    "@LongTamHoRong", "LongTamHoRong", " LongTamHoRong ", "https://www.youtube.com/@LongTamHoRong",
    "https://youtube.com/@LongTamHoRong/videos", "youtube.com/@LongTamHoRong?si=x",
])
def test_youtube_handle_keeps_case(raw):
    assert post_map.youtube_handle(raw) == "LongTamHoRong"
    assert post_map.YOUTUBE_RE.match(post_map.youtube_handle(raw))


def test_youtube_handle_rules():
    assert post_map.youtube_handle("") == ""
    assert post_map.youtube_handle(None) == ""
    for ok in ("abc", "a.b_c-d", "x" * 30, "tên", "QuỳnhCosmos"):
        assert post_map.YOUTUBE_RE.match(post_map.youtube_handle(ok))
    # decomposed accents and percent-encoded links come out as the same NFC handle
    assert post_map.youtube_handle("Quỳnh") == "Quỳnh"
    assert post_map.youtube_handle("https://www.youtube.com/@Qu%E1%BB%B3nh") == "Quỳnh"
    for bad in ("ab", "x" * 31, "bad handle", "a/b", "a@b"):
        assert not post_map.YOUTUBE_RE.match(post_map.youtube_handle(bad))


def test_youtube_only_profile_is_kept_and_bad_file_value_dropped(root):
    cfg = post_map.save({"p1": {"youtube": "@ChanA"}})
    assert cfg.profiles["p1"]["youtube"] == "ChanA" and cfg.profiles["p1"]["fanpages"] == []
    saved = json.loads(post_map.config_file().read_text(encoding="utf-8"))
    assert saved["profiles"]["p1"]["youtube"] == "ChanA"
    post_map.config_file().write_text(json.dumps({"profiles": {
        "p1": {"youtube": "bad handle!", "tiktok": "abc"}, "p2": {"youtube": "https://www.youtube.com/@ChanB"},
    }}), encoding="utf-8")
    profiles = post_map.current().profiles
    assert profiles["p1"]["youtube"] == "" and profiles["p2"]["youtube"] == "ChanB"


def test_api_round_trip(root, pm):
    from src.api.routes import settings as routes
    from src.api.schemas.settings import PostMapUpdate

    out = routes.update_post_map(PostMapUpdate(profiles={
        "p1": {"fanpages": ["123456"], "tiktok": "@abc", "youtube": "https://www.youtube.com/@ChanA"},
    }), pm)
    assert out.profiles["p1"].tiktok == "abc" and out.profiles["p1"].youtube == "ChanA"
    row = next(r for r in routes.get_post_map(pm).rows if r.name == "p1")
    assert row.auto_post_fanpage and row.auto_post_tiktok and row.auto_post_youtube
    assert not next(r for r in routes.get_post_map(pm).rows if r.name == "p2").auto_post_youtube
    with pytest.raises(HTTPException):
        routes.update_post_map(PostMapUpdate(profiles={"p1": {"youtube": "a"}}), pm)
    with pytest.raises(HTTPException):
        routes.update_post_map(PostMapUpdate(profiles={"nobody": {"fanpages": "123456"}}), pm)


def test_limits_hours_and_caption_language(root):
    cfg = post_map.save({"p1": {"fanpages": "123456", "max_per_day": "3", "hours": "11-13,22 - 2",
                                "caption_lang": "en"}})
    entry = cfg.profiles["p1"]
    assert (entry["max_per_day"], entry["hours"], entry["caption_lang"]) == (3, "11-13, 22-2", "en")
    for bad in ({"hours": "25-3"}, {"hours": "morning"}, {"max_per_day": 101}, {"caption_lang": "xx"}):
        with pytest.raises(post_map.PostMapError):
            post_map.save({"p1": {"fanpages": "123456", **bad}})


def test_account_check_result_and_summary(root, monkeypatch):
    from src.ui.dialogs.post_map import check_lines

    assert post_map.check_result("p1") is None
    post_map.check_file("p1").write_text(json.dumps({"running": True, "started": 0}), encoding="utf-8")
    assert post_map.check_result("p1")["running"] is False  # never finished: stale
    post_map.check_file("p1").write_text(json.dumps({
        "running": False, "at": "2026-11-06 10:00",
        "fanpage": {"status": "mismatch", "missing": ["999999"], "mapped": ["999999"], "found": []},
        "tiktok": {"status": "mismatch", "account": "other", "expected": "abc"},
    }), encoding="utf-8")
    lines = check_lines(post_map.check_result("p1"))
    assert [ok for ok, _ in lines] == [True, False, False]
    assert "999999" in lines[1][1] and "@other" in lines[2][1]


def test_team_posting_options(root):
    muse_team.save("chief", "a", "manual", {}, [], {}, False, None, None, "auto", "p1")
    cfg = muse_team.current()
    assert (cfg.post_mode, cfg.post_profile) == ("auto", "p1")
    with pytest.raises(muse_team.MuseTeamError):
        muse_team.save("chief", "a", "manual", {}, [], {}, False, None, None, "later")


def test_team_task_language_is_kept_and_checked(root):
    muse_team.save("chief", "a", "manual", {}, [], {}, False, None, "en")
    assert muse_team.current().task_lang == "en"
    muse_team.save("chief", "a", "manual", {}, [], {}, False)  # None keeps it
    assert muse_team.current().task_lang == "en"
    with pytest.raises(muse_team.MuseTeamError):
        muse_team.save("chief", "a", "manual", {}, [], {}, False, None, "xx")


def test_known_tiktok_and_youtube_come_from_the_account_check(root):
    data = root / "social_post" / "data"
    assert post_map.known_tiktok("Muse 9") == "" and post_map.known_youtube("Muse 9") == []
    (data / "tt_account_Muse_9.json").write_text(json.dumps({"at": "x", "account": "@Abc.Def"}), encoding="utf-8")
    (data / "yt_channels_Muse_9.json").write_text(json.dumps({"channels": [
        {"name": "Long Tâm", "handle": "LongTamHoRong"}, {"name": "bad", "handle": "x"}, "junk"]}), encoding="utf-8")
    assert post_map.known_tiktok("Muse 9") == "abc.def"
    assert post_map.known_youtube("Muse 9") == [{"name": "Long Tâm", "handle": "LongTamHoRong"}]
    (data / "yt_channels_Muse_9.json").write_text("not json", encoding="utf-8")
    assert post_map.known_youtube("Muse 9") == []


def test_wipe_starts_once_and_reports(root, pm, monkeypatch):
    from src.api.routes import settings as routes
    from src.api.schemas.settings import PostMapWipe

    calls = []
    monkeypatch.setattr(post_map.subprocess, "Popen", lambda args, **kw: calls.append(args))
    with pytest.raises(post_map.PostMapError):  # wipe_posts.py not installed
        post_map.start_wipe("p1", ["tiktok"])
    (root / "social_post" / "wipe_posts.py").write_text("", encoding="utf-8")
    with pytest.raises(post_map.PostMapError):
        post_map.start_wipe("p1", ["bogus"])
    out = routes.wipe_post_map("p1", PostMapWipe(platforms=["tiktok", "fanpage", "bogus"], keep_today=True), pm)
    assert calls[0][-4:] == ["p1", "--platforms", "fanpage,tiktok", "--keep-today"]
    assert next(r for r in out.rows if r.name == "p1").wipe["running"]
    with pytest.raises(HTTPException):  # already running
        routes.wipe_post_map("p1", PostMapWipe(platforms=["youtube"]), pm)
    with pytest.raises(HTTPException):
        routes.wipe_post_map("nobody", PostMapWipe(platforms=["youtube"]), pm)
    post_map.wipe_file("p1").write_text(json.dumps({"running": True, "started": 0}), encoding="utf-8")
    assert post_map.wipe_result("p1")["running"] is False  # never finished: stale


# ---------- the table: any channel of any account, topics ----------


def _scan(root, profile, pages=(), tiktok="", youtube=()):
    data = root / "social_post" / "data"
    if pages:
        (data / f"fb_pages_{profile}.json").write_text(
            json.dumps([{"name": n, "asset_id": i} for i, n in pages]), encoding="utf-8")
    if tiktok:
        (data / f"tt_account_{profile}.json").write_text(json.dumps({"account": tiktok}), encoding="utf-8")
    if youtube:
        (data / f"yt_channels_{profile}.json").write_text(
            json.dumps({"channels": [{"name": h.upper(), "handle": h} for h in youtube]}), encoding="utf-8")


def test_table_routes_to_any_page_of_another_account(root):
    _scan(root, "p1", pages=[("111111", "A"), ("222222", "B"), ("333333", "C")])
    post_map.save({"p1": {"fanpages": "111111"}})
    inv = post_map.inventory(["p1", "p2"], post_map.current().profiles)
    assert [(i["key"], i["holder"], i["held"]) for i in inv["fanpage"]] == [
        ("111111", "p1", True), ("222222", "p1", False), ("333333", "p1", False)]
    cfg = post_map.save_table(["p1", "p2"], {"p1": {"max_per_day": 3}}, {
        "p1": {"fanpage": ["111111"]},
        "p2": {"fanpage": [{"key": "222222", "holder": "p1"}, "333333"]},
    })
    assert [p["id"] for p in cfg.profiles["p1"]["fanpages"]] == ["111111", "222222", "333333"]
    assert cfg.profiles["p1"]["fanpages"][1]["name"] == "B"
    assert cfg.profiles["p1"]["max_per_day"] == 3
    assert post_map.destinations(cfg.profiles, cfg.routes, "p2")["fanpage"] == [("222222", "p1"), ("333333", "p1")]
    # p1's own videos still go only to the Page it picked
    assert post_map.destinations(cfg.profiles, cfg.routes, "p1")["fanpage"] == [("111111", "p1")]


def test_table_drops_unused_channels_and_types_by_hand(root):
    post_map.save({"p1": {"fanpages": "111111, 222222", "tiktok": "abc"}})
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["222222"]}, "p2": {"tiktok": ["@newone"]}})
    assert cfg.profiles["p1"]["fanpages"] == [{"id": "222222", "name": ""}]
    assert cfg.profiles["p1"]["tiktok"] == ""
    assert cfg.profiles["p2"]["tiktok"] == "newone"  # unknown anywhere: the source's own account


def test_table_one_tiktok_per_browser(root):
    _scan(root, "p1", tiktok="abc")
    with pytest.raises(post_map.PostMapError):
        post_map.save_table(["p1", "p2"], {}, {"p2": {"tiktok": [{"key": "abc", "holder": "p1"},
                                                                 {"key": "xyz", "holder": "p1"}]}})


def test_table_several_youtube_channels_of_one_account(root):
    _scan(root, "p1", youtube=("ChanOne", "ChanTwo"))
    post_map.save({"p1": {"youtube": "ChanOne"}})
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"youtube": ["ChanOne"]}, "p2": {"youtube": ["chantwo"]}})
    assert cfg.profiles["p1"]["youtube"] == "ChanOne"
    assert cfg.profiles["p1"]["youtube_more"] == ["ChanTwo"]
    assert post_map.destinations(cfg.profiles, cfg.routes, "p2")["youtube"] == [("ChanTwo", "p1")]
    assert post_map.held(cfg.profiles["p1"])["youtube"] == ["ChanOne", "ChanTwo"]


def test_topic_key():
    assert post_map.topic_key("Mèo Cam 3D!") == "meo-cam-3d"
    assert post_map.topic_key("  Đường phố  #Vịt bầu ") == "duong-pho-vit-bau"
    assert post_map.topic_key("") == ""


def test_old_topics_layout_becomes_channel_tags(root):
    post_map.save({"p1": {"fanpages": "111111, 222222"}})
    path = root / "social_post" / "data" / post_map.FILE_NAME
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["topics"] = {"p2": {"Mèo cam": {"label": "Mèo cam", "fanpage": ["222222"], "tiktok": [], "youtube": []},
                            "vit": {"label": "Vịt", "fanpage": [], "tiktok": [], "youtube": []}}}
    path.write_text(json.dumps(raw), encoding="utf-8")
    cfg = post_map.current()
    assert cfg.tags.channels == {"fanpage:222222": ["meo-cam"]}
    assert cfg.tags.off == {"p2": ["vit"]}
    assert cfg.tags.labels == {"meo-cam": "Mèo cam", "vit": "Vịt"}
    post_map.save(cfg.profiles)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert "topics" not in raw and raw["channel_topics"] == {"fanpage:222222": ["meo-cam"]}


def test_tags_belong_to_channels_and_keep_them_held(root):
    _scan(root, "p1", pages=[("111111", "A"), ("222222", "B")], youtube=("ChanOne",))
    post_map.save({"p1": {"fanpages": "111111"}})
    # a tag on a channel nobody routes to yet: p1 (its account) holds it
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["111111"]}},
                              tags_added=[["fanpage", "222222", "Mèo Cam", "p1"], ["youtube", "chanone", "Mèo Cam", "p1"],
                                          ["fanpage", "111111", "Vịt", ""]])
    assert [p["id"] for p in cfg.profiles["p1"]["fanpages"]] == ["111111", "222222"]
    assert cfg.profiles["p1"]["youtube"] == "ChanOne"
    assert cfg.tags.channels == {"fanpage:222222": ["meo-cam"], "youtube:ChanOne": ["meo-cam"],
                                 "fanpage:111111": ["vit"]}
    assert post_map.topic_channels(cfg.tags, "mèo cam") == {"fanpage": ["222222"], "tiktok": [], "youtube": ["ChanOne"]}
    # tag removed from one channel only; the other keeps it and stays held
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["111111"]}},
                              tags_removed=[["fanpage", "222222", "meo-cam"]])
    assert [p["id"] for p in cfg.profiles["p1"]["fanpages"]] == ["111111"]
    assert cfg.tags.channels == {"youtube:ChanOne": ["meo-cam"], "fanpage:111111": ["vit"]}
    with pytest.raises(post_map.PostMapError):
        post_map.save_table(["p1", "p2"], {}, {}, tags_added=[["tiktok", "nobody", "x", ""]])


def test_rebrand_keeps_the_channel_in_the_table(root):
    post_map.save({"p1": {"fanpages": "111111, 222222", "youtube": "ChanOne"}},
                  {"p2": {"fanpage": ["222222"], "youtube": ["ChanOne"]}})
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["111111", "222222"], "youtube": ["ChanOne"]},
                                                 "p2": {"fanpage": ["222222"], "youtube": ["ChanOne"]}},
                              tags_added=[["fanpage", "222222", "Mèo", ""]])
    before = post_map.current()
    req = post_map.start_rebrand("fanpage", "222222", topic="Chó con")
    assert req["topic"] == "Chó con" and req["holder"] == "p1" and req["status"] == "queued"
    cfg = post_map.current()
    # identity change only: routes and tags stay, the channel keeps posting
    for src in ("p1", "p2"):
        assert (post_map.destinations(cfg.profiles, cfg.routes, src)
                == post_map.destinations(before.profiles, before.routes, src))
    assert cfg.tags.channels == before.tags.channels
    # still held while the rebrand runs when a save does not touch it (p2 stops posting there only)
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["111111", "222222"], "youtube": ["ChanOne"]},
                                                 "p2": {"fanpage": [], "youtube": ["ChanOne"]}})
    assert [p["id"] for p in cfg.profiles["p1"]["fanpages"]] == ["111111", "222222"]
    # the owner taking it out of its holder's column wins over the running rebrand
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["111111"], "youtube": ["ChanOne"]}})
    assert [p["id"] for p in cfg.profiles["p1"]["fanpages"]] == ["111111"]


def test_owner_replaces_a_tagged_tiktok_account(root):
    # 2026-12-04: Muse3's TikTok renamed by hand; picking the new account failed ("one TikTok account") because the
    # old one stayed held by its topics
    _scan(root, "p1", tiktok="newacc")
    post_map.save({"p1": {"tiktok": "oldacc", "max_per_day": 8}}, {"p1": {"tiktok": []}})
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"tiktok": []}},
                              tags_added=[["tiktok", "oldacc", "Artist", ""], ["tiktok", "oldacc", "Thriller", ""]])
    assert cfg.profiles["p1"]["tiktok"] == "oldacc"
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"tiktok": [{"key": "newacc", "holder": "p1"}]}})
    assert cfg.profiles["p1"]["tiktok"] == "newacc"
    assert cfg.tags.channels == {"tiktok:newacc": ["artist", "thriller"]}
    assert post_map.removed_channels() == {"tiktok:oldacc": post_map.removed_channels()["tiktok:oldacc"]}
    # both accounts still picked: a real conflict, refused
    with pytest.raises(post_map.PostMapError):
        post_map.save_table(["p1", "p2"], {}, {"p1": {"tiktok": [{"key": "newacc", "holder": "p1"}]},
                                               "p2": {"tiktok": [{"key": "oldacc", "holder": "p1"}]}})


def test_owner_drop_wins_over_topics_and_is_remembered(root):
    _scan(root, "p1", pages=[("111111", "A"), ("222222", "B")], tiktok="abc")
    post_map.save({"p1": {"fanpages": "111111, 222222", "tiktok": "abc"}}, {"p2": {"fanpage": ["111111"]}})
    post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["111111", "222222"], "tiktok": ["abc"]},
                                           "p2": {"fanpage": ["111111"]}},
                        tags_added=[["fanpage", "111111", "Mèo", ""], ["tiktok", "abc", "Vịt", ""]])
    # p2 stops posting to p1's Page: only that route goes, p1 keeps the Page and its topic
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["111111", "222222"], "tiktok": ["abc"]},
                                                 "p2": {"fanpage": []}})
    assert [p["id"] for p in cfg.profiles["p1"]["fanpages"]] == ["111111", "222222"]
    assert cfg.tags.channels["fanpage:111111"] == ["meo"]
    assert post_map.removed_channels() == {}
    # p1's own Page and TikTok taken out of p1's columns: gone, topics too, even though topics held them before
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["222222"], "tiktok": []}, "p2": {"fanpage": []}})
    assert [p["id"] for p in cfg.profiles["p1"]["fanpages"]] == ["222222"]
    assert cfg.profiles["p1"]["tiktok"] == ""
    assert cfg.tags.channels == {}
    assert set(post_map.removed_channels()) == {"fanpage:111111", "tiktok:abc"}
    # other tools' saves keep the list; picking a channel again takes it off
    post_map.save(post_map.current().profiles)
    assert set(post_map.removed_channels()) == {"fanpage:111111", "tiktok:abc"}
    post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["222222"], "tiktok": ["abc"]}})
    assert set(post_map.removed_channels()) == {"fanpage:111111"}


def test_rebrand_of_a_channel_only_an_account_manages(root):
    _scan(root, "p1", pages=[("333333", "C")])
    with pytest.raises(post_map.PostMapError):
        post_map.start_rebrand("fanpage", "333333")
    req = post_map.start_rebrand("fanpage", "333333", holder="p1")
    assert req["holder"] == "p1" and req["topic"] == ""


def test_channel_stats(root):
    stats = root / "social_post" / "data" / "stats"
    stats.mkdir()
    snaps = [
        {"at": "2026-11-18T08:00", "platforms": [
            {"platform": "youtube", "account": "ChanOne", "followers": 5,
             "posts": [{"id": "a", "views": 10}, {"id": "b", "views": 1}]}]},
        {"at": "2026-11-19T08:00", "platforms": [
            {"platform": "youtube", "account": "ChanOne", "followers": 7, "views_28d": 400,
             "posts": [{"id": "a", "views": 30, "title": "A"}, {"id": "b", "views": 2}, {"id": "c", "views": 5}]},
            {"platform": "tiktok", "error": "boom"}]},
        {"at": "2026-11-19T20:00", "platforms": [{"platform": "fanpage", "account": "111111", "error": "login"}]},
    ]
    (stats / "p1.jsonl").write_text("".join(json.dumps(s) + chr(10) for s in snaps), encoding="utf-8")
    out = post_map.channel_stats(["p1", "p2"])
    yt = out["youtube:chanone"]
    assert (yt["followers"], yt["followers_delta"], yt["views"], yt["views_delta"], yt["posts"]) == (7, 2, 37, 21, 3)
    assert yt["best"]["title"] == "A" and yt["views_28d"] == 400 and yt["error"] == ""
    assert out["fanpage:111111"]["error"] == "login"


def test_table_api(root, pm):
    from src.api.routes import settings as api
    from src.api.schemas.settings import PostMapTable

    _scan(root, "p1", pages=[("111111", "A")])
    out = api.update_post_map_table(PostMapTable(routes={"p2": {"fanpage": ["111111"]}}), pm)
    assert out.profiles["p1"].fanpages[0].id == "111111"
    assert [i["key"] for i in out.inventory["fanpage"]] == ["111111"]
    with pytest.raises(HTTPException):
        api.update_post_map_table(PostMapTable(routes={"nobody": {}}), pm)
    # auto-approve rules: saved with the table, sent back, kept when the field is left out
    body = PostMapTable(routes={"p2": {"fanpage": ["111111"]}}, auto_rules=[{"match": "Long Tâm*"}])
    out = api.update_post_map_table(body, pm)
    assert [(r["id"], r["match"]) for r in out.auto_rules] == [("A1", ["long-tam*"])]
    out = api.update_post_map_table(PostMapTable(routes={"p2": {"fanpage": ["111111"]}}), pm)
    assert [r["id"] for r in out.auto_rules] == ["A1"]
    with pytest.raises(HTTPException):
        api.update_post_map_table(PostMapTable(auto_rules=[{"match": ""}]), pm)



def test_channel_tag_can_be_a_pattern(root):
    _scan(root, "p1", pages=[("111111", "A")])
    post_map.save({"p1": {"fanpages": "111111"}})
    assert post_map.tag_key("Long Tâm *") == "long-tam*" and post_map.tag_key("*") == "*"
    cfg = post_map.save_table(
        ["p1", "p2"],
        {},
        {"p1": {"fanpage": ["111111"]}},
        tags_added=[["fanpage", "111111", "Long Tâm *", ""]],
    )
    assert cfg.tags.channels == {"fanpage:111111": ["long-tam*"]}
    assert post_map.topic_channels(cfg.tags, "Long Tâm tập 2")["fanpage"] == ["111111"]
    assert post_map.topic_channels(cfg.tags, "Mèo")["fanpage"] == []
    cfg = post_map.save_table(
        ["p1", "p2"],
        {},
        {"p1": {"fanpage": ["111111"]}},
        tags_removed=[["fanpage", "111111", "long-tam*"]],
    )
    assert cfg.tags.channels == {}


def test_auto_rules_saved_cleaned_and_kept(root):
    post_map.save({"p1": {"fanpages": "111111"}})
    cfg = post_map.save_table(
        ["p1", "p2"],
        {},
        {"p1": {"fanpage": ["111111"]}},
        auto_rules=[
            {
                "profile": "p1",
                "label": "Long Tâm",
                "match": "Long Tâm *, #Long Tâm",
                "exclude": ["* review"],
                "min": 9,
            },
            {"id": "A7", "profile": "*", "match": ["*"], "min": "6.5", "on": False},
        ],
    )
    assert cfg.auto_rules == [
        {
            "id": "A1",
            "profile": "p1",
            "label": "Long Tâm",
            "match": ["long-tam*", "#longtam"],
            "exclude": ["*review"],
            "min": 9,
            "on": True,
        },
        {
            "id": "A7",
            "profile": "*",
            "label": "*",
            "match": ["*"],
            "exclude": [],
            "min": 6.5,
            "on": False,
        },
    ]
    # saving the table without rules (or another tool saving the map) keeps them
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["111111"]}})
    assert [r["id"] for r in cfg.auto_rules] == ["A1", "A7"]
    cfg = post_map.save({"p1": {"fanpages": "111111"}})
    assert [r["id"] for r in cfg.auto_rules] == ["A1", "A7"]
    for bad in ([{"match": ""}], [{"match": "x", "min": 11}]):
        with pytest.raises(post_map.PostMapError):
            post_map.save_table(["p1", "p2"], {}, {}, auto_rules=bad)
    cfg = post_map.save_table(["p1", "p2"], {}, {"p1": {"fanpage": ["111111"]}}, auto_rules=[])
    assert cfg.auto_rules == []


def test_column_sizer_drag_and_reset():
    from types import SimpleNamespace

    from src.ui.dialogs import post_map as dlg

    dlg._column_widths.pop("t-sizer", None)
    sizer = dlg.ColumnSizer("t-sizer", (200, 120))
    col = dlg._column("A", 200, sizer=sizer, k=0)
    cells = [dlg._cell(dlg.ft.Text("x"), 0, sizer, 0) for _ in range(3)]
    sizer.drag(0, SimpleNamespace(primary_delta=-500, local_delta=None))
    assert sizer[0] == dlg.COLUMN_MIN
    assert col.label.width == dlg.COLUMN_MIN and all(c.content.width == dlg.COLUMN_MIN for c in cells)
    sizer.set_width(0, 260)
    # widths survive reopening the dialog (same app run)
    assert dlg.ColumnSizer("t-sizer", (200, 120))[0] == 260
    sizer.set_width(0, sizer.defaults[0])
    assert sizer[0] == 200
    sizer.forget_rows()
    sizer.set_width(1, 90)
    assert col.label.width == 200 and cells[0].content.width == 200


def test_post_map_dialog_builds_with_rebrand_under_channel(root, pm):
    from unittest import mock

    from src.ui.dialogs import post_map as dlg

    post_map.save({"p1": {"fanpages": "111111", "youtube": "ChanOne"}})
    page = mock.MagicMock()
    dlg.open_post_map_dialog(page, pm, lambda _msg: None)
    shown = page.show_dialog.call_args[0][0]
    tables = []

    def walk(c):
        if isinstance(c, dlg.ft.DataTable):
            tables.append(c)
        for attr in ("content", "controls", "tabs"):
            v = getattr(c, attr, None)
            for x in v if isinstance(v, list) else [v] if v is not None else []:
                if isinstance(x, dlg.ft.Control):
                    walk(x)
    walk(shown.content)
    stats = next(t for t in tables if len(t.columns) == len(dlg.W_STATS))
    assert stats.rows, "every known channel gets a row"
    first = stats.rows[0].cells[0].content.content  # channel cell: name, key, then Rebrand
    assert isinstance(first.controls[-1].content.controls[0], dlg.ft.TextButton)
