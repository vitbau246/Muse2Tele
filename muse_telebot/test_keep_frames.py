"""Long tieng / dich / phu de: giu nguyen khung hinh goc (khong ap cover, khung trong); sua / lam video moi thi ap."""
import subprocess

import pytest

import khach
import muse_team
import video_sample
import video_standard


def test_phan_loai_viec_giu_hinh():
    assert muse_team.keeps_frames({"spec": {"loai": "longtieng"}})
    assert not muse_team.keeps_frames({"spec": {"loai": "suavideo"}})
    assert not muse_team.keeps_frames({"spec": {"loai": "video"}})
    assert muse_team.keeps_frames({"text": "Lồng tiếng tiếng Anh cho video này"})
    assert muse_team.keeps_frames({"text": "Chèn phụ đề tiếng Việt cho clip đã gửi"})
    assert not muse_team.keeps_frames({"text": "Làm video 10 giây mèo chạy có phụ đề"})
    assert not muse_team.keeps_frames({"text": "Chỉnh sửa video, thêm phụ đề và làm đẹp màu"})


def test_luat_nop_va_luat_cham():
    cfg = muse_team.config()
    dub = {"id": "T3", "to": "Muse3", "text": "Lồng tiếng tiếng Anh cho video này", "parts": 1, "files": ["a.mp4"]}
    footer = muse_team._footer(dub, cfg)
    assert "giữ nguyên MỌI khung hình gốc" in footer and "không khung trống đen" not in footer
    make = {"id": "T4", "to": "Muse3", "text": "Làm video 10 giây mèo chạy", "parts": 1}
    assert "không khung trống đen" in muse_team._footer(make, cfg)
    report = muse_team.report_text({**dub, "report": ["xong"], "qc": []}, {}, "Muse báo đã xong.", cfg)
    assert "KHÔNG chấm cover, khung trống" in report
    assert "NGOẠI LỆ" in video_standard.RULE_TEXT and video_standard.RULE_VERSION == "q6"
    spec = khach.normalize({"loai": "longtieng", "che_do": "phude", "ngon_ngu": "tiếng Việt", "mo_ta": "x"}, "free")
    assert "KHÔNG chỉnh khung hình" in khach.submit_rule({"id": "T5"}, spec)
    assert khach.target_of(spec, {"duration": 9, "width": 720, "height": 1280})["frames"] is False


@pytest.fixture
def black_video(tmp_path):
    ffmpeg = video_sample.ffmpeg_exe()
    if not ffmpeg:
        pytest.skip("khong co ffmpeg")
    out = tmp_path / "black.mp4"
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=320x568:d=2",
                    "-f", "lavfi", "-i", "sine=f=440:d=2", "-shortest", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def test_bot_do_khong_tra_lai_long_tieng_vi_khung_den(black_video):
    hard, line, _ = video_sample.check(black_video, {"sound": True})
    assert any("khung trống" in h for h in hard)
    hard, line, _ = video_sample.check(black_video, {"sound": True, "frames": False})
    assert not any("khung trống" in h for h in hard) and "đen" in line  # van ghi so do cho chi huy xem
