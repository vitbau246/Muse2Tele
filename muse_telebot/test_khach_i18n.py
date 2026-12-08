"""Khach khong noi tieng Viet: tin co dinh dich sang tieng Anh (chi chu, co bo dem); nhat ky tung khach; dung thu."""
import json
from types import SimpleNamespace

import pytest

import khach
import muse_telebot as mt


@pytest.fixture
def tmp_khach(tmp_path, monkeypatch):
    monkeypatch.setattr(khach, "I18N_FILE", tmp_path / "i18n.json")
    monkeypatch.setattr(khach, "_i18n_cache", {"data": None})
    monkeypatch.setattr(khach, "LOG_DIR", tmp_path / "logs")
    return tmp_path


def fake_client(sent):
    class Resp:
        output_text = "✅ Received request <b>R4</b>."

    class C:
        def with_options(self, **kw):
            return self

        class responses:
            @staticmethod
            def create(**kw):
                sent.append(kw["input"])
                return Resp()
    return C()


def test_ngon_ngu():
    assert khach.wants_en({"lang": "en"}) and khach.wants_en({"lang": "zh-hans"})
    assert not khach.wants_en({"lang": "vi"}) and not khach.wants_en({})


def test_dich_chi_chu_co_bo_dem(tmp_khach, monkeypatch):
    sent = []
    monkeypatch.setattr(khach, "client", lambda: fake_client(sent))
    vi = "✅ Đã nhận yêu cầu <b>R4</b>."
    assert khach.to_en(vi) == "✅ Received request <b>R4</b>."
    assert khach.to_en(vi) == "✅ Received request <b>R4</b>."  # lan 2 lay tu bo dem
    assert sent == [vi] and all(isinstance(x, str) for x in sent)
    assert khach.to_en("R4 /yc 10/10") == "R4 /yc 10/10" and len(sent) == 1  # khong co chu Viet: khong dich


def test_kh_send_dich_va_ghi_nhat_ky(tmp_khach, monkeypatch):
    sent, out = [], []
    monkeypatch.setattr(khach, "client", lambda: fake_client(sent))
    monkeypatch.setattr(khach, "get_user", lambda uid: {"lang": "en"})
    monkeypatch.setattr(mt, "bot", SimpleNamespace(send_message=lambda uid, text, **k: out.append(text) or
                                                   SimpleNamespace(message_id=1)))
    mt.kh_send(5, "✅ Đã nhận yêu cầu <b>R4</b>.")
    mt.kh_send(5, "Hello from desk", translate=False)
    assert out == ["✅ Received request <b>R4</b>.", "Hello from desk"]
    rows = [json.loads(x) for x in (tmp_khach / "logs" / "5.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["kind"] for r in rows] == ["out", "out"] and rows[0]["text"].startswith("✅ Received")


def test_xoa_nhat_ky_cu(tmp_khach):
    khach.LOG_DIR.mkdir()
    p = khach.LOG_DIR / "7.jsonl"
    p.write_text('{"at": "2020-01-01 00:00:00", "kind": "in"}\n{"at": "2999-01-01 00:00:00", "kind": "in"}\n',
                 encoding="utf-8")
    khach.prune_logs()
    assert p.read_text(encoding="utf-8").count("\n") == 1 and "2999" in p.read_text(encoding="utf-8")
