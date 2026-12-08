# -*- coding: utf-8 -*-
"""check_accounts.fill_map: fills empty cells of the posting map, never a channel the owner removed."""
import json

import check_accounts as ca


def _map(tmp_path, monkeypatch, raw):
    monkeypatch.setattr(ca, "DATA_DIR", tmp_path)
    (tmp_path / "post_map.json").write_text(json.dumps(raw), encoding="utf-8")


def test_fill_skips_channels_the_owner_removed(tmp_path, monkeypatch):
    _map(tmp_path, monkeypatch, {"profiles": {"Muse8": {"fanpages": [], "tiktok": "", "youtube": "Keep"}},
                                 "removed_channels": {"fanpage:111111": "2026-12-04 18:00",
                                                      "tiktok:oldacc": "2026-12-04 18:00"}})
    result = {"fanpage": {"status": "ok", "found": [{"id": "111111", "name": "Gone"}]},
              "tiktok": {"status": "found", "account": "OldAcc"}}
    assert ca.fill_map("Muse8", result) == []
    entry = json.loads((tmp_path / "post_map.json").read_text(encoding="utf-8"))["profiles"]["Muse8"]
    assert entry["fanpages"] == [] and entry["tiktok"] == ""


def test_fill_still_fills_a_new_single_choice(tmp_path, monkeypatch):
    _map(tmp_path, monkeypatch, {"profiles": {"Muse2": {"fanpages": [], "tiktok": "", "youtube": ""}},
                                 "removed_channels": {"fanpage:111111": "2026-12-04 18:00"}})
    result = {"fanpage": {"status": "ok", "found": [{"id": "222222", "name": "New"}]},
              "tiktok": {"status": "ok", "account": "newacc"}}
    assert ca.fill_map("Muse2", result) == ["Fanpage New", "TikTok @newacc"]
    raw = json.loads((tmp_path / "post_map.json").read_text(encoding="utf-8"))
    assert raw["removed_channels"] == {"fanpage:111111": "2026-12-04 18:00"}
