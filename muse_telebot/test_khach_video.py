"""Khach gui video: sua / lam dep video (suavideo), han muc theo thoi luong, phu de / vietsub, video tuong tu."""
import khach


def spec(**kw):
    base = {"loai": "suavideo", "mo_ta": "chỉnh màu sáng hơn", "tom_tat": "", "so_luong": 1, "ti_le": "9:16",
            "thoi_luong_giay": 0, "so_tap": 1, "co_tieng": True, "ngon_ngu": "", "che_do": "khong", "giong": "",
            "link": "", "dung_tep": [1]}
    return {**base, **kw}


def free_rec(**used):
    return {"used": {"day": khach.today(), **used}, "pro_until": 0}


def test_suavideo_dung_chung_han_muc_xu_ly_video():
    s = khach.normalize(spec(), "free")
    assert s["loai"] == "suavideo"
    assert khach.cost_of(s, 42.2) == {"longtieng": 1, "longtieng_sec": 43}
    assert khach.check(free_rec(), "free", s, 60) == ""
    assert "dưới" in khach.check(free_rec(), "free", s, 10 * 60)          # qua dai cho Free
    assert "hết" in khach.check(free_rec(longtieng=1), "free", s, 30)      # het luot xu ly video hom nay


def test_video_fit_cho_le_tan():
    ok = khach.video_fit(free_rec(), "free", 9)
    assert ok.startswith("xử lý được") and "tối đa 10 giây" in ok
    too_long = khach.video_fit(free_rec(), "free", 20 * 60)
    assert too_long.startswith("KHÔNG xử lý được")
    assert "chủ bot" in khach.video_fit({}, "admin", 9999)


def test_le_tan_thay_han_muc_tung_video():
    rec = {**free_rec(), "files": [{"kind": "video", "name": "a.mp4", "dur": 9.0, "path": "x",
                                    "facts": "video 0:09, 720×1280 (dọc), có tiếng, 3.1 MB"}]}
    text = khach.desk_instructions(rec, "free")
    assert "a.mp4: video 0:09, 720×1280 (dọc), có tiếng, 3.1 MB — hạn mức: xử lý được" in text
    assert "suavideo" in text and "CHƯA RÕ" in text and "KHÔNG xem được" in text


def test_le_tan_chi_nhan_chu(monkeypatch):
    """Khong gui anh / video / tep nao cho OpenAI: desk / moderate chi co input_text / text."""
    sent = {}

    class Resp:
        output, output_text = [], "ok"

    class Fake:
        class responses:
            @staticmethod
            def create(**kw):
                sent["desk"] = kw["input"]
                return Resp()

        class moderations:
            @staticmethod
            def create(**kw):
                sent["mod"] = kw["input"]
                return type("R", (), {"results": [type("X", (), {"flagged": False})()]})()
    monkeypatch.setattr(khach, "client", lambda: Fake)
    khach.desk(free_rec(), "free", "Tạo video tương tự\n[Người dùng vừa gửi: a.mp4 — video 0:09]")
    khach.moderate("mèo cam")
    assert all(c["type"] == "input_text" for m in sent["desk"] if isinstance(m["content"], list) for c in m["content"])
    assert [p["type"] for p in sent["mod"]] == ["text"]


def test_nhac_khach_moi_chua_dat_yeu_cau():
    now = 1_000_000.0
    rec = {"created": now - 3 * 3600, "seen": now - 3 * 3600}
    assert khach.nudge_due(rec, False, now)
    assert not khach.nudge_due(rec, True, now)                       # da dat yeu cau
    assert not khach.nudge_due({**rec, "nudged": now - 10}, False, now)  # da nhac roi
    assert not khach.nudge_due({**rec, "seen": now - 600}, False, now)   # vua nhan tin
    assert not khach.nudge_due({"created": now - 5 * 86400, "seen": now - 5 * 86400}, False, now)  # khach cu


def test_file_facts_doc_tren_may(tmp_path):
    from PIL import Image
    p = tmp_path / "a.png"
    Image.new("RGB", (300, 600)).save(p)
    assert khach.file_facts(p).startswith("ảnh 300×600 (dọc)")


def test_vietsub_la_phu_de_tieng_viet():
    s, why = khach.quick_spec("longtieng", "phụ đề tiếng Việt", "free")
    assert not why and s["che_do"] == "phude" and s["ngon_ngu"] == "tiếng Việt"
    assert khach.QUICK["vietsub"] == "longtieng" and khach.QUICK["lamdep"] == "suavideo"


def test_luat_nop_sua_video_va_video_tuong_tu():
    rule = khach.submit_rule({"id": "T5"}, khach.normalize(spec(), "pro"))
    assert "TRÊN CHÍNH video" in rule and "[[xong: T5]]" in rule
    same = dict(khach.normalize(spec(loai="video", thoi_luong_giay=8), "pro"), tham_chieu="video")
    assert "VIDEO MẪU" in khach.submit_rule({"id": "T6", "inputs": ["v.mp4"]}, same)
