# -*- coding: utf-8 -*-
import json

import browser_keeper as bk

NOW = 1_800_000_000.0
CFG = {**bk.DEFAULTS}


def prof(running=True, wanted=(), busy=(), idle_min=0, up_h=1):
    return {"running": running, "wanted": list(wanted), "busy": list(busy),
            "last_active": NOW - idle_min * 60 if running else None,
            "up_since": NOW - up_h * 3600 if running else None}


def test_opens_profiles_with_work_and_caps_per_pass():
    profiles = {"Muse1": prof(False, ["chờ video kế hoạch"]), "Muse2": prof(False, ["x"]),
                "Muse3": prof(False, ["y"]), "Muse4": prof(False)}
    acts = bk.plan(NOW, profiles, CFG)
    assert [a[:2] for a in acts] == [("open", "Muse1"), ("open", "Muse2")]  # max_opens_per_pass 2, Muse4 khong viec


def test_closes_longest_idle_only_when_safe():
    profiles = {"Muse2": prof(idle_min=40), "Muse3": prof(idle_min=90), "Muse4": prof(idle_min=200, busy=["AutoPost"]),
                "Muse5": prof(idle_min=300, wanted=["chờ video"]), "Muse10": prof(idle_min=999),
                "Muse8": prof(idle_min=10)}
    acts = bk.plan(NOW, profiles, CFG)
    assert acts == [("close", "Muse3", "rảnh 90 phút")]  # 1 lan / vong; Muse10 never_close


def test_memory_pressure_closes_sooner():
    profiles = {"Muse2": prof(idle_min=8), "Muse3": prof(idle_min=2)}
    assert bk.plan(NOW, profiles, CFG) == []
    mem = {"ram_free_gb": 10, "ram_total_gb": 32, "commit_free_gb": 2.5, "commit_limit_gb": 46}
    acts = bk.plan(NOW, profiles, CFG, mem)
    assert acts[0][:2] == ("close", "Muse2") and "cam kết còn 2.5 GB" in acts[0][2]


def test_restart_after_max_uptime_when_idle():
    profiles = {"Muse10": prof(idle_min=15, up_h=9), "Muse4": prof(idle_min=15, up_h=9, busy=["bot"]),
                "Muse5": prof(idle_min=3, up_h=12)}
    assert bk.plan(NOW, profiles, CFG) == [("restart", "Muse10", "chạy liên tục 9.0 giờ")]
    assert bk.plan(NOW, profiles, {**CFG, "on": False}) == []


def test_config_roundtrip_and_bad_values(tmp_path):
    path = tmp_path / "k.json"
    path.write_text(json.dumps({"idle_close_minutes": "20", "on": 0, "never_close": "x", "junk": 1}), encoding="utf-8")
    cfg = bk.load_config(path)
    assert cfg["idle_close_minutes"] == 20 and cfg["on"] is False and cfg["never_close"] == ["Muse10"]
    cfg["never_close"] = ["Muse1"]
    bk.save_config(cfg, path)
    assert bk.load_config(path)["never_close"] == ["Muse1"] and "junk" not in json.loads(path.read_text("utf-8"))


def test_status_lines():
    profiles = {"Muse1": prof(idle_min=5, wanted=["chờ video kế hoạch"]), "Muse2": prof(False)}
    mem = {"ram_free_gb": 10, "ram_total_gb": 32, "commit_free_gb": 8, "commit_limit_gb": 46}
    text = "\n".join(bk.status_lines(profiles, CFG, mem, {"Muse1": 1.7}, NOW))
    assert "Muse1: mở 1.0h · 1.7 GB · rảnh 5p · cần mở: chờ video kế hoạch" in text and "Muse2: tắt" in text


def test_memory_readers_do_not_crash():
    mem = bk.memory_status()
    assert mem is None or mem["commit_limit_gb"] > 0
    assert isinstance(bk.profile_memory(), dict)


def test_bot_snapshot_and_act(monkeypatch):
    import muse_telebot as mt

    calls = []

    class Fox:
        def __init__(self, profile, log=None):
            self.profile, self.tab = profile, None

        def _call(self, method, path, timeout=0):
            class R:
                @staticmethod
                def json():
                    return {"profiles": [{"name": "Muse2", "is_running": True}, {"name": "Muse3", "is_running": False}]}
            return R()

        def profile_exists(self):
            return True

        def stop(self):
            calls.append(("stop", self.profile))

    monkeypatch.setattr(mt.muse_sync, "FoxProfileBrowser", Fox)
    monkeypatch.setattr(mt, "keeper_runner_started", lambda: {"Muse2": NOW - 3600})
    monkeypatch.setattr(mt, "social_busy_profiles", lambda: set())
    monkeypatch.setattr(mt.muse_sync, "posting_on", lambda p: False)
    monkeypatch.setattr(mt, "keeper_wanted", lambda p, now: ["chờ video kế hoạch"] if p == "Muse3" else [])
    monkeypatch.setattr(mt, "_idle", lambda key: True)
    chats = [{"profile": "Muse2", "key": "Muse2", "url": "https://muse.ai/", "team": None},
             {"profile": "Muse3", "key": "Muse3", "url": "https://muse.ai/", "team": None}]
    mt.keeper_state["last_active"].clear()
    snap = mt.keeper_snapshot(chats, NOW)
    assert snap["Muse2"]["running"] and snap["Muse2"]["up_since"] == NOW - 3600
    assert snap["Muse3"]["wanted"] == ["chờ video kế hoạch"] and not snap["Muse3"]["running"]
    acts = bk.plan(NOW + 40 * 60, snap, CFG)
    assert ("open", "Muse3", "chờ video kế hoạch") in acts and ("close", "Muse2", "rảnh 40 phút") in acts
    # tat: Muse dang ban (dong trang thai) thi de lan sau
    monkeypatch.setattr(mt.muse_sync, "status", lambda fox: {"busy": False, "status": "Đang tạo video"})
    mt.keeper_inflight.add("Muse2")
    mt.keeper_act("close", "Muse2", "rảnh 40 phút", chats[0])
    assert calls == [] and "Muse2" not in mt.keeper_inflight
    monkeypatch.setattr(mt.muse_sync, "status", lambda fox: {"busy": False, "status": ""})
    mt.keeper_act("close", "Muse2", "rảnh 40 phút", chats[0])
    assert calls == [("stop", "Muse2")] and "tắt Muse2" in mt.keeper_state["events"][-1]
