# -*- coding: utf-8 -*-
"""
Xoa DUNG 1 video da dang (ban cu bi ban sua thay, video_names.py) tren 1 kenh, KHONG hoan tac duoc.

  python delete_post.py --profile HOLDER --hkey tt:<user> | fb:<page id> | yt:<handle> --name <khoa ten> --ver 1
                        [--dry-run]

HOLDER = profile FoxProfile giu kenh (dang nhap tai khoan / Trang do). Bai can xoa lay tu data\\posted_history.json
(name + ver + key); noi dung da dang (caption / tieu de) lay tu lich su, data\\auto_post_events.jsonl hoac bo dang bai
<video>.post.json trong done\\; link (neu co) tu lich su / su kien / data\\engage_campaigns.json.

Tim bai (khong bao gio xoa khi khong chac):
  - TikTok: ma video tu link, khong co thi video dang trong khoang [luc ghi lich su - 45 phut, + 10 phut] (ma video
    TikTok chua giay dang); mo trang video so 6 tu dau caption. Caption khong khop -> khong xoa. Xoa trong TikTok Studio
    > Bai dang (dong co link toi ma video) > '...' > Xoa; xoa xong liet ke lai, ma video phai mat.
  - YouTube: Studio > Noi dung (Video, Shorts): dong co ma video (tu link) hoac TIEU DE khop dong dau noi dung da dang;
    chon o cua dong do (bo dem "da chon" phai = so bai) > Thao tac khac > Xoa vinh vien.
  - Facebook: dung voi tu cach Trang (kiem tra nhu wipe_posts.py truoc MOI lan xoa), Thu vien noi dung (Tu truoc den
    nay): reel KHONG hien caption o day nen tim dong (khong phai "Tin ...") dang dung gio lich su quy doi sang mui gio
    trinh duyet (som <= 8 / muon <= 3 phut); dong co chu thi chu phai khop caption. So dong khop phai <= so lan dang
    trong lich su, khong thi KHONG xoa (bao "khong chac").
Ket qua: dong DELETE_RESULT=<json> {"status": deleted | not_found | ambiguous | dry_run | error, "found": [...],
"deleted": n, "message"}.
Ma thoat: 0 = da xoa (hoac --dry-run tim thay), 2 = khong tim thay, 9 = khong chac (nhieu bai khop), 1 = loi,
          3 = chua dang nhap, 5 = FoxProfile chua san sang, 6 = sai tai khoan / Trang.
"""

import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

import fanpage_jobs
from fanpage_jobs import DATA_DIR, ROOT_DIR
from fox_common import (EXIT_ERROR, EXIT_FOX_UNAVAILABLE, EXIT_NOT_LOGGED_IN, EXIT_OK, FoxError, FoxSession,
                        FoxUnavailable, close_work_tab, eval_retry, log, open_work_tab, wait_for)

import create_channels as cc
import post_kit
import queue_dirs
import tiktok_manage as tm
import wipe_posts as wp
import youtube_post as yp

EXIT_NOT_FOUND = 2
EXIT_WRONG_ACCOUNT = 6
EXIT_AMBIGUOUS = 9
QUEUE_DIR = queue_dirs.active()  # o chinh / o du phong (queue_dirs.py)
PLATFORM = {"tt": "tiktok", "fb": "fanpage", "yt": "youtube"}
TT_WINDOW = (timedelta(minutes=45), timedelta(minutes=10))
SNIPPET_WORDS = 6
EMOJI_RE = re.compile(r"[\U00010000-\U0010FFFF☀-➿️‍]")


class NotSure(Exception):
    pass


class NotFound(Exception):
    pass


class Wrong(Exception):
    pass


def norm(text: str) -> str:
    """Chu thuong, bo emoji / dau cau / hashtag, gop khoang trang (giu chu co dau)."""
    t = unicodedata.normalize("NFC", EMOJI_RE.sub(" ", text or "")).lower()
    t = re.sub(r"#\S+", " ", t)
    return " ".join(re.findall(r"\w+", t))


def snippet(caption: str, words: int = SNIPPET_WORDS) -> str:
    """6 tu dau cua dong dau co chu (bo hashtag) - de doi chieu voi chu tren trang."""
    for line in (caption or "").splitlines():
        w = norm(line).split()
        if len(w) >= 3:
            return " ".join(w[:words])
    return ""


# ---------- tim bai trong lich su ----------

def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _base(name: str) -> str:
    """Ten file bo tien to thoi gian cua done\\."""
    return re.sub(r"^\d{8}-\d{6}_", "", name or "")


def _kit_caption(profile: str, file: str, platform: str) -> str:
    base = _base(file)
    if not base:
        return ""
    for sub in ("done", "failed", ""):
        folder = QUEUE_DIR / profile / sub if sub else QUEUE_DIR / profile
        if not folder.is_dir():
            continue
        for f in folder.glob("*" + base.replace("[", "[[]")):
            if _base(f.name) != base:
                continue
            kit = post_kit.load_kit(f)
            if kit:
                caps = post_kit.captions(kit)
                return {"tiktok": caps["tiktok"], "fanpage": caps["facebook"],
                        "youtube": caps["youtube_title"] + "\n" + caps["youtube_description"]}[platform]
    return ""


def posts_to_delete(name: str, ver: int, hkey: str) -> list[dict]:
    """Cac lan dang ban `ver` cua video `name` len kenh hkey: [{"at", "url", "file", "caption", "profile"}]."""
    platform = PLATFORM[hkey.split(":", 1)[0]]
    rows = [h for h in _read_json(DATA_DIR / "posted_history.json", [])
            if h.get("name") == name and int(h.get("ver") or 1) == ver and h.get("key") == hkey]
    events = []
    try:
        for line in (DATA_DIR / "auto_post_events.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    camps = _read_json(DATA_DIR / "engage_campaigns.json", {})
    out = []
    for h in rows:
        base = _base(h.get("file") or "")
        ev = [e for e in events if e.get("result") == "done" and e.get("platform") == platform
              and _base(e.get("file") or "") == base and base]
        caption = h.get("caption") or next((e.get("caption") for e in reversed(ev) if e.get("caption")), "") \
            or _kit_caption(h.get("profile") or "", base, platform)
        url = h.get("url") or next((e.get("detail") for e in reversed(ev)
                                    if str(e.get("detail") or "").startswith("http")), "")
        if not url and base:
            acct = hkey.split(":", 1)[1].lower()
            url = next((c.get("url") for c in camps.values() if isinstance(c, dict) and c.get("url")
                        and c.get("platform") == platform and _base(c.get("file") or "") == base
                        and str(c.get("account") or "").lstrip("@").lower() in ("", acct)), "")
        out.append({"at": h.get("at", ""), "url": url or "", "file": base, "caption": caption or "",
                    "profile": h.get("profile", "")})
    return out


# ---------- TikTok ----------

TT_DESC_JS = ("() => { const e = document.querySelector('[data-e2e=\"browse-video-desc\"], [data-e2e=\"video-desc\"]');"
              " return e ? e.innerText : ''; }")
TT_ROW_BY_ID_JS = """(id) => { const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const a = [...document.querySelectorAll('a[href]')].find(a => a.getAttribute('href').includes(id));
  if (!a) return null; let row = a;
  for (let i = 0; i < 12 && row.parentElement; i++) { row = row.parentElement;
    if (row.querySelectorAll('button,[role=button]').length >= 2 && row.getBoundingClientRect().width > 600) break; }
  row.scrollIntoView({block: 'center'});
  const b = [...row.querySelectorAll('button,[role=button]')].filter(vis).slice(-1)[0];
  if (!b) return null; const r = b.getBoundingClientRect();
  return {pt: [r.x + r.width / 2, r.y + r.height / 2], text: (row.innerText || '').replace(/\\s+/g, ' ').slice(0, 80)}; }"""


def tt_desc(fb, user: str, vid: str) -> str:
    fb.navigate(f"https://www.tiktok.com/@{user}/video/{vid}", wait_until="load")
    found = {}
    wait_for(lambda: found.update(t=eval_retry(fb, TT_DESC_JS) or "") or found["t"], 20, 2)
    return found.get("t", "")


def tt_find(fb, user: str, posts: list[dict]) -> list[str]:
    ids = tm.list_posts(fb, user)
    log(f"TikTok @{user}: {len(ids)} video tren kenh")
    chosen = []
    for p in posts:
        m = re.search(r"/video/(\d{15,22})", p["url"])
        if m:
            cands = [m.group(1)] if m.group(1) in ids else []
        else:
            try:
                at = datetime.fromisoformat(p["at"])
            except ValueError:
                cands = []
            else:
                lo, hi = at - TT_WINDOW[0], at + TT_WINDOW[1]
                cands = [i for i in ids if lo <= datetime.fromtimestamp(int(i) >> 32) <= hi]
        snip = snippet(p["caption"])
        ok = []
        for vid in cands:
            if vid in chosen:
                continue
            if snip:
                desc = tt_desc(fb, user, vid)
                same = snip in norm(desc)
                log(f"  video {vid} ({datetime.fromtimestamp(int(vid) >> 32):%d/%m %H:%M}): "
                    f"{'KHOP' if same else 'khac'} caption ({desc[:60]!r})")
                if same:
                    ok.append(vid)
            else:
                ok.append(vid)
        if not snip and len(ok) > 1:
            raise NotSure(f"{len(ok)} video dang quanh {p['at']} ma khong co caption de doi chieu: khong xoa")
        if len(ok) > 1:
            raise NotSure(f"{len(ok)} video cung caption quanh {p['at']}: {ok}")
        chosen += ok
    return chosen


def tt_delete(fb, user: str, vid: str) -> None:
    if tm.studio_open(fb) is None:
        raise RuntimeError("TikTok Studio khong tai xong bang Bai dang")
    row = None
    for _ in range(200):
        row = eval_retry(fb, f"() => ({TT_ROW_BY_ID_JS})({json.dumps(vid)})")
        if row or not eval_retry(fb, f"() => ({tm.SCROLL_STEP_JS})()"):
            break
        time.sleep(1.2)
    if not row:
        raise RuntimeError(f"khong thay dong cua video {vid} trong TikTok Studio")
    log(f"  xoa dong: {row['text']}")
    if not tm.click_delete_menu(fb, [row["pt"]]):
        tm.shot(fb, "delete_one_menu")
        raise RuntimeError("menu '...' cua dong khong co Xoa (video dang xet duyet?)")
    time.sleep(5)
    for _ in range(3):
        if vid not in tm.list_posts(fb, user):
            return
        time.sleep(10)
    raise RuntimeError(f"da bam Xoa nhung video {vid} van con")


def run_tiktok(fb, user: str, posts: list[dict], dry: bool) -> dict:
    fb.navigate("https://www.tiktok.com/tiktokstudio", wait_until="load")
    if not wait_for(lambda: tm.logged_in(fb), 30, 2):
        raise wp.WipeError("chua dang nhap TikTok") from None
    try:
        tm.require_account(fb, user)
    except tm.WrongAccount as e:
        raise Wrong(str(e)) from e
    ids = tt_find(fb, user, posts)
    if not ids:
        raise NotFound("khong thay video nao khop tren TikTok (co the da xoa tay)")
    found = [f"https://www.tiktok.com/@{user}/video/{i}" for i in ids]
    if dry:
        return {"found": found, "deleted": 0}
    for vid in ids:
        tt_delete(fb, user, vid)
        log(f"TikTok @{user}: da xoa video {vid}")
    return {"found": found, "deleted": len(ids)}


# ---------- YouTube ----------

YT_ROWS_JS = """() => [...document.querySelectorAll('ytcp-video-row')].map((r, i) => {
  const a = r.querySelector('a[href*="/video/"]'); const m = a && a.getAttribute('href').match(/\\/video\\/([\\w-]{6,})/);
  const t = r.querySelector('#video-title');
  return {i, id: m ? m[1] : '', title: ((t && t.innerText) || '').trim()}; })"""
YT_ROW_BOX_JS = """(i) => { const r = document.querySelectorAll('ytcp-video-row')[i]; if (!r) return null;
  const c = r.querySelector('ytcp-checkbox-lit, #checkbox, [role=checkbox]'); if (!c) return null;
  c.scrollIntoView({block: 'center'}); const b = c.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }"""
YT_ID_RE = re.compile(r"(?:youtu\.be/|[?&]v=|/shorts/|/video/)([\w-]{11})")


def yt_matches(rows: list[dict], posts: list[dict]) -> list[dict]:
    out = []
    for p in posts:
        m = YT_ID_RE.search(p["url"])
        title = norm(p["caption"].splitlines()[0] if p["caption"] else "")
        hit = [r for r in rows if (m and r["id"] == m.group(1)) or (not m and title and norm(r["title"]) == title)]
        if len(hit) > 1:
            raise NotSure(f"{len(hit)} video YouTube cung tieu de {p['caption'][:60]!r}: khong xoa")
        out += [r for r in hit if r not in out]
    return out


def run_youtube(fb, handle: str, posts: list[dict], dry: bool) -> dict:
    cid = yp.channel_id_of(fb, handle)
    if not yp.switch_channel(fb, handle):
        raise Wrong(f"tai khoan Google cua profile khong quan ly kenh @{handle}")
    found, deleted = [], 0
    for tab, label in wp.YT_TABS[:2]:
        wp.yt_open_tab(fb, cid, tab)
        hit = yt_matches(cc.js(fb, YT_ROWS_JS) or [], posts)
        if not hit:
            continue
        found += [f"https://youtu.be/{r['id']} ({r['title'][:60]})" for r in hit]
        log(f"YouTube @{handle} {label}: khop {[(r['id'], r['title'][:50]) for r in hit]}")
        if dry:
            continue
        for r in hit:
            pt = cc.js(fb, YT_ROW_BOX_JS, r["i"])
            if not pt:
                raise RuntimeError(f"khong thay o chon cua video {r['id']}")
            fb.click_at(*pt)
            time.sleep(1.5)
        count = cc.js(fb, wp.YT_SELECTED)
        if count != len(hit):
            fb.press("Escape")
            raise RuntimeError(f"da chon {count} video, can {len(hit)}: dung, khong xoa")
        cc.click_text_wait(fb, ["Thao tác khác", "More actions"], 15)
        time.sleep(3)
        cc.click_text_wait(fb, wp.YT_DELETE, 15, "tp-yt-paper-item, [role=option], [role=menuitem], yt-formatted-string")
        time.sleep(3)
        pt = cc.js(fb, wp.YT_ACK_BOX)
        if not pt:
            raise RuntimeError("khong thay o xac nhan xoa vinh vien")
        fb.click_at(*pt)
        time.sleep(2)
        cc.click_text_wait(fb, wp.YT_DELETE, 15, "tp-yt-paper-dialog ytcp-button, ytcp-dialog ytcp-button, "
                                                 "tp-yt-paper-dialog button, ytcp-dialog button")
        time.sleep(20)
        wp.yt_open_tab(fb, cid, tab)
        left = [r["id"] for r in cc.js(fb, YT_ROWS_JS) or [] if r["id"] in {h["id"] for h in hit}]
        if left:
            raise RuntimeError(f"da bam Xoa nhung video con: {left}")
        deleted += len(hit)
    if not found:
        raise NotFound("khong thay video khop (ma / tieu de) trong 30 video moi nhat cua Studio (co the da xoa tay)")
    return {"found": found, "deleted": deleted}


# ---------- Facebook ----------
# Thu vien noi dung (kiem tra 2026-11-19, Trang LinkLink cua Muse10): reel hien "Khong co noi dung van ban" (khong co
# caption), moi bai dang kem 1 dong "Tin dang anh" cung gio. Gio dang hien theo mui gio TRINH DUYET ("Hom nay luc
# 19:33" = 08:33 gio may, lich su ghi 08:33) -> tim theo gio dang quy doi mui gio (lech <= FB_EARLY / FB_LATE phut),
# bo dong "Tin ..." (story); dong co chu thi chu phai khop caption.
FB_EARLY, FB_LATE = 8, 3
# wipe_posts.FB_SCROLL khong cuon duoc bang (2026-11-19, chi hien 10 dong): dua o chon cuoi vao khung nhin -> tai them
FB_MORE_ROWS_JS = """() => { const c = [...document.querySelectorAll('[role=checkbox], input[type=checkbox]')]
  .filter(e => e.offsetParent); const l = c[c.length - 1]; if (l) l.scrollIntoView({block: 'end'});
  window.scrollBy(0, 1500); return c.length; }"""
FB_TZ_JS = "() => [new Date().getTimezoneOffset(), Date.now()]"
VI_WEEKDAY = {"thứ hai": 0, "thứ ba": 1, "thứ tư": 2, "thứ năm": 3, "thứ sáu": 4, "thứ bảy": 5, "chủ nhật": 6}
EN_MONTH = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                            "september", "october", "november", "december"])}
FB_TIME_RE = re.compile(
    r"(hôm nay|hôm qua|today|yesterday|thứ hai|thứ ba|thứ tư|thứ năm|thứ sáu|thứ bảy|chủ nhật|"
    r"(\d{1,2}) tháng (\d{1,2})(?:,? (\d{4}))?|([a-z]+) (\d{1,2})(?:, (\d{4}))?)\s+(?:lúc|at)\s+(\d{1,2}):(\d{2})"
    r"\s*(am|pm)?", re.I)


def fb_row_time(text: str, today) -> datetime | None:
    """'... | Hôm qua lúc 22:40 | ...' -> datetime (gio trinh duyet); None neu khong doc duoc."""
    m = FB_TIME_RE.search(unicodedata.normalize("NFC", text.replace("\xa0", " ")))
    if not m:
        return None
    word = m.group(1).lower()
    hour, minute = int(m.group(8)), int(m.group(9))
    ampm = (m.group(10) or "").lower()
    if ampm == "pm" and hour < 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour = 0
    if word in ("hôm nay", "today"):
        day = today
    elif word in ("hôm qua", "yesterday"):
        day = today - timedelta(days=1)
    elif word in VI_WEEKDAY:
        back = (today.weekday() - VI_WEEKDAY[word]) % 7 or 7
        day = today - timedelta(days=back)
    elif m.group(2):
        day = today.replace(day=1).replace(year=int(m.group(4) or today.year), month=int(m.group(3)),
                                           day=int(m.group(2)))
    elif m.group(5) and m.group(5).lower() in EN_MONTH:
        day = today.replace(day=1).replace(year=int(m.group(7) or today.year), month=EN_MONTH[m.group(5).lower()],
                                           day=int(m.group(6)))
    else:
        return None
    if day > today:  # "17 tháng 12" khong ghi nam ma o tuong lai: nam truoc
        day = day.replace(year=day.year - 1)
    return datetime(day.year, day.month, day.day, hour, minute)


def fb_expected(fb, posts: list[dict]):
    """Gio dang cua tung bai theo mui gio trinh duyet + ngay hom nay cua trinh duyet."""
    offset, now_ms = cc.js(fb, FB_TZ_JS)
    shift = timedelta(minutes=-int(offset))
    today = (datetime.fromtimestamp(now_ms / 1000, timezone.utc).replace(tzinfo=None) + shift).date()
    out = []
    for p in posts:
        try:
            at = datetime.fromisoformat(p["at"]).astimezone()  # lich su ghi gio may
        except ValueError:
            continue
        out.append((at.astimezone(timezone.utc).replace(tzinfo=None) + shift, p))
    return out, today


def fb_row_key(t: str) -> str:
    """Khoa dong (khong gom so lieu thay doi theo luot xem): chu dau + nhan thoi gian."""
    parts = [x.strip() for x in t.replace("\xa0", " ").split("|")]
    when = next((x for x in parts if FB_TIME_RE.search(x)), "")
    return f"{parts[0]}|{when}"


def fb_match(t: str, expected, today) -> bool:
    first = t.replace("\xa0", " ").split("|")[0].strip()
    if first.lower().startswith(("tin ", "story")):
        return False
    when = fb_row_time(t, today)
    if not when:
        return False
    for exp, p in expected:
        if exp - timedelta(minutes=FB_EARLY) <= when <= exp + timedelta(minutes=FB_LATE):
            has_text = first and not re.match(r"(không có nội dung|no text)", first, re.I)
            snip = snippet(p["caption"])
            if has_text and snip and snip not in norm(first):
                log(f"  dong gio {when:%d/%m %H:%M} co chu khac caption ({first[:60]!r}) -> bo qua")
                continue
            return True
    return False


def fb_scan(fb, expected, today, pick: set | None = None) -> list[str]:
    """Cuon Thu vien noi dung, tra khoa cac dong khop; pick: bam chon cac dong co khoa trong pick."""
    if not wait_for(wp.front(fb, lambda: wp.fb_rows_ready(fb)), 40):
        raise RuntimeError("Thu vien noi dung khong hien danh sach bai")
    oldest = min(e for e, _ in expected) - timedelta(days=1)
    hits, seen = [], set()
    prev, still = -1, 0
    for _ in range(80):
        past = False
        for r in cc.js(fb, wp.FB_ROWS) or []:
            if r["header"]:
                continue
            key = fb_row_key(r["t"])
            when = fb_row_time(r["t"], today)
            past = past or bool(when and when < oldest)
            if key in seen:
                continue
            seen.add(key)
            if fb_match(r["t"], expected, today):
                hits.append(key)
                if pick is not None and key in pick and not r["checked"]:
                    cc.js(fb, wp.FB_ROW_PT, r["i"])
                    time.sleep(1)
                    fb.click_at(*cc.js(fb, wp.FB_ROW_PT, r["i"]))
                    time.sleep(1.5)
        if past or (pick is not None and len(hits) >= len(pick)):
            break  # da qua ngay dang (danh sach moi nhat truoc)
        n = cc.js(fb, FB_MORE_ROWS_JS)
        time.sleep(4)
        still = still + 1 if n == prev else 0
        if still >= 2:
            break  # het danh sach
        prev = n
    return hits


def page_name(page: str) -> str:
    for entry in (_read_json(DATA_DIR / "post_map.json", {}).get("profiles") or {}).values():
        for p in entry.get("fanpages") or []:
            if str(p.get("id")) == page:
                return p.get("name") or ""
    return ""


def fb_once(fb, profile: str, page: str, posts: list[dict], dry: bool) -> dict:
    wp.check_running(profile)
    try:
        key, title = wp.fb_act_as_page(fb, page, page_name(page))
    except wp.WipeError as e:
        raise Wrong(str(e)) from e
    try:
        wp.fb_open_library(fb)
        expected, today = fb_expected(fb, posts)
        if not expected:
            raise NotSure("lich su khong co gio dang hop le: khong xoa Facebook")
        log(f"Facebook {title}: tim bai dang luc " + ", ".join(f"{e:%d/%m %H:%M}" for e, _ in expected)
            + " (gio trinh duyet)")
        hits = fb_scan(fb, expected, today)
        log(f"Facebook {title}: {len(hits)} bai khop: {hits}")
        if not hits:
            raise NotFound("khong thay bai dang dung gio trong Thu vien noi dung (co the da xoa tay)")
        if len(hits) > len(posts):
            raise NotSure(f"{len(hits)} bai khop gio dang nhung lich su chi co {len(posts)} lan dang: khong xoa")
        if dry:
            return {"found": hits, "deleted": 0}
        wp.fb_check_identity(fb, key, title)
        wp.fb_open_library(fb)
        picked = fb_scan(fb, expected, today, set(hits))
        checked = [r for r in cc.js(fb, wp.FB_ROWS) or [] if r["checked"] and not r["header"]]
        if set(picked) != set(hits) or len(checked) != len(hits):
            raise RuntimeError(f"chon duoc {len(checked)} / {len(hits)} bai: dung, khong xoa")
        pt = cc.js(fb, wp.FB_MORE_BTN)
        if not pt:
            raise RuntimeError("khong thay nut '...' cua Thu vien noi dung")
        fb.click_at(*pt)
        time.sleep(3)
        cc.click_text_wait(fb, ["Xóa bài viết", "Delete posts", "Delete post"], 10, "[role=menuitem], [role=option]")
        time.sleep(3)
        if wp.fb_identity_here(fb) != key:
            fb.press("Escape")
            raise Wrong("Facebook vua chuyen sang tai khoan khac truoc khi xac nhan: DUNG, khong xoa")
        cc.click_text_wait(fb, ["Xác nhận", "Confirm"], 10, "[role=dialog] [role=button]")
        time.sleep(15)
        wp.fb_open_library(fb)
        left = [h for h in fb_scan(fb, expected, today) if h in hits]
        if left:
            raise RuntimeError(f"da bam Xoa nhung con {len(left)} bai: {left}")
        return {"found": hits, "deleted": len(hits)}
    finally:
        try:
            cc.fb_to_personal(fb, {})
        except (cc.StepError, FoxError) as e:
            log(f"Facebook: chua chuyen ve trang ca nhan ({e})")


def run_fanpage(fb, profile: str, page: str, posts: list[dict], dry: bool) -> dict:
    """Nhu wipe_posts.with_tab: tab lam viec bi tien trinh khac dong giua chung thi mo tab moi, lam lai tu dau
    (buoc xoa kiem tra lai bai con khong nen lam lai khong xoa trung)."""
    for i in range(wp.ATTEMPTS):
        try:
            return fb_once(fb, profile, page, posts, dry)
        except FoxError as e:
            if i + 1 >= wp.ATTEMPTS or not any(t in str(e) for t in wp.TAB_LOST):
                raise
            log(f"Mat tab lam viec ({str(e)[:80]}), mo lai (lan {i + 2})")
            time.sleep(5)
            open_work_tab(fb)


# ---------- main ----------

def wait_autopost(profile: str, limit_s: int = 20 * 60) -> None:
    """AutoPost dang dang tren trinh duyet profile nay: doi xong (khong giang co tab)."""
    end = time.time() + limit_s
    while time.time() < end:
        cur = str(_read_json(DATA_DIR / "auto_post_status.json", {}).get("current") or "")
        if not cur:
            return
        log(f"AutoPost dang chay ({cur}), doi...")
        time.sleep(20)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Xoa 1 video ban cu da dang tren 1 kenh (ban sua thay the)")
    ap.add_argument("--profile", required=True, help="profile FoxProfile giu kenh")
    ap.add_argument("--hkey", required=True, help="tt:<user> / fb:<page id> / yt:<handle>")
    ap.add_argument("--name", required=True, help="khoa ten video (video_names.parse)")
    ap.add_argument("--ver", type=int, default=1)
    ap.add_argument("--dry-run", action="store_true", help="chi tim, khong xoa")
    a = ap.parse_args()
    pre, _, acct = a.hkey.partition(":")
    if pre not in PLATFORM or not acct:
        ap.error("--hkey phai dang tt:<user> / fb:<page id> / yt:<handle>")
    posts = posts_to_delete(a.name, a.ver, a.hkey)
    res = {"status": "", "found": [], "deleted": 0, "message": "", "hkey": a.hkey, "name": a.name, "ver": a.ver}
    code = EXIT_OK

    def done(status: str, msg: str = "", c: int = EXIT_OK) -> int:
        res.update(status=status, message=msg[:300])
        log(f"KET QUA: {status} {msg}")
        print("DELETE_RESULT=" + json.dumps(res, ensure_ascii=False), flush=True)
        return c

    if not posts:
        return done("not_found", "lich su khong co lan dang nao cua ban nay tren kenh", EXIT_NOT_FOUND)
    log(f"{a.hkey}: {a.name} v{a.ver}: {len(posts)} lan dang trong lich su: "
        + "; ".join(f"{p['at']} {p['url'] or '-'} caption={snippet(p['caption'])!r}" for p in posts))
    wait_autopost(a.profile)
    busy = DATA_DIR / f"browser_busy_{a.profile}.json"
    if True:  # ca --dry-run: AutoPost khong chen vao trinh duyet luc dang tim
        busy.write_text(json.dumps({"at": time.time(), "by": "delete_post"}), encoding="utf-8")
    try:
        with FoxSession(a.profile, need_upload=False) as fb:
            open_work_tab(fb)
            try:
                if pre == "tt":
                    out = run_tiktok(fb, acct.lstrip("@").lower(), posts, a.dry_run)
                elif pre == "yt":
                    out = run_youtube(fb, acct.lstrip("@"), posts, a.dry_run)
                else:
                    out = run_fanpage(fb, a.profile, acct, posts, a.dry_run)
                res.update(out)
                return done("dry_run" if a.dry_run else "deleted", "", code)
            except NotFound as e:
                return done("not_found", str(e), EXIT_NOT_FOUND)
            except NotSure as e:
                return done("ambiguous", str(e), EXIT_AMBIGUOUS)
            except Wrong as e:
                return done("error", str(e), EXIT_WRONG_ACCOUNT)
            except (RuntimeError, wp.WipeError, cc.StepError, yp.StepError, FoxError) as e:
                try:
                    cc.shot(fb, f"delete_post_{pre}")
                except Exception:
                    pass
                if "dang nhap" in str(e):
                    return done("error", str(e), EXIT_NOT_LOGGED_IN)
                return done("error", f"{type(e).__name__}: {e}", EXIT_ERROR)
            finally:
                try:
                    close_work_tab(fb)
                except FoxError:
                    pass
    except FoxUnavailable as e:
        return done("error", f"FoxProfile chua san sang: {e}", EXIT_FOX_UNAVAILABLE)
    finally:
        busy.unlink(missing_ok=True)


if __name__ == "__main__":
    fanpage_jobs.load_env()
    sys.exit(main())
