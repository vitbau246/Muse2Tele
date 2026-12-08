# -*- coding: utf-8 -*-
"""Lenh [[shopee: ...]] cua Muse: doi link Shopee -> affiliate qua API local (priority 2, sub_id1 = Muse, sub_id2 = tag
khong dau cua chu de), gui link vao dung chat Muse."""
import pytest

import muse_telebot as mt
import shopee_link as sl

CHAT = {"profile": "Muse3", "key": "Muse3", "tg": "-100/5", "url": "u", "team": None}


class Resp:
    def __init__(self, data, status=200):
        self.data, self.status_code, self.text = data, status, str(data)

    def json(self):
        return self.data


def test_tag_strips_accents_and_symbols():
    assert sl.tag("Nhật Ký Thỏ Ngọc AI") == "nhatkythongocai"
    assert sl.tag("Đồ gia dụng #1 - nhà bếp") == "dogiadung1nhabep"
    assert sl.sub_id("Muse3") == "Muse3"
    assert sl.tag("") == ""


def test_parse_request_keeps_only_shopee_links():
    urls, topic = sl.parse_request(["https://s.shopee.vn/abc https://youtu.be/x https://shopee.vn/product/1/2.",
                                    "Bé Ăn Ngon"])
    assert urls == ["https://s.shopee.vn/abc", "https://shopee.vn/product/1/2"] and topic == "Bé Ăn Ngon"
    assert sl.parse_request(["<link Shopee>"]) == ([], "")


def test_convert_sends_priority_2_and_sub_ids():
    sent = {}

    def post(url, json=None, timeout=None):
        sent.update(json)
        return Resp({"ok": True, "links": ["https://s.shopee.vn/aff1"],
                     "items": [{"link": "https://s.shopee.vn/aff1", "price": "189.000₫", "commission": 12000}]})
    res = sl.convert("https://shopee.vn/product/1/2", "Muse3", "Nhật Ký Thỏ Ngọc AI", post=post)
    assert sent["priority"] == 2 and sent["sub_id1"] == "Muse3" and sent["sub_id2"] == "nhatkythongocai"
    assert sent["include_info"] is True and sent["info_timeout"] == sl.INFO_TIMEOUT
    assert res == {"link": "https://s.shopee.vn/aff1", "price": "189.000₫", "commission": "12.000đ"}


def test_convert_food_link_only_converts():
    sent = {}

    def post(url, json=None, timeout=None):
        sent.update(json)
        return Resp({"ok": True, "links": ["https://s.shopee.vn/food"]})
    assert sl.convert("https://shopeefood.vn/ha-noi/quan-a", "Muse9", "x", post=post)["link"] == "https://s.shopee.vn/food"
    assert sent["include_info"] is False and "info_timeout" not in sent


def test_convert_busy_raises():
    with pytest.raises(sl.ConvertError, match="bận"):
        sl.convert("https://shopee.vn/product/1/2", "Muse3", "x",
                   post=lambda *a, **k: Resp({"ok": False, "reason": "busy", "error": "x"}, 503))


@pytest.fixture
def env(monkeypatch):
    state, jobs, notes, spawned = {}, [], [], []
    monkeypatch.setattr(mt, "load_state", lambda tid=None: state)
    monkeypatch.setattr(mt, "update_state", lambda change, tid=None: change(state))
    monkeypatch.setattr(mt, "put_job", lambda job: jobs.append(job))
    monkeypatch.setattr(mt, "send_text", lambda target, text, kb=None, parse_mode="HTML": notes.append(text))
    monkeypatch.setattr(mt, "spawn", lambda fn, *a, team=None: spawned.append((fn, a)))
    monkeypatch.setattr(mt, "plan_records", lambda: {"Muse3": {"pending": {"topic": "Nhật Ký Thỏ Ngọc AI"}}})
    return state, jobs, notes, spawned


def test_take_text_uses_current_plan_topic(env):
    state, jobs, notes, spawned = env
    mt.shopee_take_text("Muse3", CHAT, "Em cần link:\n[[shopee: https://shopee.vn/product/1/2]]\n"
                                       "[[Shopee: <link> | chủ đề]]")
    assert list(state["shopee"]) == ["S1"]
    rec = state["shopee"]["S1"]
    assert rec["sub1"] == "Muse3" and rec["sub2"] == "nhatkythongocai"
    assert [a[0] for _, a in spawned] == ["S1"] and any("S1" in n for n in notes)


def test_explicit_topic_wins(env):
    state, *_ = env
    mt.shopee_take_text("Muse3", CHAT, "[[shopee: https://s.shopee.vn/x | Đồ chơi bé]]")
    assert state["shopee"]["S1"]["sub2"] == "dochoibe"


def test_run_sends_link_to_same_muse_and_reuses(env, monkeypatch):
    state, jobs, notes, _ = env
    calls = []
    monkeypatch.setattr(sl, "convert", lambda url, s1, s2: calls.append(url) or
                        {"link": "https://s.shopee.vn/aff", "price": "", "commission": ""})
    state["shopee"] = {"S1": {"status": "doi", "at": 1}}
    mt.shopee_run("S1", CHAT, ["https://shopee.vn/product/1/2"], "Thỏ")
    assert state["shopee"]["S1"]["status"] == "gui"
    job = jobs[-1]
    assert job["kind"] == "fetch_send" and job["chat"] is CHAT and "https://s.shopee.vn/aff" in job["text"]
    assert "sub_id1 = Muse3" in job["text"] and "sub_id2 = tho" in job["text"]
    state["shopee"]["S1"].update(sub1="Muse3", sub2="tho", at=__import__("time").time())
    state["shopee"]["S2"] = {"status": "doi", "at": 2}
    mt.shopee_run("S2", CHAT, ["https://shopee.vn/product/1/2"], "Thỏ")
    assert calls == ["https://shopee.vn/product/1/2"]  # lan 2: dung lai link cu, khong goi API


def test_run_failure_tells_muse(env, monkeypatch):
    state, jobs, notes, _ = env

    def boom(*a, **k):
        raise sl.ConvertError("profile affiliate bận quá 15 phút, chưa đổi được")
    monkeypatch.setattr(sl, "convert", boom)
    state["shopee"] = {"S1": {"status": "doi", "at": 1}}
    mt.shopee_run("S1", CHAT, ["https://shopee.vn/product/1/2"], "")
    assert state["shopee"]["S1"]["status"] == "loi"
    assert "KHÔNG đổi được" in jobs[-1]["text"] and "sub_id2 = trống" in jobs[-1]["text"]
