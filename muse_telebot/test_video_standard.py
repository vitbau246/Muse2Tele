# -*- coding: utf-8 -*-
"""pytest muse_telebot/test_video_standard.py -- quy chuan video (phan chung + phan doi), do khung trong."""
import subprocess

import pytest

import muse_team
import video_sample
import video_standard

FFMPEG = video_sample.ffmpeg_exe()


def make_video(path, parts):
    """parts: [(mau ffmpeg, giay)] -> video 180x320 noi tiep."""
    inputs, chains = [], []
    for i, (color, sec) in enumerate(parts):
        inputs += ["-f", "lavfi", "-i", f"color=c={color}:s=180x320:r=25:d={sec}"]
        chains.append(f"[{i}:v]")
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *inputs, "-filter_complex",
           "".join(chains) + f"concat=n={len(parts)}:v=1:a=0[v]", "-map", "[v]", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    return path


@pytest.mark.skipif(not FFMPEG, reason="can ffmpeg")
def test_blank_spans(tmp_path):
    v = make_video(tmp_path / "a.mp4", [("black", 1), ("0x3366aa", 2), ("white", 1), ("0x3366aa", 1)])
    spans = video_sample.blank_spans(v)
    kinds = [k for _, _, k in spans]
    assert kinds == ["đen", "trắng"], spans
    assert spans[0][0] == 0 and 0.9 <= spans[0][1] <= 1.1
    assert "khung trống đen 0.0" in video_sample.blank_text(spans)
    ok = make_video(tmp_path / "b.mp4", [("0x3366aa", 2), ("0x202020", 1)])  # canh toi (khong phai den tuyen) van dat
    assert video_sample.blank_spans(ok) == []
    hard, line, _ = video_sample.check(v)
    assert any("khung trống" in h for h in hard) and "khung trống đen" in line


def test_rule_texts():
    t = video_standard.RULE_TEXT
    for must in ("100 MB", "5 giây", "COVER", "KHÔNG BAO GIỜ", "SnapVidBox", "yt-dlp", "1/3 dưới", "3–9 giây",
                 "4 ảnh khung chính", "STORYBOARD", "[Việc T..]", "xác nhận đã lưu",
                 # q3: 5 tieu chuan bat buoc cua chu
                 "TIÊU CHUẨN BẮT BUỘC", "chủ yêu cầu trực tiếp", "slideshow", "1080p", "VIDEO DỌC 9:16",
                 "TỐI THIỂU 20 GIÂY", "MÀU VÀNG", "GIỮA ảnh"):
        assert must in t, must
    assert video_standard.RULE_VERSION == "q6"
    assert "--http-chunk-size 10M" in video_standard.RULE_TEXT and "[[cookie: youtube]]" in video_standard.RULE_TEXT
    assert "Làm MỜ đúng dải" in video_standard.RULE_TEXT and "bằng dải nền trước khi" not in video_standard.RULE_TEXT
    assert "không thêm cover" not in t  # video long tieng cung co cover
    assert "TRANG:" in video_standard.INFO_PAGE and "Mã việc" in video_standard.INFO_PAGE
    assert "{tid}" in video_standard.TEAM_SUBMIT
    assert video_standard.TEAM_SUBMIT.format(tid="T7").count("T7") == 1


def test_team_footer_has_team_rules():
    cfg = dict(muse_team.config(), one_video=True, video=True)
    text = muse_team._footer({"id": "T7", "text": "Làm 1 video theo kịch bản", "to": "Muse2"}, cfg)
    assert "Caption:" in text, text  # viec video
    assert "ĐÍNH KÈM file video" in text and "Mã việc T7" in text and "KHÔNG tự cắt" in text
    seg = muse_team._footer({"id": "T8", "text": "x", "to": "Muse2", "parts": 3, "part": 2, "segment": True}, cfg)
    assert "chỉ đoạn 1 mở đầu bằng cover" in seg
    assert "khung trống" in muse_team.VIDEO_QC_RULE and "cover tiêu đề" in muse_team.VIDEO_QC_RULE
