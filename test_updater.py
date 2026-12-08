"""updater.check: ban ZIP vua tai (chua co .update/installed.json) khong bao "co ban moi" khi code trung GitHub."""
import importlib.util
import json
import urllib.error
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("muse2tele_updater_test", Path(__file__).with_name("updater.py"))
updater = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(updater)

SHA = "1" * 40
FILES = {"updater.py": b"print('x')\n", "start_all.bat": b"@echo off\n", "muse_telebot/bot.py": b"A = 1\n"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    for rel, data in FILES.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(data)
    tree = {"truncated": False, "tree": [{"path": rel, "type": "blob", "mode": "100644",
                                          "sha": updater.git_blob_sha(data)} for rel, data in FILES.items()]
            + [{"path": "muse_telebot", "type": "tree", "mode": "040000", "sha": "t"},
               {"path": ".env", "type": "blob", "mode": "100644", "sha": "khac"}]}  # file du lieu: bo qua
    calls = []

    def fake_get(url, timeout=15):
        calls.append(url)
        if url.endswith(f"/commits/{updater.BRANCH}"):
            return json.dumps({"sha": SHA, "commit": {"committer": {"date": "2026-12-08T00:00:00Z"},
                                                      "message": "Merge pull request #7"}}).encode()
        if "/git/trees/" in url:
            if env_state["tree_error"]:
                raise urllib.error.URLError("mat mang")
            return json.dumps(tree).encode()
        if "/compare/" in url:
            return json.dumps({"commits": []}).encode()
        raise AssertionError(url)

    env_state = {"tree_error": False}
    monkeypatch.setattr(updater, "_get", fake_get)
    monkeypatch.setattr(updater, "is_git", lambda root: False)
    return type("Env", (), {"root": tmp_path, "tree": tree, "calls": calls, "state": env_state})


def test_zip_moi_tai_trung_github_khong_bao_cap_nhat(env):
    out = updater.check(env.root)
    assert out["available"] is False and out["local_sha"] == SHA
    assert json.loads(updater.installed_file(env.root).read_text(encoding="utf-8"))["sha"] == SHA
    assert sorted(json.loads((env.root / ".update" / "manifest.json").read_text())) == sorted(FILES)
    n = len(env.calls)
    assert updater.check(env.root)["available"] is False
    assert not any("/git/trees/" in u for u in env.calls[n:])  # lan sau doc installed.json, khong so lai


def test_file_code_khac_thi_van_bao_cap_nhat(env):
    (env.root / "muse_telebot" / "bot.py").write_bytes(b"A = 0\n")
    out = updater.check(env.root)
    assert out["available"] is True and out["local_sha"] is None and "Chưa biết" in out["note"]
    assert not updater.installed_file(env.root).exists()


def test_thieu_file_code_thi_van_bao_cap_nhat(env):
    (env.root / "muse_telebot" / "bot.py").unlink()
    assert updater.check(env.root)["available"] is True


def test_cay_file_bi_cat_bot_thi_khong_doan(env):
    env.tree["truncated"] = True
    assert updater.check(env.root)["available"] is True


def test_loi_mang_khi_so_file(env):
    env.state["tree_error"] = True
    out = updater.check(env.root)
    assert out["available"] is True and "Không so được" in out["note"] and "error" not in out


def test_installed_json_khong_co_sha_thi_so_file(env):
    (env.root / ".update").mkdir()
    updater.installed_file(env.root).write_text("{}", encoding="utf-8")
    assert updater.check(env.root)["available"] is False


@pytest.mark.parametrize("packed", [False, True])
def test_git_clone_may_khong_co_lenh_git(env, packed):
    git = env.root / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    if packed:
        (git / "packed-refs").write_text(f"# pack-refs with: peeled\n{SHA} refs/heads/main\n")
    else:
        (git / "refs" / "heads" / "main").write_text(SHA + "\n")
    (env.root / "muse_telebot" / "bot.py").write_bytes(b"A = 1\r\n")  # autocrlf: khong so file, doc thang .git
    out = updater.check(env.root)
    assert out["available"] is False and out["local_sha"] == SHA


def test_git_blob_sha_giong_git():
    assert updater.git_blob_sha(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
    assert updater.git_blob_sha(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"
