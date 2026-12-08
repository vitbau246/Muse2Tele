"""O hang doi chinh loi -> tu chuyen sang o du phong + nhan chu; quay ve bang nut (2026-11-23, o E: USB rot)."""
from types import SimpleNamespace

import post_control
import pytest
import queue_dirs
import queue_watch

import muse_telebot  # noqa: F401  (dat sys.path toi social_post)


@pytest.fixture
def env(tmp_path, monkeypatch):
    prim, fb = tmp_path / "E" / "social_queue", tmp_path / "D" / "social_queue"
    monkeypatch.setenv("SOCIAL_QUEUE_DIR", str(prim))
    monkeypatch.setenv("SOCIAL_QUEUE_FALLBACK", str(fb))
    monkeypatch.setattr(queue_dirs, "STATE_FILE", tmp_path / "queue_active.json")
    broken = set()
    real = queue_dirs.healthy
    monkeypatch.setattr(queue_dirs, "healthy",
                        lambda p, timeout=1: (False, "WinError 433") if p in broken else real(p, timeout))
    sent, restarts, rewrites = [], [], []
    w = queue_watch.Watch(lambda text, buttons: sent.append((text, buttons)), lambda a, b: rewrites.append((a, b)),
                          restart=lambda: restarts.append(1), sleep=lambda s: None)
    ctl = {"paused": ["Muse3"]}
    monkeypatch.setattr(post_control, "load_control", lambda: dict(ctl))
    monkeypatch.setattr(post_control, "_write", lambda path, data: ctl.update(data))
    monkeypatch.setattr(post_control, "autopost_status", lambda: {"current": ""})
    return SimpleNamespace(prim=prim, fb=fb, broken=broken, w=w, sent=sent, restarts=restarts, rewrites=rewrites,
                           ctl=ctl)


def test_mac_dinh_o_chinh(env):
    assert queue_dirs.active() == env.prim


def test_loi_1_2_lan_chua_chuyen_lan_3_thi_chuyen_va_nhan(env):
    env.broken.add(env.prim)
    env.w.tick(0)
    env.w.tick(60)
    assert queue_dirs.active_name() == "primary" and not env.sent
    env.w.tick(120)
    assert queue_dirs.active() == env.fb and env.restarts == [1]
    assert "ổ dự phòng" in env.sent[0][0] and "WinError 433" in env.sent[0][0]


def test_o_chinh_hoi_phuc_giua_chung_thi_dem_lai(env):
    env.broken.add(env.prim)
    env.w.tick(0)
    env.w.tick(60)
    env.broken.clear()
    env.w.tick(120)
    env.broken.add(env.prim)
    env.w.tick(180)
    assert queue_dirs.active_name() == "primary"


def test_ca_2_o_loi_nhan_1_lan_moi_gio(env):
    env.broken.update({env.prim, env.fb})
    for t in range(0, 600, 60):
        env.w.tick(t)
    assert queue_dirs.active_name() == "primary" and len(env.sent) == 1 and "🆘" in env.sent[0][0]


def test_o_chinh_on_dinh_lai_thi_nhan_kem_nut_quay_ve(env):
    queue_dirs.switch("fallback", "test")
    env.w.tick(0)
    env.w.tick(queue_watch.BACK_STABLE - 60)
    assert not env.sent
    env.w.tick(queue_watch.BACK_STABLE)
    assert env.sent[0][1] == [("↩️ Quay về ổ chính", queue_watch.DATA + "back")]
    env.w.tick(queue_watch.BACK_STABLE + 60)
    assert len(env.sent) == 1  # khong nhan lai ngay


def test_quay_ve_chuyen_file_sua_duong_dan_tra_lai_tam_dung(env, monkeypatch):
    queue_dirs.switch("fallback", "test")
    (env.fb / "Muse10" / "done").mkdir(parents=True)
    (env.fb / "Muse10" / "a.mp4").write_bytes(b"v" * 100)
    (env.fb / "Muse10" / "a.post.json").write_text("{}")
    (env.fb / "Muse10" / "done" / "x_b.mp4").write_bytes(b"")
    monkeypatch.setattr(queue_watch, "start_thread", lambda fn: fn())  # chay ngay, khong luong rieng
    env.w.failback()
    assert (env.prim / "Muse10" / "a.mp4").read_bytes() == b"v" * 100
    assert (env.prim / "Muse10" / "done" / "x_b.mp4").exists() and not (env.fb / "Muse10" / "a.mp4").exists()
    assert queue_dirs.active() == env.prim and env.restarts == [1]
    assert (str(env.fb), str(env.prim)) in env.rewrites
    assert env.ctl["paused"] == ["Muse3"]  # tam dung rieng Muse3 giu nguyen


def test_quay_ve_khi_o_chinh_con_loi_thi_tu_choi(env):
    queue_dirs.switch("fallback", "test")
    env.broken.add(env.prim)
    assert "vẫn lỗi" in env.w.failback() and queue_dirs.active() == env.fb


def test_dang_o_chinh_chep_moc_done_sang_du_phong(env):
    (env.prim / "Muse1" / "done").mkdir(parents=True)
    (env.prim / "Muse1" / "done" / "20261122-101010_a.mp4").write_bytes(b"")
    (env.prim / "Muse1" / "done" / "20261122-101010_a.post.json").write_text("{}")
    (env.prim / "Muse1" / "cho.mp4").write_bytes(b"v")
    env.w.tick(0)
    assert (env.fb / "Muse1" / "done" / "20261122-101010_a.post.json").exists()
    assert not (env.fb / "Muse1" / "cho.mp4").exists()


def test_healthy_that(tmp_path):
    assert queue_dirs.healthy(tmp_path / "q") == (True, "")
    assert not list((tmp_path / "q").iterdir())
    assert queue_dirs.healthy(None)[0] is False
