"""O soan Business Suite la Draft.js: chu chi tren DOM (fill) ma state Draft rong thi Facebook dang bai KHONG co chu
(2026-12-04) -> kiem tra phai xet state Draft, o khong phai Draft moi xet DOM."""
import fanpage_post as fp

CAP = "Đi làm phối áo đúng cách là thành quý cô ✨\n\n#phoido #thoitrangcongso"


def test_dom_co_chu_nhung_draft_rong_la_chua_dien():
    assert not fp.caption_shown(CAP, [{"draft": "", "dom": CAP}])


def test_draft_co_chu_la_da_dien():
    assert fp.caption_shown(CAP, [{"draft": CAP, "dom": CAP.replace("\n\n", "\n\n\n")}])


def test_o_khong_phai_draft_xet_dom():
    assert fp.caption_shown(CAP, [{"draft": None, "dom": CAP}])
    assert not fp.caption_shown(CAP, [{"draft": None, "dom": ""}])


def test_nhieu_o_va_rong():
    assert fp.caption_shown(CAP, [{"draft": None, "dom": "mô tả ảnh"}, {"draft": CAP, "dom": ""}])
    assert not fp.caption_shown(CAP, [])
    assert not fp.caption_shown("", [{"draft": "abc", "dom": "abc"}])


def test_js_dat_state_qua_onchange():
    assert "onChange" in fp.DRAFT_SET_JS and "createFromText" in fp.DRAFT_SET_JS
    assert "wrappedJSObject" in fp.DRAFT_FIND_JS  # Camoufox: sandbox khong thay thuoc tinh React neu khong qua day
