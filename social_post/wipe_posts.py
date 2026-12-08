# -*- coding: utf-8 -*-
"""
Xoa bai da dang tren kenh cua 1 profile FoxProfile (KHONG hoan tac duoc):
  - fanpage: Trang Facebook -- Bang dieu khien chuyen nghiep > Thu vien noi dung (Tu truoc den nay), chon toi da 50 bai
    / luot > "..." > Xoa bai viet > Xac nhan; lap den khi het. --keep-today giu bai dang "Hom nay" (vd bai anh dai dien
    / anh bia vua doi khi rebrand: xoa bai do co the mat luon anh).
  - youtube: YouTube Studio > Noi dung, tab Video / Shorts / Truc tiep: chon tat ca > Thao tac khac > Xoa vinh vien.
  - tiktok: tiktok_manage.py --delete-all --expect-account.
Kenh mac dinh lay tu Bang dang bai (data/post_map.json); --fanpage / --youtube / --tiktok de chi dinh kenh khac.
Facebook: phai dung voi tu cach Trang -- script mo facebook.com/<id> va bam "Chuyen ngay" neu can, roi so ten Trang.

  python wipe_posts.py --profile Muse10 --platforms fanpage,youtube,tiktok [--dry-run] [--keep-today]
  python wipe_posts.py --profile Muse10 --platforms fanpage --fanpage 61576086092722
  python wipe_posts.py --profile Muse10 --platforms youtube --youtube phoidocungthailinhtinh

Ket qua: dong WIPE_RESULT=<json> va data/wipe_<profile>.json (dashboard > Bang dang bai > Xoa bai doc file nay):
  {"running": false, "at": ..., "results": {"youtube": {"status": "ok"|"error"|..., "target", "deleted", "left",
   "message"}}}
Ma thoat: 0 = xong het, 1 = co nen tang loi, 2 = sai tham so / chua co kenh.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

import fanpage_jobs
from fanpage_jobs import BASE_DIR, DATA_DIR
from fox_common import (FoxError, FoxSession, FoxUnavailable, close_work_tab, log, open_work_tab, renew_work_tab,
                        wait_for)

import create_channels as cc
import youtube_post as yp

PLATFORMS = ("fanpage", "youtube", "tiktok")
TAB_LOST = ("No tab at index", "TargetClosedError", "has been closed", "interrupted by another navigation")
ATTEMPTS = 4  # tab lam viec hay bi tien trinh khac (vd Kiem tra tai khoan) dong / dieu khien giua chung: mo lai va lam tiep


class WipeError(Exception):
    pass


def safe(profile: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in profile)


def result_file(profile: str):
    return DATA_DIR / f"wipe_{safe(profile)}.json"


def write_result(profile: str, data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = result_file(profile).with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, result_file(profile))


def mapped(profile: str) -> dict:
    try:
        return (json.loads((DATA_DIR / "post_map.json").read_text(encoding="utf-8")).get("profiles") or {}) \
            .get(profile) or {}
    except (OSError, ValueError):
        return {}


def with_tab(profile: str, fn, *args):
    """Chay fn(fb, *args) tren 1 tab rieng; mat tab giua chung thi mo lai, toi da ATTEMPTS lan."""
    for i in range(ATTEMPTS):
        try:
            with FoxSession(profile) as fb:
                open_work_tab(fb)
                try:
                    return fn(fb, *args)
                finally:
                    try:
                        close_work_tab(fb)
                    except FoxError:
                        pass
        except FoxError as e:
            if i + 1 >= ATTEMPTS or not any(t in str(e) for t in TAB_LOST):
                raise
            log(f"Mat tab lam viec ({str(e)[:80]}), mo lai (lan {i + 2})")
            time.sleep(5)


# ---------------- YouTube ----------------

YT_TABS = (("upload", "Video"), ("short", "Shorts"), ("live", "Trực tiếp"))
YT_DELETE = ["Xóa vĩnh viễn", "Xoá vĩnh viễn", "Delete forever"]
YT_ROWS = "() => document.querySelectorAll('ytcp-video-row').length"
# Chuoi selector phai nam tren 1 dong: xuong dong giua chuoi JS -> "string literal contains an unescaped line break"
# (2026-11-16: moi lan xoa that tren YouTube deu loi; --dry-run khong toi buoc nay nen khong lo)
YT_HEADER_BOX = ("() => { const c = document.querySelector('ytcp-table-header #selection-checkbox, "
                 "ytcp-table-header ytcp-checkbox-lit, #header ytcp-checkbox-lit'); if (!c) return null; "
                 "const r = c.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }")
YT_ACK_BOX = """() => { const c = [...document.querySelectorAll('ytcp-checkbox-lit, [role=checkbox]')].find(e => e.offsetParent
  && e.getAttribute('aria-checked') !== 'true' && e.closest('tp-yt-paper-dialog, ytcp-dialog, ytcp-confirmation-dialog'));
  if (!c) return null; const r = c.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }"""
YT_SELECTED = """() => { const b = document.querySelector('ytcp-bulk-actions'); const t = (b && b.offsetParent && b.innerText) || '';
  const m = t.match(/[0-9]+/); return m ? Number(m[0]) : 0; }"""


def yt_open_tab(fb, cid, tab):
    cc.goto(fb, f"https://studio.youtube.com/channel/{cid}/videos/{tab}")
    wait_for(lambda: cc.js(fb, YT_ROWS) or "Không có nội dung" in cc.body(fb, 3000)
             or "No content" in cc.body(fb, 3000), 30)
    time.sleep(3)
    return cc.js(fb, YT_ROWS)


def wipe_youtube(fb, handle: str, dry: bool) -> dict:
    handle = handle.lstrip("@")
    cid = yp.channel_id_of(fb, handle)
    if not yp.switch_channel(fb, handle):  # Studio chi mo kenh dang dung
        raise WipeError(f"tai khoan Google cua profile khong quan ly kenh @{handle}")
    deleted, left = 0, {}
    for tab, label in YT_TABS:
        for _ in range(40):
            n = yt_open_tab(fb, cid, tab)
            if not n or dry:
                if n:
                    left[label] = n
                break
            pt = cc.js(fb, YT_HEADER_BOX)
            if not pt:
                raise WipeError(f"YouTube {label}: khong thay o chon tat ca")
            fb.click_at(*pt)
            time.sleep(2)
            cc.click_text(fb, ["Chọn tất cả", "Select all"], "a, span, [role=button], ytcp-button")
            time.sleep(2)
            count = cc.js(fb, YT_SELECTED) or n
            for attempt in range(2):  # menu "Thao tac khac" doi khi mo cham / dong ngay (Muse5, Muse8 2026-11-16)
                cc.click_text_wait(fb, ["Thao tác khác", "More actions"], 15)
                time.sleep(3)
                try:
                    cc.click_text_wait(fb, YT_DELETE, 15,
                                       "tp-yt-paper-item, [role=option], [role=menuitem], yt-formatted-string")
                    break
                except cc.StepError:
                    cc.shot(fb, f"wipe_yt_menu{attempt}")
                    if attempt:
                        raise
                    fb.press("Escape")
                    time.sleep(2)
            time.sleep(3)
            pt = cc.js(fb, YT_ACK_BOX)
            if not pt:
                raise WipeError(f"YouTube {label}: khong thay o xac nhan xoa vinh vien")
            fb.click_at(*pt)
            time.sleep(2)
            cc.click_text_wait(fb, YT_DELETE, 15, "tp-yt-paper-dialog ytcp-button, ytcp-dialog ytcp-button, "
                                                  "tp-yt-paper-dialog button, ytcp-dialog button")
            log(f"YouTube {label}: xoa {count} video")
            time.sleep(30)  # Studio xoa ngam, danh sach cap nhat cham
            deleted += count
        else:
            left[label] = yt_open_tab(fb, cid, tab)
    if dry:
        log(f"YouTube @{handle}: --dry-run, con {left}")
    return {"deleted": deleted, "left": left, "target": "@" + handle}


# ---------------- Facebook ----------------

FB_LIBRARY = "https://www.facebook.com/professional_dashboard/content/content_library/"
# Giao dien Trang 2026-11: ten Trang la h2 hien dau tien (ngoai [role=main]) (h1 duy nhat la "Quan ly trang" o cot trai)
FB_NAME_JS = """() => { const skip = ['Thông báo', 'Notifications', 'Facebook', 'Quản lý trang', 'Manage Page', 'Mới', 'New',
    'Trước đó', 'Earlier'];
  const ok = e => e.offsetParent && e.innerText.trim() && !skip.includes(e.innerText.trim());
  const e = [...document.querySelectorAll('[role=main] h1, h1')].find(ok) || [...document.querySelectorAll('h2')].find(ok);
  return ((e && e.innerText) || '').trim(); }"""
FB_ROWS = """() => [...document.querySelectorAll('[role=checkbox], input[type=checkbox]')].filter(e => e.offsetParent).map((c, i) => {
  let row = c; while (row.parentElement && row.parentElement.querySelectorAll('[role=checkbox], input[type=checkbox]').length === 1) row = row.parentElement;
  const t = (row.innerText || '').split(String.fromCharCode(10)).join(' | ');
  return {i, t: t.slice(0, 200), checked: c.checked || c.getAttribute('aria-checked') === 'true',
          header: t.includes('Bản xem trước') || t.includes('Preview')}; })"""
FB_ROW_PT = """(i) => { const c = [...document.querySelectorAll('[role=checkbox], input[type=checkbox]')].filter(e => e.offsetParent)[i];
  c.scrollIntoView({block: 'center'}); const r = c.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }"""
FB_SCROLL = """() => { const s = [...document.querySelectorAll('div')].filter(d => d.scrollHeight > d.clientHeight + 50
  && d.clientHeight > 300 && getComputedStyle(d).overflowY !== 'visible').pop(); if (!s) return 0;
  const before = s.scrollTop; s.scrollTop += 400; return s.scrollTop - before; }"""
FB_RANGE_BTN = """() => { const e = [...document.querySelectorAll('[role=button], [role=combobox]')].find(e => e.offsetParent
  && /ngày qua|Năm nay|Hôm nay|Từ trước đến nay|days|This year|Today|Lifetime/.test(e.innerText || '')); if (!e) return null;
  const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }"""
FB_MORE_BTN = """() => { const x = [...document.querySelectorAll('[role=button]')].find(e => e.offsetParent
  && ['Xuất dữ liệu', 'Export data'].includes((e.innerText || '').trim())); if (!x) return null;
  const r = x.getBoundingClientRect(); return [r.right + 34, r.y + r.height / 2]; }"""
TODAY = ("Hôm nay", "Today")


def fb_page_url(page: str) -> str:
    if page.startswith("http"):
        return page
    return f"https://www.facebook.com/profile.php?id={page}" if page.startswith("615") else \
        f"https://www.facebook.com/{page}"


def fb_key(url: str) -> str:
    """Khoa nhan dien 1 trang Facebook tu URL: id trong profile.php?id=..., khong thi ten duong dan (vanity)."""
    m = re.search(r"[?&]id=(\d+)", url)
    if m:
        return m.group(1)
    m = re.match(r"https?://(?:www\.|m\.)?facebook\.com/([^/?#]+)", url)
    return (m.group(1) if m else url).lower()


def fb_identity(fb) -> str:
    """Danh tinh dang dung Facebook (Trang hay trang ca nhan): facebook.com/me chuyen huong ve trang cua no."""
    cc.goto(fb, "https://www.facebook.com/me")
    wait_for(lambda: "/me" not in fb.url().rstrip("/")[-3:], 20)
    time.sleep(3)
    return fb_key(fb.url())


FB_ME_FETCH = "async () => { const r = await fetch('/me', {credentials: 'include'}); return r.url; }"


def fb_identity_here(fb) -> str:
    """Nhu fb_identity nhung khong roi trang dang mo (hop thoai xac nhan van giu): fetch /me trong trang."""
    return fb_key(fb.evaluate(FB_ME_FETCH))


def fb_check_identity(fb, key: str, title: str) -> None:
    """Chi xoa khi DANG dung voi tu cach dung Trang nay. Kiem tra truoc MOI luot xoa: tien trinh khac (Kiem tra tai
    khoan, dang Fanpage) co the chuyen phien ve trang ca nhan giua chung -> Thu vien noi dung la cua trang ca nhan
    (2026-11-16: da xoa nham 8 bai tren trang ca nhan chu vi chi so 'co nut sua anh bia')."""
    now = fb_identity(fb)
    if now != key:
        raise WipeError(f"Facebook dang dung voi tu cach {now!r}, khong phai Trang {title!r} ({key}): DUNG, khong xoa")


def front(fb, cond):
    """Dieu kien cho kem dua tab lam viec len truoc: 2026-11-17 Trang / Thu vien noi dung ket man logo / trang trang khi
    bot hoac AutoPost keo tab khac len (Camoufox: cua so nam duoi khong ve)."""
    def check():
        if getattr(fb, "tab", None) is not None:
            try:
                fb.tab_select(fb.tab)
            except FoxError:
                pass
        return cond()
    return check


def fb_act_as_page(fb, page: str, name: str) -> tuple[str, str]:
    """Mo Trang, lay khoa (id profile / vanity) + ten; chuyen sang dung voi tu cach Trang neu chua.
    Tra (khoa, ten). Sai ten / khong chuyen duoc -> WipeError (khong xoa gi)."""
    for attempt in range(2):  # may ban / nhieu trinh duyet cung chay: Trang tai cham, doc ten som ra rong
        if attempt:
            renew_work_tab(fb)  # tab ket man logo: tai lai van ket, tab moi thi khong
        cc.goto(fb, fb_page_url(page))
        if wait_for(front(fb, lambda: cc.js(fb, FB_NAME_JS)), 60):
            break
        log(f"Facebook: Trang {page} chua hien ten (lan {attempt + 1}), tai lai")
    time.sleep(4)
    key, title = fb_key(fb.url()), cc.js(fb, FB_NAME_JS)
    if not title and name and key.isdigit() and key != str(page):
        # Trang ho so cua Page treo o man hinh logo (Muse8 / Muse4 2026-11-16, trang chu van tai duoc) nhung URL da
        # chuyen huong ra id that cua Page: chuyen tu cach qua menu tai khoan ("Chuyen sang <ten>") roi BAT BUOC
        # facebook.com/me == id do. Sai ten thi menu khong co nut, /me khong khop -> khong xoa.
        log(f"Facebook: Trang {page} (id {key}) khong hien noi dung, chuyen tu cach qua menu tai khoan")
        if fb_identity(fb) != key:
            cc.fb_switch_to(fb, name)
        fb_check_identity(fb, key, name)
        return key, name
    if not title or (name and name.casefold() not in title.casefold()):
        raise WipeError(f"Trang {page} ten la {title!r}, khong phai {name or '?'!r}: khong xoa")
    if fb_identity(fb) == key:
        return key, title
    cc.goto(fb, fb_page_url(page))
    time.sleep(6)
    # Nut tren Trang: "Chuyen ngay" (LinkLink, Muse10) hoac "Chuyen" (Daily moment, Muse2 2026-11-16) -> co Trang hien
    # them hop thoai xac nhan cung chu
    if cc.click_text(fb, ["Chuyển ngay", "Switch now", "Switch Now", "Chuyển", "Switch"], "[role=button]"):
        time.sleep(4)
        cc.click_text(fb, ["Chuyển", "Switch", "Chuyển ngay", "Switch now"], "[role=dialog] [role=button]")
        log(f"Facebook: chuyen sang dung voi tu cach Trang {title}")
        time.sleep(10)
    if fb_identity(fb) != key:  # nut tren Trang khong an (Muse2 2026-11-17): chuyen qua menu tai khoan
        log(f"Facebook: van chua dung voi tu cach {title}, chuyen qua menu tai khoan")
        cc.fb_switch_to(fb, title)
    fb_check_identity(fb, key, title)
    return key, title


def check_running(profile: str) -> None:
    """Kiem tra tai khoan (check_accounts.py) dang chay tren profile se chuyen phien Facebook: khong xoa luc do."""
    try:
        c = json.loads((DATA_DIR / f"account_check_{safe(profile)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if c.get("running") and time.time() - float(c.get("started") or 0) < 15 * 60:
        raise WipeError("Kiem tra tai khoan dang chay tren profile nay: doi xong roi chay lai")


def fb_open_library(fb):
    for attempt in range(3):  # Thu vien hay ket o man hinh cho: tai lai
        cc.goto(fb, FB_LIBRARY)
        if wait_for(front(fb, lambda: cc.js(fb, FB_RANGE_BTN)), 40):
            break
        log(f"Thu vien noi dung chua tai xong (lan {attempt + 1}), tai lai")
    else:
        raise WipeError("khong mo duoc Thu vien noi dung")
    if "Từ trước đến nay" in cc.body(fb, 3000) or "Lifetime" in cc.body(fb, 3000):
        time.sleep(3)
        return
    fb.click_at(*cc.js(fb, FB_RANGE_BTN))
    time.sleep(3)
    if not cc.click_text(fb, ["Từ trước đến nay", "Lifetime"], "span, div, label"):
        raise WipeError("khong chon duoc khoang thoi gian 'Tu truoc den nay'")
    time.sleep(2)
    cc.click_text_wait(fb, ["Áp dụng", "Apply"], 10, "[role=button]")
    time.sleep(8)


FB_EMPTY = ("Không có bài viết", "Chưa có bài viết", "No posts", "Không có nội dung")


def fb_rows_ready(fb) -> bool:
    """Danh sach da hien: co dong bai (ngoai o tieu de) hoac thong bao trong. Trang trang / dang tai -> False."""
    return any(not r["header"] for r in cc.js(fb, FB_ROWS)) or any(t in cc.body(fb, 4000) for t in FB_EMPTY)


def fb_pick(fb, keep_today: bool) -> tuple[list[str], int]:
    """Chon toi da 50 bai (cuon danh sach ao); tra (cac bai da chon, so bai giu lai).
    Danh sach chua hien (trang trang) -> WipeError, KHONG coi la het bai."""
    if not wait_for(front(fb, lambda: fb_rows_ready(fb)), 40):
        raise WipeError("Thu vien noi dung khong hien danh sach bai (trang trang?)")
    picked, kept = [], set()
    for _ in range(40):
        for r in cc.js(fb, FB_ROWS):
            if r["header"] or r["checked"] or r["t"] in picked:
                continue
            if keep_today and any(t in r["t"] for t in TODAY):
                kept.add(r["t"])
                continue
            if len(picked) >= 50:
                break
            cc.js(fb, FB_ROW_PT, r["i"])
            time.sleep(1)
            fb.click_at(*cc.js(fb, FB_ROW_PT, r["i"]))
            time.sleep(1.5)
            picked.append(r["t"])
        if len(picked) >= 50 or not cc.js(fb, FB_SCROLL):
            break
        time.sleep(2)
    return picked, len(kept)


def wipe_fanpage(fb, profile: str, page: str, name: str, dry: bool, keep_today: bool) -> dict:
    check_running(profile)
    key, title = fb_act_as_page(fb, page, name)
    deleted, kept, fails = 0, 0, 0
    for rnd in range(200):
        check_running(profile)
        fb_check_identity(fb, key, title)  # truoc MOI luot: dung Trang nay thi moi xoa
        fb_open_library(fb)
        picked, kept = fb_pick(fb, keep_today)
        if not picked:
            break
        for t in picked:
            log(f"  {'(dry-run) ' if dry else ''}chon: {t[:150]}")
        if dry:
            log(f"Facebook {title}: --dry-run, luot dau chon duoc {len(picked)} bai (giu {kept})")
            return {"deleted": 0, "left": {"posts": f">={len(picked)}"}, "kept": kept, "target": title}
        try:
            pt = cc.js(fb, FB_MORE_BTN)
            if not pt:
                raise WipeError("khong thay nut '...' cua Thu vien noi dung")
            fb.click_at(*pt)
            time.sleep(3)
            cc.click_text_wait(fb, ["Xóa bài viết", "Delete posts", "Delete post"], 10, "[role=menuitem], [role=option]")
            time.sleep(3)
            cc.shot(fb, f"wipe_fb_confirm{rnd}")
            now = fb_identity_here(fb)  # ngay truoc khi bam Xac nhan: van la Trang nay?
            if now != key:
                fb.press("Escape")
                raise SystemExit(f"Facebook vua chuyen sang {now!r} truoc khi xac nhan: DUNG, khong xoa")
            cc.click_text_wait(fb, ["Xác nhận", "Confirm"], 10, "[role=dialog] [role=button]")
        except (WipeError, cc.StepError) as e:
            fails += 1
            cc.shot(fb, f"wipe_fb_fail{fails}")
            log(f"Facebook {title}: luot {rnd + 1} chua xoa duoc ({e}), lam lai ({fails}/3)")
            fb.press("Escape")
            if fails >= 3:
                raise
            continue
        fails = 0
        deleted += len(picked)
        log(f"Facebook {title}: luot {rnd + 1} xoa {len(picked)} bai (tong {deleted}, giu {kept})")
        time.sleep(15)
    return {"deleted": deleted, "left": {}, "kept": kept, "target": title}


def wipe_fanpage_back(fb, profile: str, page: str, name: str, dry: bool, keep_today: bool) -> dict:
    """wipe_fanpage roi chuyen ve trang ca nhan: Kiem tra tai khoan / dang Fanpage / thong ke chay tu trang ca nhan."""
    try:
        return wipe_fanpage(fb, profile, page, name, dry, keep_today)
    finally:
        try:
            cc.fb_to_personal(fb, {})
        except (cc.StepError, FoxError) as e:
            log(f"Facebook: chua chuyen ve trang ca nhan ({e})")


# ---------------- TikTok ----------------

def wipe_tiktok(profile: str, account: str, dry: bool) -> dict:
    args = ["tiktok_manage.py", "--profile", profile, "--delete-all", "--expect-account", account.lstrip("@")]
    try:
        p = subprocess.run([sys.executable, *args] + (["--dry-run"] if dry else []), cwd=BASE_DIR,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3 * 3600,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except subprocess.TimeoutExpired:
        raise WipeError("TikTok: qua 3 gio chua xong")
    out = (p.stdout or "") + (p.stderr or "")
    for line in out.strip().splitlines()[-8:]:
        log("  | " + line)
    if p.returncode != 0:
        why = {6: "tai khoan dang nhap khac tai khoan can xoa: khong xoa gi", 3: "profile chua dang nhap TikTok"}
        raise WipeError(why.get(p.returncode) or cc_last(out) or f"tiktok_manage ma {p.returncode}")
    m = re.search(r"TIKTOK_DELETED=(\d+) TIKTOK_LEFT=(\[.*?\])", out)
    posts = re.findall(r"TIKTOK_POSTS=(\[.*?\])", out)
    return {"deleted": int(m.group(1)) if m else 0,
            "left": {"videos": len(json.loads(m.group(2))) if m else (len(json.loads(posts[0])) if posts else 0)},
            "target": "@" + account.lstrip("@")}


def cc_last(out: str) -> str:
    lines = [x for x in out.strip().splitlines() if "LOI" in x or "DUNG" in x]
    return (lines[-1] if lines else "")[-200:]


# ---------------- main ----------------

def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Xoa bai da dang tren Trang FB / kenh YouTube / TikTok cua 1 profile")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--platforms", default=",".join(PLATFORMS), help="fanpage,youtube,tiktok (mac dinh ca 3)")
    ap.add_argument("--fanpage", help="ID / URL Trang (mac dinh: Trang dau tien trong Bang dang bai)")
    ap.add_argument("--youtube", help="handle kenh (mac dinh: Bang dang bai)")
    ap.add_argument("--tiktok", help="tai khoan TikTok (mac dinh: Bang dang bai)")
    ap.add_argument("--keep-today", action="store_true", help="Facebook: giu bai dang hom nay (anh dai dien / bia moi)")
    ap.add_argument("--dry-run", action="store_true", help="chi dem, khong xoa")
    a = ap.parse_args()
    platforms = [p.strip() for p in a.platforms.split(",") if p.strip()]
    if not platforms or any(p not in PLATFORMS for p in platforms):
        ap.error(f"--platforms chi gom {', '.join(PLATFORMS)}")
    entry = mapped(a.profile)
    pages = entry.get("fanpages") or []
    targets = {"fanpage": a.fanpage or (pages[0]["id"] if pages else ""),
               "youtube": a.youtube or entry.get("youtube") or "",
               "tiktok": a.tiktok or entry.get("tiktok") or ""}
    page_name = "" if a.fanpage else (pages[0].get("name", "") if pages else "")
    state = {"running": True, "started": time.time(), "at": time.strftime("%Y-%m-%d %H:%M"), "dry_run": a.dry_run,
             "platforms": platforms, "results": {}}
    write_result(a.profile, state)
    for p in platforms:
        res = {"target": targets[p]}
        if not targets[p]:
            res.update(status="no_target", message="chua co kenh trong Bang dang bai")
        else:
            log(f"== {p}: {targets[p]}")
            try:
                if p == "tiktok":
                    res.update(wipe_tiktok(a.profile, targets[p], a.dry_run))
                elif p == "youtube":
                    res.update(with_tab(a.profile, wipe_youtube, targets[p], a.dry_run))
                else:
                    res.update(with_tab(a.profile, wipe_fanpage_back, a.profile, targets[p], page_name, a.dry_run,
                                        a.keep_today))
                res["status"] = "ok"
            except FoxUnavailable as e:
                res.update(status="fox_unavailable", message=str(e)[:300])
            except (WipeError, cc.StepError, yp.StepError, FoxError) as e:
                res.update(status="error", message=str(e)[:300])
            log(f"== {p}: {res}")
        state["results"][p] = res
        write_result(a.profile, state)
    state.update(running=False, finished=time.time())
    write_result(a.profile, state)
    print("WIPE_RESULT=" + json.dumps(state["results"], ensure_ascii=False), flush=True)
    bad = [p for p, r in state["results"].items() if r.get("status") != "ok"]
    return 0 if not bad else 2 if all(state["results"][p]["status"] == "no_target" for p in bad) else 1


if __name__ == "__main__":
    sys.exit(main())
