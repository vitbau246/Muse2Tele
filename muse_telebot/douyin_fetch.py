# -*- coding: utf-8 -*-
"""
Tai Douyin KHONG watermark (video, bai anh 图文 + nhac nen) cho media_fetch.py. Thu nghiem tren may nay 2026-11-27:
yt-dlp 2026.08.19 (va master 2026.11.23) loi 403 "Fresh cookies" / "ArgusSecurityPlugin Uifid Not Found" ke ca co
cookie ttwid -> khong dung yt-dlp lam cach chinh nua.

Thu tu (cach sau chi chay khi cach truoc loi; bai da xoa / rieng tu thi dung ngay, khong thu tiep):
1. Trang chia se iesdouyin (requests, khong dang nhap, khong ky): https://www.iesdouyin.com/share/video/<id>/ voi UA
   iPhone -> window._ROUTER_DATA.loaderData[...].videoInfoRes.item_list[0]. Lan goi dau (chua co cookie ttwid) tra
   trang rong + dat ttwid, lan sau trong cung Session moi co du lieu.
   - Video: aweme.snssdk.com/aweme/v1/play/?video_id=<play_addr.uri>&ratio=default&line=0 -> 302 file GOC khong
     watermark (vd 1080x1920 h264 ~8 Mbps; co bai la HEVC -> media_fetch.to_mp4 chuyen H.264). ratio=1080p/4k bi tut ve
     576p: khong dung. ratio=720p lam du phong. (play_addr.url_list = "playwm" = CO watermark + end-card.)
   - Bai anh: images[i].url_list[-1] (anh sach; download_url_list la ban co watermark); nhac nen = video.play_addr.uri.
2. SnapVidBox (snapvidbox.com, POST /api/resolve {"url"}): ban "video-hd" (transcode, kem nét hon cach 1), "audio" mp3
   (co ca nhac cua bai video), "photo-N".
3. SnapVideoTools (snapvideotools.com, POST /api/snap {"text": url}) -> data.mediaUrls (file goc).
4. yt-dlp + cookie profile Download (phong khi ban yt-dlp moi sua Douyin -- PR yt-dlp#17826).
5. Trinh duyet profile FoxProfile "Download": mo trang douyin.com/video/<id>, trang tu goi /aweme/v1/web/aweme/detail/
   (da ky); doc lai dung URL do -> bit_rate (nét nhat) + music.play_url. Xong TAT profile.
"""

import json
import re
import time
from pathlib import Path

import requests

import media_fetch as mf

IPHONE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
             "Version/17.0 Mobile/15E148 Safari/604.1")
ID_RE = re.compile(r"(?:/(?:video|note|slides)/|[?&](?:modal_id|aweme_id|item_ids|vid)=)(\d{15,20})")
ROUTER_RE = re.compile(r"window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*</script>", re.S)
PLAY_URL = "https://aweme.snssdk.com/aweme/v1/play/?video_id={uri}&ratio={ratio}&line=0"
GONE = {"status_deleted": "bài đã bị xoá", "status_self_see": "bài để riêng tư", "status_reviewing": "bài đang duyệt",
        "status_audit_fail": "bài bị gỡ (không qua kiểm duyệt)", "status_friend_see": "bài chỉ bạn bè xem"}
SNAP_HEADERS = {"User-Agent": mf.UA, "Accept": "application/json"}


class Gone(mf.FetchError):
    """Bai khong con / rieng tu: khong thu cach khac."""


def aweme_id(url, session=None):
    """Ma bai Douyin tu link (ca link rut gon v.douyin.com). Link trang ca nhan / live -> FetchError."""
    m = ID_RE.search(url)
    if m:
        return m.group(1)
    s = session or requests.Session()
    s.headers.setdefault("User-Agent", IPHONE_UA)
    try:
        loc = url
        for _ in range(4):  # v.douyin.com -> 302 iesdouyin.com/share/{video|note|slides|user}/<id>/
            r = s.get(loc, allow_redirects=False, timeout=15)
            nxt = r.headers.get("Location", "")
            if not nxt:
                break
            m = ID_RE.search(nxt)
            if m:
                return m.group(1)
            loc = requests.compat.urljoin(loc, nxt)
    except requests.RequestException as e:
        raise mf.FetchError(f"không mở được link rút gọn Douyin ({type(e).__name__})") from e
    raise mf.FetchError("link Douyin không phải 1 video / bài ảnh (link trang cá nhân hoặc live?)")


# ---------- 1. trang chia se iesdouyin ----------

def share_item(aid, session=None, tries=3):
    """item_list[0] cua trang chia se. Bai xoa / rieng tu -> Gone."""
    s = session or requests.Session()
    s.headers["User-Agent"] = IPHONE_UA
    for _ in range(tries):  # lan dau chua co ttwid: trang rong (va dat ttwid)
        try:
            html = s.get(f"https://www.iesdouyin.com/share/video/{aid}/", timeout=20).text
        except requests.RequestException as e:
            raise mf.FetchError(f"trang chia sẻ Douyin lỗi mạng ({type(e).__name__})") from e
        m = ROUTER_RE.search(html)
        try:
            pages = json.loads(m.group(1))["loaderData"].values() if m else []
        except ValueError:
            pages = []
        page = next((v for v in pages if isinstance(v, dict) and "videoInfoRes" in v), None)
        if page:
            res = page["videoInfoRes"] or {}
            if res.get("item_list"):
                return res["item_list"][0]
            reason = ((res.get("filter_list") or [{}])[0] or {}).get("filter_reason") or ""
            if reason:
                raise Gone(GONE.get(reason, f"bài không xem được ({reason})"))
        time.sleep(1)
    raise mf.FetchError("trang chia sẻ Douyin không trả dữ liệu")


def item_meta(it, aid):
    v = it.get("video") or {}
    dur = v.get("duration") or 0
    return {"id": aid, "title": (it.get("desc") or "").strip(), "description": it.get("desc") or "",
            "uploader": (it.get("author") or {}).get("nickname") or "",
            "duration": dur / 1000 if dur > 1000 else dur, "width": v.get("width") or 0,
            "height": v.get("height") or 0, "extractor": "Douyin"}


def via_share(aid, folder, kind, log=mf.log_none):
    s = requests.Session()
    it = share_item(aid, s)
    meta = item_meta(it, aid)
    v = it.get("video") or {}
    uri = (v.get("play_addr") or {}).get("uri") or ""
    folder = Path(folder)
    files = []
    if it.get("images"):  # bai anh (aweme_type 2): anh sach + nhac nen
        if kind != "mp3":
            for i, im in enumerate(it["images"][:mf.MAX_IMAGES], 1):
                urls = im.get("url_list") or []
                if urls:
                    ext = ".webp" if ".webp" in urls[-1].split("?")[0] else ".jpg"
                    files.append(mf.http_download(urls[-1], folder / f"img_{i:02d}{ext}", headers={"User-Agent": IPHONE_UA}))
        if uri.startswith("http"):
            try:
                files.append(mf.http_download(uri, folder / "goc_nhac.mp3"))
            except mf.FetchError as e:
                log(f"Khong tai duoc nhac nen: {e}")
        if not files:
            raise mf.FetchError("bài ảnh Douyin không có ảnh")
        return files, meta
    if not uri:
        raise mf.FetchError("trang chia sẻ không có mã video")
    last = None
    for ratio in ("default", "720p"):
        try:
            return [mf.http_download(PLAY_URL.format(uri=uri, ratio=ratio), folder / "goc.mp4")], meta
        except mf.FetchError as e:
            last = e
            log(f"Douyin play ratio={ratio} loi: {e}")
    raise last


# ---------- 2, 3. dich vu ngoai ----------

def via_snapvidbox(url, folder, kind, log=mf.log_none):
    try:
        r = requests.post("https://snapvidbox.com/api/resolve", json={"url": url}, timeout=90,
                          headers={**SNAP_HEADERS, "Origin": "https://snapvidbox.com",
                                   "Referer": "https://snapvidbox.com/"})
        d = r.json()
    except (requests.RequestException, ValueError) as e:
        raise mf.FetchError(f"SnapVidBox lỗi ({type(e).__name__})") from e
    if not d.get("ok"):
        raise mf.FetchError(f"SnapVidBox: {str(d.get('error') or d)[:150]}")
    res = d.get("result") or {}
    vs = {x.get("id"): x.get("url") for x in res.get("variants") or [] if x.get("url")}
    meta = {"title": res.get("title") or "", "description": res.get("title") or "", "extractor": "SnapVidBox"}
    folder = Path(folder)
    photos = [u for k, u in sorted(vs.items()) if str(k).startswith("photo-")]
    files = []
    if kind == "mp3" and vs.get("audio"):
        return [mf.http_download(vs["audio"], folder / "goc_nhac.mp3")], meta
    if photos:
        for i, u in enumerate(photos[:mf.MAX_IMAGES], 1):
            files.append(mf.http_download(u, folder / f"img_{i:02d}.jpg"))
        if vs.get("audio"):
            files.append(mf.http_download(vs["audio"], folder / "goc_nhac.mp3"))
        return files, meta
    video = vs.get("video-hd") or vs.get("video-720") or vs.get("video-576")
    if not video:
        raise mf.FetchError("SnapVidBox không có link video")
    return [mf.http_download(video, folder / "goc.mp4")], meta


def via_snapvideotools(url, folder, kind, log=mf.log_none):
    try:
        r = requests.post("https://snapvideotools.com/api/snap", json={"text": url}, timeout=90,
                          headers={**SNAP_HEADERS, "Origin": "https://snapvideotools.com",
                                   "Referer": "https://snapvideotools.com/"})
        d = r.json()
    except (requests.RequestException, ValueError) as e:
        raise mf.FetchError(f"SnapVideoTools lỗi ({type(e).__name__})") from e
    data = d.get("data") if isinstance(d, dict) else None
    items = (data or {}).get("mediaUrls") or [] if isinstance(data, dict) else []
    if not items:
        raise mf.FetchError(f"SnapVideoTools: {str(d.get('msg') or d.get('message') or d)[:150]}")
    folder = Path(folder)
    urls = []
    for x in items:
        u = x if isinstance(x, str) else (x.get("url") or x.get("src") or "")
        t = "" if isinstance(x, str) else str(x.get("type") or "")
        if u:
            urls.append((u, t))
    vids = [u for u, t in urls if "video" in t or (not t and ".mp4" in u)] or \
           [u for u, t in urls if not t and not re.search(r"\.(jpe?g|png|webp)", u)]
    imgs = [u for u, t in urls if "image" in t or "photo" in t or re.search(r"\.(jpe?g|png|webp)", u)]
    meta = {"title": (data or {}).get("title") or "", "extractor": "SnapVideoTools"}
    if imgs and not vids:
        return [mf.http_download(u, folder / f"img_{i:02d}.jpg") for i, u in enumerate(imgs[:mf.MAX_IMAGES], 1)], meta
    if not vids:
        raise mf.FetchError("SnapVideoTools không có link video")
    return [mf.http_download(vids[0], folder / "goc.mp4")], meta


# ---------- 5. trinh duyet profile Download ----------

DETAIL_JS = """async () => {
  const want = "%ID%";
  for (let i = 0; i < 40; i++) {
    const hit = performance.getEntriesByType('resource').map(x => x.name)
      .filter(n => n.includes('/aweme/v1/web/aweme/detail/') && n.includes(want));
    if (hit.length) {
      try { const r = await fetch(hit[hit.length - 1], {credentials: 'include'}); return await r.text(); }
      catch (e) { return 'ERR ' + e; }
    }
    await new Promise(r => setTimeout(r, 500));
  }
  return '';
}"""


def best_play(detail):
    """URL video nét nhat (uu tien h264) tu aweme/detail cua web."""
    v = (detail.get("aweme_detail") or {}).get("video") or {}
    rates = sorted(v.get("bit_rate") or [], key=lambda b: (
        ((b.get("play_addr") or {}).get("height") or 0), not b.get("is_h265"), b.get("bit_rate") or 0), reverse=True)
    for b in rates:
        urls = (b.get("play_addr") or {}).get("url_list") or []
        if urls:
            return urls[0]
    urls = (v.get("play_addr") or {}).get("url_list") or []
    return urls[0] if urls else ""


def via_browser(aid, folder, kind, log=mf.log_none):
    with mf.DownloadBrowser(log) as fb:
        try:
            fb.navigate(f"https://www.douyin.com/video/{aid}", wait_until="domcontentloaded")
        except Exception as e:
            log(f"Mo trang Douyin: {e}")
        raw = ""
        for _ in range(2):  # moi lan evaluate < 60 giay (gioi han REST FoxProfile)
            try:
                raw = fb.evaluate(DETAIL_JS.replace("%ID%", aid)) or ""
            except Exception as e:
                raw = f"ERR {e}"
            if raw and not raw.startswith("ERR"):
                break
    if not raw or raw.startswith("ERR"):
        raise mf.FetchError(f"trình duyệt không lấy được dữ liệu video ({raw[:120] or 'trang không gọi API'})")
    try:
        detail = json.loads(raw)
    except ValueError as e:
        raise mf.FetchError("dữ liệu video từ trình duyệt hỏng") from e
    aw = detail.get("aweme_detail") or {}
    if not aw:
        raise mf.FetchError(f"Douyin trả về: {str(detail.get('status_msg') or detail)[:120]}")
    meta = item_meta(aw, aid)
    folder = Path(folder)
    music = (((aw.get("music") or {}).get("play_url") or {}).get("url_list") or [""])[0]
    if aw.get("images"):
        files = []
        for i, im in enumerate(aw["images"][:mf.MAX_IMAGES], 1):
            urls = im.get("url_list") or []
            if urls:
                files.append(mf.http_download(urls[-1], folder / f"img_{i:02d}.jpg"))
        if music:
            files.append(mf.http_download(music, folder / "goc_nhac.mp3"))
        return files, meta
    if kind == "mp3" and music:
        return [mf.http_download(music, folder / "goc_nhac.mp3")], meta
    url = best_play(detail)
    if not url:
        raise mf.FetchError("dữ liệu từ trình duyệt không có link video")
    return [mf.http_download(url, folder / "goc.mp4", headers={"Referer": "https://www.douyin.com/"})], meta


# ---------- danh sach video cua 1 trang ca nhan (2026-12-03) ----------
# Muse gui [[tai: <link trang ca nhan Douyin>]] -> bot mo trang douyin.com/user/<sec_uid> trong profile Download (tab
# rieng), cuon de trang tu tai them roi DOC CAC THE VIDEO DANG HIEN (nhu nguoi xem). Khong goi thang API
# /aweme/v1/web/aweme/post/: Douyin chan ("ArgusSecurityPlugin Uifid Not Found") va khong vuot co che do.
# Profile Download chua dang nhap Douyin -> trang chi hien ~20 video dau ("登录后查看更多作品"): bao lai cho Muse.

USER_RE = re.compile(r"/(?:share/)?user/(MS4wLj[A-Za-z0-9_\-]{20,})")
LIST_MAX = 200
LIST_ROUNDS = 25          # so lan cuon toi da
LIST_STABLE = 3           # so lan cuon lien tiep khong them video -> coi la het
LIST_WAIT = 2.5           # giay cho trang tai them sau moi lan cuon
LOGIN_WALL = "登录后查看更多"

CARDS_JS = """() => {
  const box = document.querySelector('[data-e2e="user-post-list"]');
  if (!box) return {ready: false, title: document.title};
  const items = [...box.querySelectorAll('a[href*="/video/"], a[href*="/note/"]')].map(a => {
    const img = a.querySelector('img');
    return {href: a.getAttribute('href') || '', text: a.innerText || '', alt: img ? (img.alt || '') : ''};
  });
  const last = box.querySelectorAll('a[href*="/video/"], a[href*="/note/"]');
  if (last.length) last[last.length - 1].scrollIntoView({block: 'end'});
  window.scrollTo(0, document.body.scrollHeight);
  const head = document.querySelector('[data-e2e="user-info"]');
  return {ready: true, title: document.title, items: items, tail: box.innerText.slice(-300),
          info: head ? head.innerText.slice(0, 400) : ''};
}"""


def user_sec_uid(url, session=None):
    """sec_uid neu link la trang ca nhan Douyin (ca link rut gon v.douyin.com tro toi /share/user/). Khong -> None."""
    m = USER_RE.search(url)
    if m:
        return m.group(1)
    if ID_RE.search(url) or "douyin.com" not in url:
        return None
    s = session or requests.Session()
    s.headers.setdefault("User-Agent", IPHONE_UA)
    loc = url
    try:
        for _ in range(4):
            r = s.get(loc, allow_redirects=False, timeout=15)
            nxt = r.headers.get("Location", "")
            if not nxt:
                return None
            m = USER_RE.search(nxt)
            if m:
                return m.group(1)
            if ID_RE.search(nxt):
                return None
            loc = requests.compat.urljoin(loc, nxt)
    except requests.RequestException:
        return None
    return None


def parse_card(card, author=""):
    """1 the video tren trang ca nhan -> {id, type, url, pinned, likes, desc}. Khong phai bai -> None."""
    m = re.search(r"/(video|note)/(\d{15,20})", card.get("href") or "")
    if not m:
        return None
    kind, aid = m.groups()
    lines = [x.strip() for x in (card.get("text") or "").split("\n") if x.strip()]
    pinned = "置顶" in lines
    likes = next((x for x in lines if re.fullmatch(r"[\d.]+[万wW亿]?", x)), "")
    desc = (card.get("alt") or "").strip()
    if author and desc.startswith(author):
        desc = desc[len(author):].lstrip("：: ")
    if not desc:
        desc = next((x for x in reversed(lines) if x not in ("置顶",) and x != likes), "")
    return {"id": aid, "type": "ảnh" if kind == "note" else "video", "url": f"https://www.douyin.com/{kind}/{aid}",
            "pinned": pinned, "likes": likes, "desc": " ".join(desc.split())}


def author_of(title):
    """'骆米团的抖音 - 抖音' -> '骆米团'."""
    t = (title or "").split(" - ")[0]
    return t[:-3] if t.endswith("的抖音") else t


def list_user(url, log=mf.log_none, max_items=LIST_MAX, sleep=time.sleep):
    """Danh sach bai cua 1 trang ca nhan Douyin (doc tren trinh duyet profile Download). Tra ve
    {"sec_uid", "url", "author", "info", "items": [...], "login_wall": bool}. Loi -> FetchError."""
    sec = user_sec_uid(url)
    if not sec:
        raise mf.FetchError("link không phải trang cá nhân Douyin")
    page = f"https://www.douyin.com/user/{sec}"
    found, order, stable, last = {}, [], 0, {}
    with mf.DownloadBrowser(log) as fb:
        try:
            fb.navigate(page, wait_until="domcontentloaded")
        except Exception as e:
            log(f"Mo trang ca nhan Douyin: {e}")
        for _ in range(LIST_ROUNDS):
            sleep(LIST_WAIT)
            try:
                last = fb.evaluate(CARDS_JS) or {}
            except Exception as e:
                log(f"Doc trang ca nhan Douyin: {e}")
                continue
            if not last.get("ready"):
                continue
            author = author_of(last.get("title"))
            before = len(order)
            for card in last.get("items") or []:
                it = parse_card(card, author)
                if it and it["id"] not in found:
                    found[it["id"]] = it
                    order.append(it["id"])
            stable = stable + 1 if len(order) == before else 0
            if len(order) >= max_items or LOGIN_WALL in (last.get("tail") or "") or stable >= LIST_STABLE:
                break
    if not last.get("ready"):
        raise mf.FetchError(f"trang cá nhân Douyin không hiện danh sách video ({(last.get('title') or 'trang trống')[:80]})")
    if not order:
        raise mf.FetchError("trang cá nhân Douyin không có video nào (hoặc tài khoản để riêng tư)")
    return {"sec_uid": sec, "url": page, "author": author_of(last.get("title")),
            "info": " ".join((last.get("info") or "").split())[:300],
            "items": [found[i] for i in order[:max_items]], "login_wall": LOGIN_WALL in (last.get("tail") or "")}


def format_list(res, limit=None):
    """Danh sach -> chu (moi bai 1 dong: so, link, luot thich, ghim, mo ta)."""
    rows = []
    for n, it in enumerate(res["items"][:limit] if limit else res["items"], 1):
        flags = " ".join(x for x in (f"❤{it['likes']}" if it["likes"] else "", "[ghim]" if it["pinned"] else "",
                                     "[bài ảnh]" if it["type"] == "ảnh" else "") if x)
        rows.append(f"{n}. {it['url']}" + (f" — {flags}" if flags else "") + (f" — {it['desc'][:120]}" if it["desc"] else ""))
    return "\n".join(rows)


# ---------- diem vao ----------

def fetch(url, folder, kind, log=mf.log_none):
    """Tra ve (files, meta, method). Loi het moi cach -> FetchError (gom ly do)."""
    errors = []
    try:
        aid = aweme_id(url)
    except mf.FetchError as e:
        aid, first = None, e
        errors.append(str(e))
    share_url = f"https://www.douyin.com/video/{aid}" if aid else url
    steps = []
    if aid:
        steps.append(("trang chia sẻ", lambda: via_share(aid, folder, kind, log)))
    steps += [("SnapVidBox", lambda: via_snapvidbox(url, folder, kind, log)),
              ("SnapVideoTools", lambda: via_snapvideotools(url, folder, kind, log))]
    if aid:
        steps += [("yt-dlp", lambda: mf.ytdlp_fetch(share_url, folder, kind, mf.cookie_file(log=log), log, False)),
                  ("trình duyệt Download", lambda: via_browser(aid, folder, kind, log))]
    elif errors and "trang cá nhân" in errors[0]:
        raise first
    for name, step in steps:
        try:
            files, meta = step()
            log(f"Douyin {aid or url}: tai bang {name}")
            return files, meta, f"Douyin/{name}"
        except Gone as e:
            raise mf.FetchError(f"Douyin: {e}") from e
        except mf.FetchError as e:
            errors.append(f"{name}: {e}")
            log(f"Douyin {aid or url}: {name} loi: {e}")
        except Exception as e:  # dich vu ngoai doi dinh dang...
            errors.append(f"{name}: {type(e).__name__}: {e}")
            log(f"Douyin {aid or url}: {name} loi: {type(e).__name__}: {e}")
        for p in Path(folder).glob("*"):  # bo file do cua cach truoc
            if p.is_file() and p.name != "info.json":
                p.unlink(missing_ok=True)
    raise mf.FetchError("; ".join(errors)[:600])
