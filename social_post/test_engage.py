"""Tuong tac cheo Facebook (dot E5 2026-11-20: 4 binh luan cung nick ca nhan, 8 cau la loi nhan xet / che bai)."""
import pytest

import engage
import engage_jobs as ej
import wipe_posts

E5 = [  # cau Muse tra loi that o dot E5 (bi dang len bai)
    "Bài viết ngắn gọn, đúng trọng tâm: quảng bá bot AI miễn phí làm ảnh/video. Nhưng là bài chỉ có chữ, không kèm ảnh",
    "Bài này là lời mời dùng thử bot AI miễn phí làm ảnh/video, viết ngắn gọn và dễ hiểu, nhưng hơi chung chung",
    "Bài này đúng trend AI tạo ảnh/video miễn phí, nhưng chỉ có chữ, không có ảnh hay video demo để chứng minh",
    "Bài của Page \"Sống Cùng AI\" — nội dung mời dùng thử bot AI tạo ảnh/video miễn phí, kêu gọi hành động rõ ràng",
]
GOOD = [
    "Hướng dẫn rõ ràng từng bước, xem xong làm theo là đăng ký được luôn 😊",
    "Set 300k mà nhìn sang quá trời, đi tiệc là nổi bật luôn 😍",
    "Bình minh trên Đỉnh Lửa đẹp xỉu, nhất là lúc cha dạy Kai về Vòng Lửa 🔥 Hóng tập 2 quá!",
]


@pytest.mark.parametrize("text", E5)
def test_loi_nhan_xet_chi_like(text):
    assert ej.comment_from_reply(text) == ""


@pytest.mark.parametrize("text", GOOD)
def test_binh_luan_nguoi_xem_van_dang(text):
    assert ej.comment_from_reply(text) == text


def test_cau_hoi_xin_binh_luan_khong_xin_nhan_xet():
    assert "nhận xét ngắn" not in ej.QUESTION and "bình luận" in ej.QUESTION and ej.LIKE_ONLY in ej.QUESTION


class FakeFb:
    def __init__(self, ids):
        self.ids = list(ids)  # danh tinh lan luot tra ve cho fetch /me


@pytest.fixture
def page(monkeypatch):
    calls = {"switch": 0, "ready": 0}
    monkeypatch.setattr(wipe_posts, "fb_identity_here", lambda fb: fb.ids.pop(0) if len(fb.ids) > 1 else fb.ids[0])
    monkeypatch.setattr(wipe_posts, "fb_act_as_page", lambda fb, p, n: calls.__setitem__("switch", calls["switch"] + 1))
    monkeypatch.setattr(engage, "fb_ready", lambda fb, url: calls.__setitem__("ready", calls["ready"] + 1))
    monkeypatch.setattr(engage, "log", lambda msg: None)
    return calls


def test_van_dung_tu_cach_trang_thi_khong_lam_gi(page):
    engage.fb_keep_page(FakeFb(["651"]), "651", "LinkLink", "651", "u")
    assert page == {"switch": 0, "ready": 0}


def test_bi_chuyen_ve_nick_ca_nhan_thi_chuyen_lai(page):
    engage.fb_keep_page(FakeFb(["do.tuan.viet", "651"]), "651", "LinkLink", "651", "u")
    assert page == {"switch": 1, "ready": 1}


def test_chuyen_lai_khong_duoc_thi_dung_khong_binh_luan(page):
    with pytest.raises(engage.NotAsPage):
        engage.fb_keep_page(FakeFb(["do.tuan.viet"]), "651", "LinkLink", "651", "u")
