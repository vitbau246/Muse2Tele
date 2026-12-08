"""Posting map routes: a profile's videos can go to channels other profiles hold, and one channel can be rebranded."""

import json

import pytest

from src.core import post_map


@pytest.fixture()
def root(tmp_path, monkeypatch):
    data = tmp_path / "social_post" / "data"
    data.mkdir(parents=True)
    monkeypatch.setattr(post_map, "data_dir", lambda: data)
    monkeypatch.setattr(post_map, "config_file", lambda: data / post_map.FILE_NAME)
    return data


HOLD = {
    "p1": {"fanpages": "111111", "tiktok": "@one", "youtube": "@ChanOne", "caption_lang": "en"},
    "p2": {
        "fanpages": "222222, 333333",
        "tiktok": "two",
        "youtube": "ChanTwo",
        "caption_lang": "en",
    },
    "p3": {"youtube": "ChanThree", "caption_lang": "vi"},
}


def test_without_routes_each_profile_posts_to_its_own_channels(root):
    cfg = post_map.save(HOLD)
    assert cfg.routes == {}
    dest = post_map.destinations(cfg.profiles, cfg.routes, "p2")
    assert dest["fanpage"] == [("222222", "p2"), ("333333", "p2")]
    assert dest["tiktok"] == [("two", "p2")] and dest["youtube"] == [("ChanTwo", "p2")]
    assert post_map.destinations(cfg.profiles, cfg.routes, "nobody") == {
        "fanpage": [],
        "tiktok": [],
        "youtube": [],
    }


def test_route_sends_a_source_to_channels_of_other_profiles(root):
    cfg = post_map.save(
        HOLD,
        {
            "p1": {
                "youtube": ["https://www.youtube.com/@chantwo", "@ChanOne"],
                "fanpage": ["333333"],
            },
            "p4": {"tiktok": ["@ONE"]},
        },
    )
    # stored with the holder's spelling; tiktok left out of p1's route = its own account
    assert cfg.routes == {
        "p1": {"youtube": ["ChanTwo", "ChanOne"], "fanpage": ["333333"]},
        "p4": {"tiktok": ["one"]},
    }
    dest = post_map.destinations(cfg.profiles, cfg.routes, "p1")
    assert dest["youtube"] == [("ChanTwo", "p2"), ("ChanOne", "p1")]
    assert dest["fanpage"] == [("333333", "p2")]
    assert dest["tiktok"] == [("one", "p1")]
    # a source that holds nothing itself
    assert post_map.destinations(cfg.profiles, cfg.routes, "p4")["tiktok"] == [("one", "p1")]
    raw = json.loads((root / post_map.FILE_NAME).read_text(encoding="utf-8"))
    assert raw["routes"] == cfg.routes


def test_route_equal_to_own_channels_is_not_stored_and_empty_means_none(root):
    cfg = post_map.save(HOLD, {"p1": {"youtube": ["chanone"], "tiktok": []}})
    assert cfg.routes == {"p1": {"tiktok": []}}
    assert post_map.destinations(cfg.profiles, cfg.routes, "p1")["tiktok"] == []


def test_route_to_a_channel_nobody_holds_is_refused(root):
    with pytest.raises(post_map.PostMapError, match="no profile holds"):
        post_map.save(HOLD, {"p1": {"youtube": ["Ghost"]}})
    with pytest.raises(post_map.PostMapError, match="unknown platform"):
        post_map.save(HOLD, {"p1": {"instagram": ["x"]}})


def test_one_caption_language_per_source(root):
    with pytest.raises(post_map.PostMapError, match="caption languages"):
        post_map.save(HOLD, {"p1": {"youtube": ["ChanOne", "ChanThree"]}})
    cfg = post_map.save(HOLD, {"p4": {"youtube": ["ChanThree"]}})
    assert post_map.caption_lang(cfg.profiles, cfg.routes, "p4") == "vi"
    assert post_map.caption_lang(cfg.profiles, cfg.routes, "p1") == "en"


def test_saving_without_routes_keeps_them_and_follows_a_replaced_channel(root):
    post_map.save(HOLD, {"p1": {"youtube": ["ChanTwo"], "fanpage": ["222222"]}})
    # rebrand.py: p2 gets a new YouTube channel and Page, PUT without routes
    changed = {**HOLD, "p2": {**HOLD["p2"], "youtube": "ChanTwoNew", "fanpages": "444444, 333333"}}
    cfg = post_map.save(changed)
    assert cfg.routes == {"p1": {"youtube": ["ChanTwoNew"], "fanpage": ["444444"]}}
    # a channel gone with no single replacement: the route keeps the rest
    cfg = post_map.save({**changed, "p2": {**changed["p2"], "youtube": ""}})
    assert cfg.routes == {"p1": {"youtube": [], "fanpage": ["444444"]}}


def test_rebrand_request_names_the_holder(root):
    post_map.save(HOLD)
    req = post_map.start_rebrand("youtube", "https://www.youtube.com/@chantwo", note="cozy cats")
    assert req["holder"] == "p2" and req["key"] == "ChanTwo" and req["status"] == "queued"
    assert post_map.rebrands()["youtube:ChanTwo"]["note"] == "cozy cats"
    with pytest.raises(post_map.PostMapError, match="already"):
        post_map.start_rebrand("fanpage", "222222")  # p2 is busy
    with pytest.raises(post_map.PostMapError, match="no profile holds"):
        post_map.start_rebrand("tiktok", "ghost")
    # the bot finished: p2 can rebrand another channel
    path = root / "rebrand_requests" / "youtube_chantwo.json"
    path.write_text(json.dumps({**req, "status": "done"}), encoding="utf-8")
    assert post_map.start_rebrand("fanpage", "222222")["holder"] == "p2"


def test_api_put_and_get_routes(root, tmp_path, monkeypatch):
    import src.services.profile.manager as mgr_mod
    from src.api.routes import settings as routes_mod
    from src.api.schemas.settings import PostMapRebrand, PostMapUpdate

    monkeypatch.setattr(mgr_mod, "DATA_DIR", str(tmp_path / "camoufox_data"))
    monkeypatch.setattr(mgr_mod, "PROFILES_FILE", str(tmp_path / "profiles.json"))
    pm = mgr_mod.ProfileManager()
    for n in ("p1", "p2", "p3"):
        pm.add_profile(n, "", "windows")
    pm.set_auto_post("p2", post_direct=["tiktok"])
    out = routes_mod.update_post_map(
        PostMapUpdate(profiles=HOLD, routes={"p1": {"youtube": ["ChanTwo"]}}), pm
    )
    assert out.routes == {"p1": {"youtube": ["ChanTwo"]}}
    assert out.destinations["p1"]["youtube"] == [{"key": "ChanTwo", "holder": "p2"}]
    assert next(r for r in out.rows if r.name == "p2").post_direct == ["tiktok"]
    out = routes_mod.rebrand_post_map(PostMapRebrand(platform="tiktok", key="@two"), pm)
    assert out.rebrands["tiktok:two"]["holder"] == "p2"
