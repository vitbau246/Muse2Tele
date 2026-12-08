# -*- coding: utf-8 -*-
"""Tuong tac cheo: profile khac vao like / share / comment bai profile "dau tau" vua dang (lenh /tuongtac cua bot).

Chay tren trinh duyet FoxProfile cua 1 profile, tren 1 tab rieng (dong khi xong). Trong luc lam ghi
data\\browser_busy_<profile>.json de AutoPost khong dang chen vao cung trinh duyet.

  python engage.py find --profile LEADER --platform tiktok  --account HANDLE  --since 2026-11-12T11:40:00
  python engage.py find --profile LEADER --platform fanpage --account PAGE_ID [--known id,id] [--snapshot]
      Tim link bai moi nhat cua kenh: in "ENGAGE_URL: <link>" (+ "ENGAGE_SEEN: id,id" voi Trang Facebook).
      TikTok: ma video chua thoi diem dang -> lay video moi nhat dang tu --since tro ve sau.
      Facebook: muc Reels cua Trang (moi nhat truoc), lay reel dau tien KHONG co trong --known.
      --snapshot: chi in ENGAGE_SEEN (ghi nho reel da co luc chon dau tau), khong tim.
  python engage.py text --profile P --url LINK
      Doc noi dung bai (cho /tuongtac link): in "ENGAGE_TEXT: ...".
  python engage.py act --profile P --platform tiktok|fanpage|youtube --url LINK --actions like,share,comment
                       [--comment-file F] [--no-post] [--watch-max 600]
      Xem het video truoc (toi da --watch-max giay, 0 = khong xem), roi like / comment / share. In "ENGAGE_RESULT: like=ok share=ok comment=fail(...)".
      share: TikTok = Dang lai (Repost), Facebook = Chia se ngay, YouTube = Chia se > Sao chep link.
      --no-post: mo trang, go comment nhung KHONG bam gui / thich / chia se.

Ma thoat: 0 = moi viec OK, 1 = co viec loi, 3 = chua dang nhap, 5 = FoxProfile chua san sang.
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from fanpage_jobs import DATA_DIR, LOG_DIR
from fox_common import (EXIT_ERROR, EXIT_FOX_UNAVAILABLE, EXIT_NOT_LOGGED_IN, EXIT_OK, FoxError, FoxSession,
                        FoxUnavailable, NotLoggedIn, close_work_tab, eval_retry, js_click_text, log, open_work_tab,
                        save_shot, wait_any, wait_for)

EMOJI_RE = re.compile(r"[\U00010000-\U0010FFFF☀-➿️‍]")
TT_ID_RE = re.compile(r"/video/(\d{15,})")
FB_REEL_RE = re.compile(r"/(?:reel|videos)/(\d{6,})")
FB_COMMENT_BOX = r"role=textbox[name=/Bình luận|Viết bình luận|Comment|Write a comment/i] >> visible=true >> nth=-1"
FB_LIKE = '[role=button][aria-label="Thích"], [role=button][aria-label="Like"] >> nth=0'
FB_LIKED = '[role=button][aria-label="Gỡ Thích"], [role=button][aria-label="Remove Like"] >> nth=0'
FB_COMMENT_BTN = '[role=button][aria-label="Bình luận"], [role=button][aria-label="Comment"] >> nth=0'
FB_SHARE_BTN = '[role=button][aria-label^="Chia sẻ"], [role=button][aria-label^="Share"] >> nth=0'
FB_SHARE_NOW = '[role=button][aria-label="Chia sẻ ngay"], [role=button][aria-label="Share now"] >> visible=true >> nth=0'
TT_LIKE = '[data-e2e="like-icon"] >> nth=0'
TT_COMMENT_BOX = '[data-e2e="comment-input"] [contenteditable="true"] >> visible=true >> nth=0'
TT_EDITOR = '[data-e2e="comment-input"] [contenteditable="true"]'  # CSS (cho JS)
YT_LIKE = "like-button-view-model button >> visible=true >> nth=0"
YT_SHARE = 'button[aria-label="Chia sẻ"], button[aria-label="Share"] >> visible=true >> nth=0'
YT_COPY = "yt-copy-link-renderer button, #copy-button button >> visible=true >> nth=0"


def shot_path(profile: str, what: str) -> Path:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w\-]+", "_", profile)
    return LOG_DIR / f"engage_{safe}_{what}_{time.strftime('%Y%m%d-%H%M%S')}.png"


def busy_file(profile: str) -> Path:
    return DATA_DIR / f"browser_busy_{profile}.json"


def platform_of(url: str) -> str:
    host = re.sub(r"^https?://", "", url.lower()).split("/")[0]
    if "tiktok.com" in host:
        return "tiktok"
    if "youtube.com" in host or "youtu.be" in host:
        return "youtube"
    if "facebook.com" in host or "fb.watch" in host or "fb.com" in host:
        return "fanpage"
    return ""


def settle(fb, url: str, seconds: float = 6) -> None:
    fb.navigate(url, wait_until="load")
    time.sleep(seconds)


def pressed(fb, selector_css: str) -> bool:
    return bool(eval_retry(fb, f"() => {{ const e = document.querySelector({json.dumps(selector_css)});"
                               " return !!e && e.getAttribute('aria-pressed') === 'true'; }"))


def plain_text(text: str) -> str:
    """Bo emoji (Facebook ve emoji thanh anh + chu -> innerText lap emoji) va khoang trang thua de so sanh."""
    return " ".join(EMOJI_RE.sub("", text or "").split())


def same_text(typed: str, text: str) -> bool:
    return plain_text(typed) == plain_text(text)


def body_has(fb, text: str) -> bool:
    probe = plain_text(text)[:25]
    return bool(eval_retry(fb, f"() => (document.body ? document.body.innerText : '').replace(/\\s+/g, ' ')"
                               f".includes({json.dumps(probe)})"))


# ---------- tim link bai moi ----------

def tiktok_latest(fb, handle: str, since: datetime) -> str:
    settle(fb, f"https://www.tiktok.com/@{handle.lstrip('@')}", 8)
    hrefs = eval_retry(fb, "() => [...document.querySelectorAll('[data-e2e=\"user-post-item\"] a[href*=\"/video/\"]')]"
                           ".map(a => a.href)") or []
    newest, best = None, ""
    for h in hrefs:
        m = TT_ID_RE.search(h)
        if not m:
            continue
        vid = int(m.group(1))
        at = datetime.fromtimestamp(vid >> 32)  # ma video TikTok: 32 bit cao = giay unix luc dang
        if at >= since and (newest is None or vid > newest):
            newest, best = vid, h.split("?")[0]
    log(f"TikTok @{handle}: {len(hrefs)} video tren trang, moi nhat tu {since:%H:%M}: {best or 'chua co'}")
    return best


def fb_reels(fb, page_id: str) -> list[str]:
    """Ma reel trong muc Reels cua Trang (moi nhat truoc)."""
    settle(fb, f"https://www.facebook.com/{page_id}", 6)
    here = fb.url().split("#")[0]
    if "login" in here or fb.visible('input[name="email"]', 500):
        raise NotLoggedIn("Facebook chua dang nhap")
    url = (here.split("&")[0] + "&sk=reels_tab") if "profile.php" in here else here.split("?")[0].rstrip("/") + "/reels/"
    settle(fb, url, 8)
    hrefs = eval_retry(fb, "() => [...document.querySelectorAll('a[href]')].map(a => a.href)") or []
    out = []
    for h in hrefs:
        m = FB_REEL_RE.search(h)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    log(f"Trang {page_id}: {len(out)} reel ({url})")
    return out


def cmd_find(a) -> int:
    with FoxSession(a.profile, need_upload=False) as fb:
        open_work_tab(fb)
        try:
            if a.platform == "tiktok":
                url = tiktok_latest(fb, a.account, datetime.fromisoformat(a.since))
            elif a.platform == "fanpage":
                reels = fb_reels(fb, a.account)
                print("ENGAGE_SEEN: " + ",".join(reels), flush=True)
                if a.snapshot:
                    return EXIT_OK
                known = set(filter(None, (a.known or "").split(",")))
                new = next((r for r in reels if r not in known), "")
                url = f"https://www.facebook.com/reel/{new}" if new else ""
            else:
                raise SystemExit(f"find khong ho tro {a.platform}")
        finally:
            close_work_tab(fb)
    if not url:
        return EXIT_ERROR
    print(f"ENGAGE_URL: {url}", flush=True)
    return EXIT_OK


def cmd_text(a) -> int:
    platform = platform_of(a.url)
    with FoxSession(a.profile, need_upload=False) as fb:
        open_work_tab(fb)
        try:
            settle(fb, a.url, 8)
            script = {
                "tiktok": "() => (document.querySelector('[data-e2e=\"video-desc\"]') || {}).innerText || ''",
                "youtube": "() => [(document.querySelector('#title h1') || {}).innerText || '',"
                           " (document.querySelector('#description-inline-expander') || {}).innerText || '']"
                           ".join('\\n')",
            }.get(platform, "() => document.title")
            text = " ".join(str(eval_retry(fb, script) or "").split())
        finally:
            close_work_tab(fb)
    print(f"ENGAGE_TEXT: {text[:1500]}", flush=True)
    return EXIT_OK


# ---------- like / share / comment ----------

def tiktok_ready(fb, url: str) -> None:
    settle(fb, url, 8)
    i = wait_any(fb, [TT_LIKE, '[data-e2e="top-login-button"]'], 30)
    if i < 0:
        raise RuntimeError("Khong thay nut Thich tren video")
    logged = eval_retry(fb, "() => !!document.querySelector('[data-e2e=\"profile-icon\"], [data-e2e=\"nav-profile\"]')"
                            " && !document.querySelector('[data-e2e=\"top-login-button\"]')")
    if i == 1 or not logged:
        raise NotLoggedIn("TikTok chua dang nhap")


def tiktok_like(fb, dry: bool) -> str:
    if pressed(fb, '[data-e2e="like-icon"]'):
        return "ok (da thich tu truoc)"
    if dry:
        return "ok (--no-post)"
    fb.click(TT_LIKE)
    return "ok" if wait_for(lambda: pressed(fb, '[data-e2e="like-icon"]'), 10) else "fail(khong thay da thich)"


def tiktok_comment(fb, text: str, dry: bool, shot: Path) -> str:
    if not fb.visible(TT_COMMENT_BOX, 1500):
        fb.click('[data-e2e="comment-icon"] >> nth=0')
    if not fb.wait_visible(TT_COMMENT_BOX, 20):
        save_shot(fb, shot)
        return "fail(khong thay o binh luan)"
    # Lop chu goi y (placeholder) de len o soan thao: click theo selector het gio -> bam chuot vao toa do
    x, y = eval_retry(fb, f"() => {{ const r = document.querySelector({json.dumps(TT_EDITOR)}).getBoundingClientRect();"
                          " return [r.x + 20, r.y + r.height / 2]; }")
    fb.click_at(x, y)
    time.sleep(1)
    # Draft.js (2026-11-12): go tung phim rot dau tieng Viet ("Phim hay qu, ch tp sau"); insertText tran lam vo khung
    # binh luan; fill / paste gia khong cap nhat trang thai (nut gui tat). insertText boc trong compositionstart/end
    # (nhu go bang bo go tieng Viet) thi Draft.js nhan du chu + emoji.
    eval_retry(fb, f"() => {{ const e = document.querySelector({json.dumps(TT_EDITOR)}); e.focus();"
                   " e.dispatchEvent(new CompositionEvent('compositionstart', {bubbles: true, data: ''}));"
                   f" document.execCommand('insertText', false, {json.dumps(text)});"
                   f" e.dispatchEvent(new CompositionEvent('compositionend', {{bubbles: true, data: {json.dumps(text)}}}));"
                   " return 1; }")
    time.sleep(1.5)
    typed = eval_retry(fb, f"() => {{ const c = document.querySelector('[data-e2e=\"comment-input\"]');"
                           " return c.querySelector('.public-DraftEditorPlaceholder-root') ? ''"
                           f" : document.querySelector({json.dumps(TT_EDITOR)}).innerText; }}")
    if not same_text(typed, text):
        save_shot(fb, shot)
        return f"fail(o binh luan ghi sai: {typed[:40]!r})"
    if dry:
        save_shot(fb, shot)
        return "ok (--no-post)"
    fb.click('[data-e2e="comment-post"] >> nth=0')
    if wait_for(lambda: body_has(fb, text), 20):
        return "ok"
    save_shot(fb, shot)
    return "fail(khong thay binh luan da len)"


def tiktok_share(fb, dry: bool) -> str:
    fb.click('[data-e2e="share-icon"] >> nth=0')
    time.sleep(2)
    done = eval_retry(fb, "() => [...document.querySelectorAll('*')].some(e => e.children.length === 0 &&"
                          " /^(Remove repost|Gỡ đăng lại|Xoá bài đăng lại|Xóa bài đăng lại)$/.test(e.textContent.trim()))")
    if done:
        fb.press("Escape")
        return "ok (da dang lai tu truoc)"
    if dry:
        fb.press("Escape")
        return "ok (--no-post)"
    for label in ("Repost", "Đăng lại"):
        if js_click_text(fb, label):
            time.sleep(3)
            fb.press("Escape")
            return "ok"
    fb.press("Escape")
    return "fail(khong thay nut Repost)"


class NoAccess(RuntimeError):
    """Tu cach dang dung (Trang) khong xem duoc bai: bai trong nhom / chi ban be / da xoa. Khong thu lai."""


FB_NO_ACCESS = "text=/không xem được nội dung này|This content isn.t available|nội dung này hiện không/i >> nth=0"


def fb_ready(fb, url: str) -> None:
    settle(fb, url, 8)
    i = wait_any(fb, [FB_LIKE, FB_LIKED, 'input[name="email"]', FB_NO_ACCESS], 30)
    if i == 2 or i < 0 and "login" in fb.url():
        raise NotLoggedIn("Facebook chua dang nhap")
    if i == 3:
        # 2026-11-23: bai "Song Cung AI" (dot E5) chi nick ca nhan xem duoc -> Trang khong tuong tac duoc, bo qua
        raise NoAccess("Trang khong xem duoc bai (bai trong nhom / gioi han nguoi xem / da xoa)")
    if i < 0:
        raise RuntimeError("Khong thay nut Thich tren bai")


def fb_like(fb, dry: bool) -> str:
    if fb.visible(FB_LIKED, 500):
        return "ok (da thich tu truoc)"
    if dry:
        return "ok (--no-post)"
    fb.click(FB_LIKE)
    return "ok" if fb.wait_visible(FB_LIKED, 10) else "fail(khong thay da thich)"


def fb_comment(fb, text: str, dry: bool, shot: Path) -> str:
    if not fb.visible(FB_COMMENT_BOX, 1500):
        fb.click(FB_COMMENT_BTN)
    if not fb.wait_visible(FB_COMMENT_BOX, 20):
        save_shot(fb, shot)
        return "fail(khong thay o binh luan)"
    fb.click(FB_COMMENT_BOX)
    fb.keyboard_type(text)  # type_into (fill) o khung reel: chu bi nhan doi (2026-11-12)
    time.sleep(1)
    typed = fb.text_of(FB_COMMENT_BOX)
    if not same_text(typed, text):
        save_shot(fb, shot)
        return f"fail(o binh luan ghi sai: {typed[:40]!r})"
    if dry:
        save_shot(fb, shot)
        return "ok (--no-post)"
    fb.press("Enter")
    for i in range(10):
        time.sleep(2)
        if not fb.text_of(FB_COMMENT_BOX).strip() and body_has(fb, text):
            return "ok"
        if i == 4 and fb.text_of(FB_COMMENT_BOX).strip():  # Enter chua gui duoc -> bam lai
            fb.press("Enter")
    save_shot(fb, shot)
    return "fail(khong thay binh luan da len)"


class NotAsPage(RuntimeError):
    """Phien Facebook khong (con) dung voi tu cach Trang rieng cua profile: khong tuong tac bang nick ca nhan."""


def fb_keep_page(fb, page: str, name: str, key: str, url: str) -> None:
    """Ngay truoc MOI like / comment / share: phien van dung voi tu cach Trang key. Tien trinh khac (AutoPost dang
    Fanpage, Kiem tra tai khoan...) co the chuyen phien ve nick ca nhan trong luc xem video (toi da 10 phut) -> binh
    luan bang nick ca nhan (dot E5 2026-11-20: 4 binh luan cung 1 nguoi). Lech: chuyen lai + mo lai bai; van lech ->
    NotAsPage."""
    import wipe_posts
    try:
        now = wipe_posts.fb_identity_here(fb)
    except FoxError:
        now = ""
    if now == key:
        return
    log(f"Facebook: phien dang la {now or '?'!r}, khong phai Trang {name or page} ({key}) -> chuyen lai")
    try:
        wipe_posts.fb_act_as_page(fb, page, name)
    except Exception as e:
        raise NotAsPage(f"khong chuyen lai duoc sang Trang {name or page}: {e}") from e
    fb_ready(fb, url)
    if wipe_posts.fb_identity_here(fb) != key:
        raise NotAsPage(f"van khong dung voi tu cach Trang {name or page}")


def fb_share(fb, dry: bool) -> str:
    fb.press("Escape")  # dong khung binh luan (neu dang mo) de bam dung nut Chia se cua bai
    fb.click(FB_SHARE_BTN)
    if not fb.wait_visible(FB_SHARE_NOW, 15):
        fb.press("Escape")
        return "fail(khong thay nut Chia se ngay)"
    if dry:
        fb.press("Escape")
        return "ok (--no-post)"
    fb.click(FB_SHARE_NOW)
    gone = wait_for(lambda: not fb.visible(FB_SHARE_NOW, 300), 20)
    return "ok" if gone else "fail(hop chia se khong dong)"


def yt_ready(fb, url: str) -> None:
    settle(fb, url, 6)
    if wait_any(fb, [YT_LIKE], 30) < 0:
        raise RuntimeError("Khong thay nut Thich tren video")
    if fb.visible('ytd-masthead a[href*="ServiceLogin"]', 500):
        raise NotLoggedIn("YouTube chua dang nhap")


def yt_like(fb, dry: bool) -> str:
    css = "like-button-view-model button"
    if pressed(fb, css):
        return "ok (da thich tu truoc)"
    if dry:
        return "ok (--no-post)"
    fb.click(YT_LIKE)
    return "ok" if wait_for(lambda: pressed(fb, css), 10) else "fail(khong thay da thich)"


def yt_comment(fb, text: str, dry: bool, shot: Path) -> str:
    def box_ready():
        eval_retry(fb, "() => { window.scrollBy(0, 500); return 1; }")
        return fb.visible("#simplebox-placeholder", 1500)
    if not wait_for(box_ready, 30, interval=1):
        save_shot(fb, shot)
        return "fail(khong thay o binh luan, co the video tat binh luan)"
    fb.click("#simplebox-placeholder")
    if not fb.wait_visible("#contenteditable-root", 10):
        save_shot(fb, shot)
        return "fail(o binh luan khong mo, co the tai khoan chua co kenh)"
    fb.click("#contenteditable-root")
    fb.keyboard_type(text)
    time.sleep(1)
    if dry:
        save_shot(fb, shot)
        return "ok (--no-post)"
    fb.click("#submit-button button")
    if wait_for(lambda: body_has(fb, text) and not fb.visible("#submit-button button", 300), 20):
        return "ok"
    save_shot(fb, shot)
    return "fail(khong thay binh luan da len)"


def yt_share(fb, dry: bool) -> str:
    eval_retry(fb, "() => { window.scrollTo(0, 0); return 1; }")
    fb.click(YT_SHARE)
    if not fb.wait_visible(YT_COPY, 15):
        fb.press("Escape")
        return "fail(khong mo duoc hop chia se)"
    if not dry:
        fb.click(YT_COPY)
        time.sleep(1)
    fb.press("Escape")
    return "ok (--no-post)" if dry else "ok"


# Video chinh tren trang: YouTube = trinh phat chinh; TikTok / Facebook = video lon nhat dang hien tren man hinh.
VIDEO_PROBE = """() => {
  const yt = document.querySelector('#movie_player');
  let v = yt && yt.querySelector('video');
  if (!v) {
    let best = 0;
    for (const e of document.querySelectorAll('video')) {
      const r = e.getBoundingClientRect();
      const vis = Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0)) * Math.max(0, r.width);
      if (vis > best) { best = vis; v = e; }
    }
  }
  if (!v) return null;
  const ad = !!(yt && yt.classList.contains('ad-showing'));
  if (ad) {
    const skip = document.querySelector('.ytp-skip-ad-button, .ytp-ad-skip-button, .ytp-ad-skip-button-modern');
    if (skip) skip.click();
  }
  if (v.paused && !v.ended && !ad) {
    v.play().catch(() => { v.muted = true; v.play().catch(() => {}); });
  }
  return {t: v.currentTime || 0, d: isFinite(v.duration) ? v.duration : 0, ended: v.ended, paused: v.paused, ad: ad};
}"""
VIDEO_PAUSE = "() => { const v = document.querySelector('#movie_player video') || document.querySelector('video');" \
              " if (v) v.pause(); return 1; }"


def watch_video(fb, max_s: float) -> str:
    """Xem video tu dau toi het (hoac toi khi video quay vong lai) truoc khi like / comment. Toi da max_s giay xem."""
    if max_s <= 0:
        return "bo qua"
    eval_retry(fb, "() => { const v = document.querySelector('#movie_player video') || document.querySelector('video');"
                   " if (v && v.currentTime > 1 && !v.closest('#movie_player')) v.currentTime = 0; return 1; }")
    started = time.time()
    hard_stop = started + max_s + 180  # chua quang cao YouTube / luc tai cham
    last_t, watched, stalled_since, duration = None, 0.0, time.time(), 0.0
    while time.time() < hard_stop:
        st = eval_retry(fb, VIDEO_PROBE)
        if not st:
            if time.time() - started > 30:
                return "khong thay video"
            time.sleep(2)
            continue
        duration = st["d"] or duration
        if st["ad"]:
            last_t, stalled_since = None, time.time()
            time.sleep(2)
            continue
        t = st["t"]
        if last_t is not None:
            if t > last_t:
                watched += min(t - last_t, 5)  # nhay xa (tua) khong tinh la da xem
                stalled_since = time.time()
            elif t < last_t - 1 and duration and watched >= duration * 0.8:
                break  # TikTok / Reels tu quay lai tu dau: da xem het 1 vong
        last_t = t
        if st["ended"] or duration and t >= duration - 1.0 and watched >= duration * 0.8:
            break
        if watched >= max_s:
            break
        if time.time() - stalled_since > 15:
            if fb.tab is not None:
                fb.tab_select(fb.tab)  # cua so nam duoi bi giam nhip: dua len truoc
            if time.time() - stalled_since > 60:
                eval_retry(fb, VIDEO_PAUSE)
                return f"video dung o {t:.0f}s / {duration:.0f}s, da xem {watched:.0f}s"
        time.sleep(2)
    eval_retry(fb, VIDEO_PAUSE)  # YouTube: dung lai de khong tu chuyen sang video ke tiep
    return f"da xem {watched:.0f}s / {duration:.0f}s"


PLATFORMS = {
    "tiktok": (tiktok_ready, tiktok_like, tiktok_comment, tiktok_share),
    "fanpage": (fb_ready, fb_like, fb_comment, fb_share),
    "youtube": (yt_ready, yt_like, yt_comment, yt_share),
}


def cmd_act(a) -> int:
    actions = [x for x in a.actions.split(",") if x in ("like", "share", "comment")]
    text = ""
    if "comment" in actions:
        text = " ".join(Path(a.comment_file).read_text(encoding="utf-8").split()) if a.comment_file else ""
        if not text:
            actions.remove("comment")
    ready, like, comment, share = PLATFORMS[a.platform]
    results = {}
    busy = busy_file(a.profile)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    busy.write_text(json.dumps({"at": time.time(), "by": "engage"}), encoding="utf-8")
    try:
        with FoxSession(a.profile, need_upload=False) as fb:
            open_work_tab(fb)
            try:
                if a.platform == "fanpage":
                    # Phai dung voi tu cach Trang rieng cua profile: khong thi like / comment bang nick ca nhan (moi
                    # profile dang nhap cung 1 nick admin -> 1 nguoi binh luan nhieu lan, 2026-11-20)
                    if not a.as_page:
                        raise RuntimeError("Facebook: profile khong co Trang rieng (--as-page), khong tuong tac")
                    import wipe_posts
                    key, title = wipe_posts.fb_act_as_page(fb, a.as_page, a.as_page_name)
                    log(f"Facebook: dung voi tu cach Trang {title} ({key})")
                    page_key = key
                try:
                    ready(fb, a.url)
                except NoAccess as e:
                    log(f"BO QUA: {e}")
                    results = {x: "skip(Trang_khong_xem_duoc_bai)" for x in actions}
                    print("ENGAGE_RESULT: " + " ".join(f"{k}={v}" for k, v in results.items()), flush=True)
                    return EXIT_ERROR
                page = fb.url()
                log(f"xem video: {watch_video(fb, a.watch_max)}")
                if fb.url() != page:  # trang tu chuyen sang video khac luc xem: quay lai bai
                    log(f"trang da chuyen sang {fb.url()} -> mo lai bai")
                    ready(fb, a.url)
                for act in [x for x in ("like", "comment", "share") if x in actions]:  # share mo hop thoai: de cuoi
                    if a.platform == "fanpage":
                        try:
                            fb_keep_page(fb, a.as_page, a.as_page_name, page_key, a.url)
                        except NotAsPage as e:
                            log(f"DUNG: {e}")
                            for rest in [x for x in ("like", "comment", "share") if x in actions and x not in results]:
                                results[rest] = "fail(khong_dung_tu_cach_Trang)"
                            break
                    try:
                        if act == "like":
                            results[act] = like(fb, a.no_post)
                        elif act == "comment":
                            results[act] = comment(fb, text, a.no_post, shot_path(a.profile, "comment"))
                        else:
                            results[act] = share(fb, a.no_post)
                    except FoxError as e:
                        if e.status in (0, 401):
                            raise
                        results[act] = f"fail({e.detail[:80]})"
                    log(f"{act}: {results[act]}")
                    time.sleep(2)
            except (NotLoggedIn, FoxUnavailable):
                raise
            except Exception:
                save_shot(fb, shot_path(a.profile, "error"))
                raise
            finally:
                close_work_tab(fb)
    finally:
        busy.unlink(missing_ok=True)
    print("ENGAGE_RESULT: " + " ".join(f"{k}={v.replace(' ', '_')}" for k, v in results.items()), flush=True)
    return EXIT_OK if all(v.startswith("ok") for v in results.values()) else EXIT_ERROR


def main() -> None:
    ap = argparse.ArgumentParser(description="Like / share / comment cheo giua cac profile FoxProfile")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("--profile", required=True)
    f.add_argument("--platform", required=True, choices=("tiktok", "fanpage"))
    f.add_argument("--account", required=True, help="TikTok handle / Page ID Facebook")
    f.add_argument("--since", default="1970-01-01T00:00:00")
    f.add_argument("--known", default="", help="Ma reel da biet (Facebook), cach nhau dau phay")
    f.add_argument("--snapshot", action="store_true")
    t = sub.add_parser("text")
    t.add_argument("--profile", required=True)
    t.add_argument("--url", required=True)
    c = sub.add_parser("act")
    c.add_argument("--profile", required=True)
    c.add_argument("--platform", required=True, choices=tuple(PLATFORMS))
    c.add_argument("--url", required=True)
    c.add_argument("--actions", default="like,share,comment")
    c.add_argument("--comment-file", default="")
    c.add_argument("--as-page", default="", help="Facebook: ID Trang rieng cua profile (like / comment voi tu cach Trang)")
    c.add_argument("--as-page-name", default="")
    c.add_argument("--no-post", action="store_true")
    c.add_argument("--watch-max", type=float, default=600,
                   help="Xem video toi da bay nhieu giay truoc khi tuong tac (0 = khong xem)")
    a = ap.parse_args()
    try:
        code = {"find": cmd_find, "text": cmd_text, "act": cmd_act}[a.cmd](a)
    except NotLoggedIn as e:
        log(f"LOI: {e}")
        code = EXIT_NOT_LOGGED_IN
    except FoxUnavailable as e:
        log(f"LOI: FoxProfile chua san sang: {e}")
        code = EXIT_FOX_UNAVAILABLE
    except Exception as e:
        log(f"LOI: {type(e).__name__}: {e}")
        code = EXIT_ERROR
    sys.exit(code)


if __name__ == "__main__":
    main()
