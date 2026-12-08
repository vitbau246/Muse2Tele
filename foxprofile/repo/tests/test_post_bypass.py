"""Muse2Tele: the posting sites ticked in post_direct skip the profile's proxy."""

import json

from src.models.profile import POST_SITES, Profile
from src.services.browser import process
from src.services.browser.post_bypass import ENV_VAR, POSTING_DOMAINS, SITE_DOMAINS, post_bypass


def test_default_sends_posting_sites_direct():
    p = Profile("p", "1.2.3.4:8080:u:pw")
    assert p.auto_post_proxy is False and p.post_direct == list(POST_SITES)
    domains = post_bypass(p).split(",")
    assert domains == list(POSTING_DOMAINS)
    assert {"facebook.com", "tiktok.com", "youtube.com", "google.com"} <= set(domains)


def test_no_bypass_when_ticked_or_without_proxy():
    assert post_bypass(Profile("p", "1.2.3.4:8080", post_direct=[])) == ""
    assert post_bypass(Profile("p", None)) == ""


def test_spawn_puts_bypass_in_the_runner_env(monkeypatch):
    seen = {}
    monkeypatch.setattr(
        process.subprocess, "Popen", lambda args, **kw: seen.setdefault("env", kw["env"])
    )
    process.spawn_browser(Profile("p", "1.2.3.4:8080"))
    assert "tiktok.com" in seen["env"][ENV_VAR]
    seen.clear()
    process.spawn_browser(Profile("p", "1.2.3.4:8080", post_direct=[]))
    assert seen["env"][ENV_VAR] == ""


def test_post_proxy_is_saved_reloaded_and_cloned(tmp_path, monkeypatch):
    import src.services.profile.manager as mgr_mod

    monkeypatch.setattr(mgr_mod, "DATA_DIR", str(tmp_path / "camoufox_data"))
    monkeypatch.setattr(mgr_mod, "PROFILES_FILE", str(tmp_path / "profiles.json"))
    pm = mgr_mod.ProfileManager()
    pm.add_profile("p1", "1.2.3.4:8080", "windows")
    assert pm.profiles["p1"].auto_post_proxy is False
    assert pm.set_auto_post("p1", post_proxy=True)
    assert pm.set_auto_post("p1", tiktok=True)  # None keeps the value
    assert json.loads((tmp_path / "profiles.json").read_text())["p1"]["post_direct"] == []
    assert mgr_mod.ProfileManager().profiles["p1"].auto_post_proxy is True
    assert pm.set_auto_post("p1", post_direct=["youtube", "tiktok", "bogus", "tiktok"])
    assert mgr_mod.ProfileManager().profiles["p1"].post_direct == ["tiktok", "youtube"]
    ok, _ = pm.clone_profile("p1", "p2", include_data=False)
    assert ok and pm.profiles["p2"].post_direct == ["tiktok", "youtube"]


def test_old_profiles_json_keeps_its_choice(tmp_path, monkeypatch):
    import src.services.profile.manager as mgr_mod

    monkeypatch.setattr(mgr_mod, "DATA_DIR", str(tmp_path / "camoufox_data"))
    monkeypatch.setattr(mgr_mod, "PROFILES_FILE", str(tmp_path / "profiles.json"))
    (tmp_path / "profiles.json").write_text(
        json.dumps(
            {
                "a": {"name": "a", "proxy": "1.2.3.4:8080", "auto_post_proxy": True},
                "b": {"name": "b", "proxy": "1.2.3.4:8080"},
            }
        )
    )
    pm = mgr_mod.ProfileManager()
    assert pm.profiles["a"].post_direct == []
    assert pm.profiles["b"].post_direct == list(POST_SITES)


def test_only_ticked_sites_go_direct():
    domains = post_bypass(Profile("p", "1.2.3.4:8080", post_direct=["tiktok"])).split(",")
    assert domains == list(SITE_DOMAINS["tiktok"])
    assert "facebook.com" not in domains and "google.com" not in domains


def test_api_patch_and_response(monkeypatch, tmp_path):
    from src.api.helpers import profile_response
    from src.api.schemas.profiles import ProfileCreate, ProfileUpdate

    assert ProfileCreate(name="x").auto_post_proxy is False
    assert ProfileUpdate(auto_post_proxy=True).model_dump(exclude_unset=True) == {
        "auto_post_proxy": True
    }
    assert ProfileUpdate(post_direct=["tiktok"]).post_direct == ["tiktok"]

    class BL:
        def is_running(self, _):
            return False

    r = profile_response(Profile("p", "1.2.3.4:8080", post_direct=[]), BL())
    assert r.auto_post_proxy is True and r.post_direct == []


def test_parse_domains_cleans_and_rejects():
    from src.services.browser.post_bypass import parse_domains

    ok, bad = parse_domains("Example.com, https://www.b.net/x?y=1\n*.c.org; .d.io:443 example.com")
    assert ok == ["example.com", "www.b.net", "c.org", "d.io"]
    assert bad == []
    assert parse_domains("good.com, not_a domain, localhost")[1] == ["not_a", "domain", "localhost"]
    assert parse_domains(None) == ([], [])


def test_extra_domains_join_the_bypass():
    extra = "example.com, tiktok.com"
    p = Profile("p", "1.2.3.4:8080", proxy_bypass=extra)
    domains = post_bypass(p).split(",")
    assert domains == [*POSTING_DOMAINS, "example.com"]  # no duplicate tiktok.com
    # Posting through the proxy: only the extra domains skip it
    assert post_bypass(Profile("p", "1.2.3.4:8080", post_direct=[], proxy_bypass=extra)) == (
        "example.com,tiktok.com"
    )
    # No proxy: nothing to bypass
    assert post_bypass(Profile("p", None, proxy_bypass=extra)) == ""


def test_proxy_bypass_is_saved_reloaded_and_cloned(tmp_path, monkeypatch):
    import src.services.profile.manager as mgr_mod

    monkeypatch.setattr(mgr_mod, "DATA_DIR", str(tmp_path / "camoufox_data"))
    monkeypatch.setattr(mgr_mod, "PROFILES_FILE", str(tmp_path / "profiles.json"))
    pm = mgr_mod.ProfileManager()
    pm.add_profile("p1", "1.2.3.4:8080", "windows")
    assert pm.profiles["p1"].proxy_bypass == ""
    assert pm.set_auto_post("p1", proxy_bypass="https://Example.com/a, cdn.example.net")
    assert pm.set_auto_post("p1", tiktok=True)  # None keeps the value
    assert pm.profiles["p1"].proxy_bypass == "example.com, cdn.example.net"
    assert mgr_mod.ProfileManager().profiles["p1"].proxy_bypass == "example.com, cdn.example.net"
    ok, _ = pm.clone_profile("p1", "p2", include_data=False)
    assert ok and pm.profiles["p2"].proxy_bypass == "example.com, cdn.example.net"


def test_api_rejects_a_bad_domain():
    import pytest
    from fastapi import HTTPException

    from src.api.routes.profiles import _require_domains

    _require_domains(None)
    _require_domains("example.com, cdn.example.net")
    with pytest.raises(HTTPException) as e:
        _require_domains("example.com, bad domain")
    assert e.value.status_code == 400
