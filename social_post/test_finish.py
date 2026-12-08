"""auto_post.finish: dang xong -> xoa video + cover, giu file rong cung ten + bo dang bai (chong trung van chay)."""
import pytest

import auto_post
import video_names as vn


@pytest.fixture(autouse=True)
def no_real_log(monkeypatch):
    monkeypatch.setattr(auto_post, "log", lambda msg: None)  # khong ghi vao logs\auto_post.log that


def test_dang_xong_xoa_video_giu_ten(tmp_path):
    q = tmp_path / "Muse1"
    q.mkdir()
    video = q / "tap-1.mp4"
    video.write_bytes(b"x" * 1000)
    (q / "tap-1.post.json").write_text("{}", encoding="utf-8")
    (q / "tap-1.cover1.webp").write_bytes(b"c")
    auto_post.finish(video, ok=True)
    done = list((q / "done").iterdir())
    names = sorted(f.name.split("_", 1)[1] for f in done)
    assert names == ["tap-1.mp4", "tap-1.post.json"]
    stub = next(f for f in done if f.suffix == ".mp4")
    assert stub.stat().st_size == 0 and not video.exists()
    assert vn.check(q, "tap-1.mp4")["action"] == "dup"


def test_that_bai_giu_nguyen_video(tmp_path):
    q = tmp_path / "Muse1"
    q.mkdir()
    video = q / "tap-2.mp4"
    video.write_bytes(b"x" * 1000)
    auto_post.finish(video, ok=False)
    (f,) = (q / "failed").iterdir()
    assert f.stat().st_size == 1000
