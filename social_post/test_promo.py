"""Loi moi dung bot gan cuoi bai dang: link co ma kenh, TikTok ghi ten bot, tat / bo qua kenh, khong vuot gioi han."""
import post_kit as pk

CFG = {**pk.PROMO_DEFAULTS}


def test_youtube_facebook_co_link_ma_kenh():
    yt = pk.with_promo("Tiêu đề\nMô tả", "youtube", "yt:tiemcuoi3d", CFG)
    assert yt.startswith("Tiêu đề\nMô tả\n\n🎬") and "https://t.me/muse_tbot?start=src_yt_tiemcuoi3d" in yt
    fb = pk.with_promo("Caption", "fanpage", "fb:1462826416909430", CFG)
    assert "start=src_fb_1462826416909430" in fb


def test_tiktok_cung_dong_khong_co_a_cong():
    out = pk.with_promo("Trời nóng đan chiếu mát #Maoziqi #ChieuMat", "tiktok", "tt:vitbau2468", CFG)
    assert "\n" not in out and "@" not in out and out.endswith("tìm muse_tbot trên Telegram")
    assert pk.promo_code("tt:.bap.bi") == "tt__bap_bi"


def test_tat_bo_qua_va_gioi_han():
    assert pk.with_promo("Cap", "youtube", "yt:x", {**CFG, "enabled": False}) == "Cap"
    assert pk.with_promo("Cap", "fanpage", "fb:1", {**CFG, "skip": ["fb:1"]}) == "Cap"
    long = "x" * (pk.TIKTOK_MAX - 5)
    assert pk.with_promo(long, "tiktok", "tt:a", CFG) == long
    once = pk.with_promo("Cap", "youtube", "yt:x", CFG)
    assert pk.with_promo(once, "youtube", "yt:x", CFG) == once
