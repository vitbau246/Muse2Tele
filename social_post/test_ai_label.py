"""Dong nhan AI cuoi caption AutoPost (2026-12-04): moi nen tang, TikTok cung dong, khong lap khi da noi la video AI,
tat / bo qua kenh, khong vuot gioi han."""
import post_kit as pk

CFG = {**pk.AI_LABEL_DEFAULTS}
LINE = CFG["text"]


def test_facebook_youtube_them_dong_rieng():
    assert pk.with_ai_label("Caption\n\n#phoido", "fanpage", "fb:1", CFG) == f"Caption\n\n#phoido\n\n{LINE}"
    assert pk.with_ai_label("Tiêu đề\nMô tả", "youtube", "yt:x", CFG).endswith(f"Mô tả\n\n{LINE}")


def test_tiktok_cung_dong():
    out = pk.with_ai_label("Phối đồ đi làm #phoido", "tiktok", "tt:thailinhtinh", CFG)
    assert out == f"Phối đồ đi làm #phoido {LINE}" and "\n" not in out


def test_khong_lap_khi_da_noi_video_ai():
    for text in (f"Cap\n\n{LINE}", "Cap 🎬 Video làm bằng AI, tự tạo miễn phí", "Video tạo bằng AI nè"):
        assert pk.with_ai_label(text, "fanpage", "", CFG) == text


def test_tat_bo_qua_rong_va_gioi_han():
    assert pk.with_ai_label("Cap", "fanpage", "", {**CFG, "enabled": False}) == "Cap"
    assert pk.with_ai_label("Cap", "fanpage", "fb:1", {**CFG, "skip": ["fb:1"]}) == "Cap"
    assert pk.with_ai_label("Cap", "tiktok", "", {**CFG, "platforms": ["fanpage"]}) == "Cap"
    assert pk.with_ai_label("", "fanpage", "", CFG) == ""
    long = "x" * pk.TIKTOK_MAX
    assert pk.with_ai_label(long, "tiktok", "", CFG) == long


def test_cau_hinh_mac_dinh_bat():
    assert pk.ai_label_config()["enabled"] is True
