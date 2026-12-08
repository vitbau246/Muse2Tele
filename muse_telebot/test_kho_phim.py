"""Kho phim: moi video Muse lam -> nhom Telegram Kho phim, moi video 1 lan (2026-12-08)."""
import contextlib
import json
import os
import time
from types import SimpleNamespace

import pytest

import muse_telebot  # noqa: F401  (dat sys.path toi social_post)
import kho_phim
import post_kit
import queue_dirs

OLD = time.time() - 3 * 3600


def video(path, data=b"x" * 1000, age=OLD, kit=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if kit:
        post_kit.kit_path(path).write_text(json.dumps(kit, ensure_ascii=False), encoding="utf-8")
    os.utime(path, (age, age))
    return path


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(kho_phim, "FILE", tmp_path / "kho_phim.json")
    monkeypatch.setattr(kho_phim, "_fp_cache", {})
    monkeypatch.setattr(kho_phim.video_sample, "probe", lambda p: {"duration": 10.0, "width": 720, "height": 1280})
    queue = tmp_path / "q" / "social_queue"
    queue.mkdir(parents=True)
    sent, notes, finals = [], [], []

    def send(chat, path, caption, info):
        sent.append({"chat": chat, "name": path.name, "caption": caption})
        return len(sent)
    kho = kho_phim.Kho(queue, tmp_path / "work", send, finals=lambda: list(finals), notify=notes.append)
    kho_phim.bind(-100123, "Kho phim", queue)
    return SimpleNamespace(queue=queue, kho=kho, sent=sent, notes=notes, finals=finals)


def test_gan_nhom_tao_thu_muc_cho_autopost(env):
    assert queue_dirs.kho_dir(env.queue).is_dir()
    assert kho_phim.load()["chat"] == -100123 and kho_phim.active()


def test_gui_video_hang_doi_khong_dang_failed_bo_qua_done_lam_lai(env):
    q = env.queue / "Muse1"
    video(q / "a.mp4", b"a" * 100, kit={"title": "Phim A", "description": "Mo ta", "hashtags": ["#a"], "topic": "than-y"})
    video(q / "khong_dang" / "b.mp4", b"b" * 100)
    video(q / "failed" / "c.mp4", b"c" * 100)
    video(q / "done" / "d.mp4", b"d" * 100)
    video(q / "lam_lai" / "e.mp4", b"e" * 100)
    video(q / "a.cover1.webp", b"img")
    env.kho.tick()
    assert sorted(s["name"] for s in env.sent) == ["goc.mp4"] * 3
    caps = " | ".join(s["caption"] for s in env.sent)
    assert "Muse1 · than-y" in caps and "Phim A" in caps and "#a" in caps and "b" in caps and "c" in caps
    env.sent.clear()
    env.kho.tick()
    assert env.sent == []  # moi video 1 lan


def test_toi_da_moi_vong(env):
    for i in range(5):
        video(env.queue / "Muse2" / f"v{i}.mp4", bytes([i]) * 100, kit={"title": f"T{i}", "description": "d"})
    assert env.kho.tick() == kho_phim.MAX_PER_TICK
    assert env.kho.tick() == 2


def test_cho_file_on_dinh_va_cho_bo_dang_bai(env):
    now = time.time()
    v = video(env.queue / "Muse1" / "moi.mp4", age=now - 10)
    assert env.kho.tick(now) == 0  # dang chep
    os.utime(v, (now - 600, now - 600))
    assert env.kho.tick(now) == 0  # chua co bo dang bai, chua qua KIT_WAIT
    os.utime(v, (now - kho_phim.KIT_WAIT - 1,) * 2)
    assert env.kho.tick(now) == 1  # qua han: gui voi ten file
    assert "moi" in env.sent[0]["caption"]


def test_trung_noi_dung_doi_ten_khong_gui_lai(env):
    video(env.queue / "Muse1" / "a.mp4", b"z" * 100, kit={"title": "A", "description": "d"})
    env.kho.tick()
    video(env.queue / "Muse1" / "failed" / "20261208-1_a.mp4", b"z" * 100)
    env.kho.tick()
    assert len(env.sent) == 1


def test_ban_autopost_giu_lai_gui_xong_thi_xoa(env):
    item = video(env.queue / "Muse3" / "da-dang.mp4", b"p" * 100,
                 kit={"title": "Da dang", "description": "d"})
    assert queue_dirs.keep_for_kho(item)
    item.unlink()
    post_kit.kit_path(item).unlink()
    kept = queue_dirs.kho_dir(env.queue) / "Muse3" / "da-dang.mp4"
    assert kept.is_file() and post_kit.kit_path(kept).is_file()
    os.utime(kept, (OLD, OLD))
    env.kho.tick()
    assert len(env.sent) == 1 and "Da dang" in env.sent[0]["caption"]
    assert not kept.exists() and not post_kit.kit_path(kept).exists()


def test_ban_giu_lai_da_gui_roi_thi_chi_xoa(env):
    item = video(env.queue / "Muse3" / "x.mp4", b"q" * 100, kit={"title": "X", "description": "d"})
    env.kho.tick()
    queue_dirs.keep_for_kho(item)
    env.kho.tick()
    assert len(env.sent) == 1
    assert not (queue_dirs.kho_dir(env.queue) / "Muse3" / "x.mp4").exists()


def test_kho_chua_bat_autopost_khong_giu(tmp_path):
    item = video(tmp_path / "social_queue" / "Muse1" / "v.mp4")
    assert not queue_dirs.keep_for_kho(item)


def test_ban_cuoi_xuong_phim(env, tmp_path):
    final = video(tmp_path / "phim" / "P1" / "ban_cuoi" / "T192_r0" / "final.mp4", b"f" * 100)
    env.finals.append((final, "P1", "Bóng Đêm"))
    env.kho.tick()
    assert len(env.sent) == 1 and "Xưởng Phim · P1" in env.sent[0]["caption"]
    assert "Bóng Đêm" in env.sent[0]["caption"]


def test_tat_thi_khong_gui(env):
    video(env.queue / "Muse1" / "a.mp4", kit={"title": "A", "description": "d"})
    kho_phim.set_enabled(False, env.queue)
    assert env.kho.tick() == 0
    kho_phim.set_enabled(True, env.queue)
    assert env.kho.tick() == 1


def test_loi_gui_thu_lai_roi_bo_qua(env, monkeypatch):
    video(env.queue / "Muse1" / "a.mp4", kit={"title": "A", "description": "d"})

    def boom(*a):
        raise RuntimeError("mang loi")
    env.kho.send = boom
    now = time.time()
    for i in range(kho_phim.MAX_FAILS):
        env.kho.tick(now + i * (kho_phim.FAIL_RETRY + 1))
    assert kho_phim.load()["fails"] and len(env.notes) == 1
    env.kho.send = lambda *a: 1
    assert env.kho.tick(now + 99 * kho_phim.FAIL_RETRY) == 0  # het luot: khong gui nua


def test_bot_bi_xoa_khoi_nhom_thi_tat(env):
    video(env.queue / "Muse1" / "a.mp4", kit={"title": "A", "description": "d"})

    def kicked(*a):
        e = RuntimeError("Forbidden: bot was kicked from the supergroup chat")
        e.error_code = 403
        raise e
    env.kho.send = kicked
    env.kho.tick()
    assert not kho_phim.active() and "Kho phim" in env.notes[0]


def test_nhom_len_supergroup_doi_ma(env):
    video(env.queue / "Muse1" / "a.mp4", kit={"title": "A", "description": "d"})

    def migrated(*a):
        e = RuntimeError("group chat was upgraded to a supergroup chat")
        e.error_code, e.result_json = 400, {"parameters": {"migrate_to_chat_id": -100999}}
        raise e
    env.kho.send = migrated
    env.kho.tick()
    assert kho_phim.load()["chat"] == -100999 and kho_phim.load()["fails"] == {}
    env.kho.send = lambda chat, *a: env.sent.append(chat) or 1
    env.kho.tick()
    assert env.sent == [-100999]


def test_ke_hoach_vua_50mb():
    mb = 1024 * 1024
    assert kho_phim.plan(40 * mb, 60) == ("send", 0)
    how, vbps = kho_phim.plan(100 * mb, 150)
    assert how == "compress" and 1_500_000 < vbps < 2_500_000
    assert kho_phim.plan(100 * mb, 3600)[0] == "split"
    assert kho_phim.plan(100 * mb, 0)[0] == "split"


def test_video_lon_cat_phan_gui_tung_phan(env, monkeypatch, tmp_path):
    video(env.queue / "Muse1" / "dai.mp4", kit={"title": "Dai", "description": "d"})
    parts = [tmp_path / "p1.mp4", tmp_path / "p2.mp4"]
    monkeypatch.setattr(kho_phim, "prepare", lambda src, work: (parts, {}))
    env.kho.tick()
    assert [s["name"] for s in env.sent] == ["p1.mp4", "p2.mp4"]
    assert "(phần 1/2)" in env.sent[0]["caption"] and "Dai" in env.sent[0]["caption"]
    assert kho_phim.load()["sent"][next(iter(kho_phim.load()["sent"]))]["parts"] == 2


def test_bo_qua_profile_trong_skip(env):
    video(env.queue / "Muse10" / "a.mp4", b"1" * 100, kit={"title": "A", "description": "d"})
    video(env.queue / "Muse1" / "b.mp4", b"2" * 100, kit={"title": "B", "description": "d"})
    kho_phim.update(lambda d: d.update(skip_profiles=["Muse10"]))
    env.kho.tick()
    assert len(env.sent) == 1 and "Muse1" in env.sent[0]["caption"]


def test_kenh_mang_ban_thi_hoan_khong_tinh_loi(env):
    video(env.queue / "Muse1" / "a.mp4", kit={"title": "A", "description": "d"})
    env.kho.slot = lambda who: contextlib.nullcontext(False)
    assert env.kho.tick() == 0 and env.sent == [] and kho_phim.load()["fails"] == {}
    env.kho.slot = lambda who: contextlib.nullcontext(True)
    assert env.kho.tick() == 1
