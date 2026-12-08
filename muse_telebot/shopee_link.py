# -*- coding: utf-8 -*-
"""
Doi link Shopee thanh link affiliate cho Muse (2026-12-03). Muse viet trong tin:
    [[shopee: <link Shopee> | <chu de>]]        (chu de tuy chon; nhieu link trong 1 lenh cach nhau dau cach)
-> bot (muse_telebot.py) goi API local cua executor (profile_queue_api.py POST /convert, cong 8887 -- cung API ma
executor bot hoan tien dung, xem foxprofile/executor/local_api.py) voi priority 2: link mua cua khach (executor,
priority 1) luon chay truoc / dung ngang viec nay; viec khi ranh (priority 3) xep sau.
  sub_id1 = ten Muse yeu cau (vd "Muse3")
  sub_id2 = tag KHONG DAU cua chu de (vd "Nhật Ký Thỏ Ngọc AI" -> "nhatkythongocai"); Shopee chi nhan a-zA-Z0-9
Moi link 1 lan POST (API local gui nhieu link 1 lan hay loi "khong khop so luong URL"). Link san pham thi xin them gia
+ hoa hong (info_timeout: chua doc kip thi bo qua, link van tra ngay); ShopeeFood chi doi link.
"""

import os
import re
import time
import unicodedata

import requests

CONVERT_URL = os.environ.get("SHOPEE_CONVERT_URL", "http://127.0.0.1:8887/convert").strip()
PRIORITY = 2                 # executor: 1 = link mua cua khach (dung ngang moi viec), 3 = viec khi ranh
WAIT_SECONDS = 900           # cho duoc cap profile toi da (job priority 1 cua executor chen truoc)
INFO_TIMEOUT = 8             # link san pham: cho gia / hoa hong toi da ngan nay giay roi tra link
MAX_LINKS = 5                # moi lenh / moi tin
SUB_ID_MAX = 50
# Quy tac gui vao bo nho dai han moi Muse (muse_telebot MEMORY_RULES "shopee_rule"); doi noi dung -> tang phien ban
RULE_VERSION = "s1"
RULE_TEXT = (
    "Cập nhật bộ nhớ dài hạn (thiết lập cố định của chủ, áp dụng từ giờ): LỆNH ĐỔI LINK SHOPEE AFFILIATE.\n"
    "Khi cần gắn link sản phẩm Shopee vào bài đăng / mô tả / bình luận, KHÔNG dùng link gốc (không tính hoa hồng). "
    "Viết đúng 1 dòng:\n"
    "[[shopee: <link Shopee> | <chủ đề kênh>]]\n"
    "(nhiều link thì cách nhau dấu cách, tối đa 5 link / lệnh; chủ đề viết đúng tên chủ đề kênh em đang làm, bỏ trống "
    "thì bot tự lấy chủ đề video em đang làm). Rồi chờ: bot đổi sang link affiliate (thường dưới 1 phút, lúc bận có thể "
    "lâu hơn) và gửi vào chính chat này dạng \"[Bot — S<số>] … → <link affiliate>\". Chỉ dùng đúng link sau dấu →. "
    "Nhận link shopee.vn, s.shopee.vn, shp.ee, ShopeeFood. Không tự đổi link bằng cách khác, không đoán link.\n"
    "Đã lưu thì trả lời ngắn: \"Đã lưu lệnh đổi link Shopee\" (không chép lại mẫu lệnh)."
)
URL_RE = re.compile(r"https?://[^\s<>\"')\]|]+", re.IGNORECASE)
SHOPEE_HOST_RE = re.compile(r"^(?:[\w-]+\.)*(?:shopee\.vn|shp\.ee|shopeefood\.vn|foody\.vn)$", re.IGNORECASE)
FOOD_HOST_RE = re.compile(r"(?:^|\.)(?:shopeefood\.vn|foody\.vn)$", re.IGNORECASE)


class ConvertError(Exception):
    pass


def host(url):
    m = re.match(r"https?://([^/?#:]+)", url or "", re.IGNORECASE)
    return (m.group(1) if m else "").lower()


def is_shopee(url):
    return bool(SHOPEE_HOST_RE.match(host(url)))


def is_food(url):
    return bool(FOOD_HOST_RE.search(host(url)))


def _plain(text):
    """Bo dau tieng Viet (đ -> d)."""
    plain = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in plain if unicodedata.category(c) != "Mn")


def tag(text):
    """Chu de -> tag khong dau, chi a-z0-9 (Shopee bo moi ky tu khac): 'Nhật Ký Thỏ Ngọc AI' -> 'nhatkythongocai'."""
    return re.sub(r"[^a-z0-9]", "", _plain(text).lower())[:SUB_ID_MAX]


def sub_id(text):
    """Gia tri sub_id an toan cho Shopee (a-zA-Z0-9, giu hoa thuong): 'Muse3' -> 'Muse3'."""
    return re.sub(r"[^A-Za-z0-9]", "", _plain(text))[:SUB_ID_MAX]


def parse_request(args):
    """Tham so lenh [[shopee: ...]] -> (cac link Shopee, chu de). Khong co link Shopee that -> ([], chu de) (Muse
    trich lai mau lenh: bo qua). Link khong phai Shopee bi bo."""
    first = args[0] if args else ""
    topic = args[1].strip() if len(args) > 1 else ""
    urls, seen = [], set()
    for u in URL_RE.findall(first):
        u = u.rstrip(".,;")
        if is_shopee(u) and u not in seen:
            seen.add(u)
            urls.append(u)
    return urls[:MAX_LINKS], topic


def _vnd(v):
    if v in (None, ""):
        return ""
    if isinstance(v, (int, float)):
        return f"{int(v):,}đ".replace(",", ".")
    return str(v).strip()


def convert(url, sub1, sub2, timeout_extra=30, post=None):
    """Doi 1 link -> {"link", "price", "commission"} (price / commission: chu hien thi, "" = khong co).
    Loi (API tat, profile ban qua WAIT_SECONDS, khong doi duoc) -> ConvertError."""
    post = post or requests.post
    food = is_food(url)
    body = {"urls": [url], "priority": PRIORITY, "include_info": not food,
            "sub_id1": sub_id(sub1), "sub_id2": tag(sub2),
            "wait_seconds": WAIT_SECONDS, "name": "muse-shopee", "owner": sub_id(sub1) or "muse"}
    if not food:
        body["info_timeout"] = INFO_TIMEOUT
    try:
        r = post(CONVERT_URL, json=body, timeout=WAIT_SECONDS + INFO_TIMEOUT + timeout_extra)
    except requests.RequestException as e:
        raise ConvertError(f"không gọi được API đổi link ({CONVERT_URL}): {type(e).__name__}") from e
    try:
        data = r.json()
    except ValueError:
        raise ConvertError(f"API đổi link trả HTTP {r.status_code}: {r.text[:200]}") from None
    if r.status_code != 200 or not isinstance(data, dict) or not data.get("ok"):
        reason = data.get("reason") if isinstance(data, dict) else None
        err = data.get("error") if isinstance(data, dict) else ""
        if reason == "busy":
            raise ConvertError(f"profile affiliate bận quá {WAIT_SECONDS // 60} phút, chưa đổi được")
        raise ConvertError(f"API không đổi được link ({reason or f'HTTP {r.status_code}'}): {str(err)[:200]}")
    try:
        if data.get("items"):
            item = data["items"][0]
            link, price, comm = str(item["link"]).strip(), item.get("price"), item.get("commission")
        else:
            link, price, comm = str(data["links"][0]).strip(), None, None
    except (KeyError, TypeError, IndexError):
        raise ConvertError(f"API trả dữ liệu lạ: {r.text[:200]}") from None
    if not link.startswith("http"):
        raise ConvertError(f"API trả link không hợp lệ: {link[:200]}")
    return {"link": link, "price": _vnd(price), "commission": _vnd(comm)}


def reuse(records, url, sub1, sub2, max_age, now=None):
    """Link da doi truoc do (cung link + cung sub_id) con trong max_age giay -> ban ghi; khong co -> None."""
    now = now or time.time()
    s1, s2 = sub_id(sub1), tag(sub2)
    for rec in sorted((records or {}).values(), key=lambda r: -r.get("at", 0)):
        for it in rec.get("items") or []:
            if (it.get("url") == url and it.get("link") and rec.get("sub1") == s1 and rec.get("sub2") == s2
                    and now - rec.get("at", 0) < max_age):
                return it
    return None
