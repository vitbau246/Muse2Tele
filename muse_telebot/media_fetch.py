# -*- coding: utf-8 -*-
"""
Tai video / mp3 / anh tu link mang xa hoi ngay tren may nay (2026-11-27). Muse khong tai duoc (bi chan dang nhap,
Douyin can cookie, SnapVidBox loi...) thi viet trong tin:  [[tai: <link> | video]]  (hoac mp3 / anh)
-> bot (muse_telebot.py) tai bang module nay roi dinh kem file vao DUNG chat cua Muse da yeu cau (khong qua Telegram).

Cach tai, thu lan luot (cach sau chi chay khi cach truoc loi):
- Douyin (douyin_fetch.py): xem docstring o do (trang chia se khong can cookie -> yt-dlp + cookie -> trinh duyet).
  Luon BO WATERMARK.
- Nen tang khac: yt-dlp (YouTube giai JS bang node, nhu Videos/download_url.py cua chu); loi can dang nhap / cookie
  -> thu lai voi cookie cua profile FoxProfile "Download"; bi chan 429 -> nghi ngau nhien roi thu lai.
- Anh (bai anh Instagram / X / Threads / Pinterest / Xiaohongshu...): gallery-dl neu may co, khong thi yt-dlp.

Profile "Download" (FoxProfile cong 8090, rieng cho viec tai): chi MO khi can trinh duyet, xong la TAT; cookie xuat
tu profile luc no dang tat (FoxProfile chi cho xuat cookie khi profile tat) va luu dem COOKIE_MAX_AGE.

Ket qua trong folder: video.mp4 (H.264 + AAC: Muse / Facebook doc duoc), audio.mp3, anh_01.jpg..., phu de *.srt
(neu nen tang co) + info.json (tieu de, tac gia, mo ta, thoi luong, link goc, cach tai).
"""

import json
import os
import random
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
DOWNLOAD_PROFILE = os.environ.get("MEDIA_FETCH_PROFILE", "Download")
COOKIE_FILE = HERE / "tai_cookies.txt"   # cookie Netscape xuat tu profile Download (khong dua vao git)
COOKIE_MAX_AGE = 6 * 3600
COOKIE_EXPORT_TIMEOUT = 90   # giay cho FoxProfile xuat cookie profile Download
MAX_SECONDS = 60 * 60       # video dai qua 60 phut: khong tai (Muse khong can ca phim dai)
MAX_BYTES = 500 * 1024 * 1024
MAX_IMAGES = 40
YTDLP_TRIES = 3
# YouTube: tai bo giai JS cua yt-dlp tu GitHub khi can (giong download_url.py); dat MEDIA_FETCH_EJS= (rong) de tat
EJS = os.environ.get("MEDIA_FETCH_EJS", "ejs:github").strip()
SUB_LANGS = ["vi", "zh-Hans", "zh", "zh-CN", "en"]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 "
      "Safari/537.36")
KINDS = ("video", "mp3", "anh")
KIND_ALIASES = {
    "video": "video", "clip": "video", "vid": "video", "mp4": "video", "phim": "video",
    "mp3": "mp3", "audio": "mp3", "nhac": "mp3", "am": "mp3", "amthanh": "mp3", "tieng": "mp3", "music": "mp3",
    "anh": "anh", "hinh": "anh", "image": "anh", "images": "anh", "photo": "anh", "photos": "anh", "img": "anh",
}
URL_RE = re.compile(r"https?://[^\s<>\"')\]|]+", re.IGNORECASE)
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".flv"}
AUDIO_EXT = {".mp3", ".m4a", ".aac", ".opus", ".ogg", ".wav", ".flac"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".avif"}
PLATFORMS = (  # (ten, mau host)
    ("douyin", r"(?:^|\.)(?:douyin|iesdouyin)\.com$"),
    ("tiktok", r"(?:^|\.)tiktok\.com$"),
    ("youtube", r"(?:^|\.)(?:youtube\.com|youtu\.be)$"),
    ("facebook", r"(?:^|\.)(?:facebook\.com|fb\.watch|fb\.com)$"),
    ("instagram", r"(?:^|\.)instagram\.com$"),
    ("x", r"(?:^|\.)(?:x\.com|twitter\.com)$"),
    ("threads", r"(?:^|\.)threads\.(?:net|com)$"),
    ("bilibili", r"(?:^|\.)(?:bilibili\.com|b23\.tv)$"),
    ("xiaohongshu", r"(?:^|\.)(?:xiaohongshu\.com|xhslink\.com)$"),
    ("kuaishou", r"(?:^|\.)(?:kuaishou\.com|chenzhongtech\.com)$"),
    ("pinterest", r"(?:^|\.)(?:pinterest\.[a-z.]+|pin\.it)$"),
)
LOGIN_HINTS = ("cookie", "sign in", "log in", "login", "logged-in", "confirm you", "not a bot", "private",
               "authentication", "rate-limit reached", "requires account")


class FetchError(Exception):
    pass


def log_none(msg):
    pass


# ---------- doc lenh ----------

def parse_kind(raw):
    plain = re.sub(r"[^a-z0-9]", "", _ascii(raw or "").lower())
    return KIND_ALIASES.get(plain, "")


def parse_request(args):
    """[[tai: <link> | video]] -> (url, loai) ; loai "" = tu chon theo link. Khong co link -> (None, '')."""
    raw = " | ".join(a for a in args or [] if a)
    m = URL_RE.search(raw)
    if not m:
        return None, ""
    url = m.group(0).rstrip(".,;!?")
    kind = ""
    for part in re.split(r"[|,;/]", raw.replace(m.group(0), " ")):
        kind = kind or parse_kind(part)
        for word in part.split():
            kind = kind or parse_kind(word)
    return url, kind


def _ascii(text):
    import unicodedata
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def platform(url):
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or "").lower()
    for name, pat in PLATFORMS:
        if re.search(pat, host):
            return name
    return "web"


# ---------- cong cu ----------

def ffmpeg_exe():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def node_exe():
    return shutil.which("node")


def streams(path, ffmpeg=None):
    """(codec hinh, codec tieng) doc tu ffmpeg -i; khong doc duoc -> ('', '')."""
    ffmpeg = ffmpeg or ffmpeg_exe()
    if not ffmpeg:
        return "", ""
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=60).stderr
    except Exception:
        return "", ""
    v = re.search(r"Stream #\S+.*?Video:\s*(\w+)", out)
    a = re.search(r"Stream #\S+.*?Audio:\s*(\w+)", out)
    return (v.group(1).lower() if v else ""), (a.group(1).lower() if a else "")


def to_mp4(path, log=log_none):
    """Dua video ve video.mp4 H.264 + AAC (Muse, Facebook, TikTok doc duoc). Da dung chuan -> chi doi duoi / remux.
    Tra ve duong dan moi (giu nguyen file goc neu loi)."""
    path = Path(path)
    ffmpeg = ffmpeg_exe()
    out = path.with_name("video.mp4")
    if not ffmpeg:
        if path.suffix.lower() == ".mp4" and path != out:
            path.replace(out)
            return out
        return path
    vcodec, acodec = streams(path, ffmpeg)
    good_v, good_a = vcodec == "h264", acodec in ("aac", "")
    if good_v and good_a and path.suffix.lower() == ".mp4":
        if path != out:
            path.replace(out)
        return out
    tmp = path.with_name("video_tmp.mp4")
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(path),
           "-map", "0:v:0", "-map", "0:a:0?",
           *(["-c:v", "copy"] if good_v else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                                              "-pix_fmt", "yuv420p"]),
           *(["-c:a", "copy"] if good_a else ["-c:a", "aac", "-b:a", "192k"]),
           "-movflags", "+faststart", str(tmp)]
    log(f"Chuyen {path.name} ({vcodec or '?'}/{acodec or '-'}) sang H.264 + AAC")
    try:
        subprocess.run(cmd, capture_output=True, timeout=3600, check=True)
    except Exception as e:
        log(f"Khong chuyen duoc {path.name}: {e}")
        tmp.unlink(missing_ok=True)
        return path
    if path != out:
        path.unlink(missing_ok=True)
    tmp.replace(out)
    return out


def to_mp3(path, log=log_none):
    path = Path(path)
    out = path.with_name("audio.mp3")
    if path.suffix.lower() == ".mp3":
        if path != out:
            path.replace(out)
        return out
    ffmpeg = ffmpeg_exe()
    if not ffmpeg:
        return path
    try:
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(path), "-vn",
                        "-c:a", "libmp3lame", "-b:a", "192k", str(out)], capture_output=True, timeout=1800, check=True)
    except Exception as e:
        log(f"Khong tach duoc mp3 tu {path.name}: {e}")
        return path
    path.unlink(missing_ok=True)
    return out


def http_download(url, dest, headers=None, max_bytes=MAX_BYTES, timeout=(15, 60), tries=2):
    """Tai 1 file (stream), loi mang thu lai 1 lan. Tra ve dest; loi / rong / qua nang -> FetchError."""
    for attempt in range(tries):
        try:
            return _http_download(url, dest, headers, max_bytes, timeout)
        except FetchError as e:
            if attempt == tries - 1 or "lỗi mạng" not in str(e) and "HTTP 5" not in str(e):
                raise
            time.sleep(2)


def _http_download(url, dest, headers, max_bytes, timeout):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    try:
        with requests.get(url, headers={"User-Agent": UA, **(headers or {})}, stream=True, timeout=timeout,
                          allow_redirects=True) as r:
            if r.status_code >= 400:
                raise FetchError(f"HTTP {r.status_code} khi tải file")
            size = 0
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    size += len(chunk)
                    if size > max_bytes:
                        raise FetchError(f"file nặng quá {max_bytes // 1048576} MB")
                    f.write(chunk)
        if size < 1024:
            raise FetchError("file tải về rỗng")
        tmp.replace(dest)
        return dest
    except requests.RequestException as e:
        raise FetchError(f"lỗi mạng khi tải file: {type(e).__name__}") from e
    finally:
        tmp.unlink(missing_ok=True)


def check_file(path):
    """File hong (toan so 0 / qua nho: o dia hong 2026-11-25) -> FetchError."""
    path = Path(path)
    size = path.stat().st_size if path.is_file() else 0
    if size < 1024:
        raise FetchError(f"{path.name} rỗng")
    with open(path, "rb") as f:
        head = f.read(4096)
    if not head.strip(b"\x00"):
        raise FetchError(f"{path.name} hỏng (toàn byte 0)")


# ---------- cookie profile Download ----------

_cookie_lock = threading.Lock()


def fox_api():
    base = os.environ.get("FOXPROFILE_URL", "http://127.0.0.1:8090").rstrip("/") + "/api/v1"
    s = requests.Session()
    token = os.environ.get("FOXPROFILE_API_TOKEN", "")
    if token:
        s.headers["Authorization"] = f"Bearer {token}"
    return base, s


def profile_running(name=DOWNLOAD_PROFILE):
    base, s = fox_api()
    try:
        r = s.get(f"{base}/browser", timeout=10)
        return name in (r.json().get("running") or [])
    except Exception:
        return None


def cookie_file(refresh=False, log=log_none):
    """Cookie Netscape cua profile Download (xuat khi profile tat, luu dem COOKIE_MAX_AGE). Khong co -> None."""
    with _cookie_lock:
        fresh = COOKIE_FILE.is_file() and time.time() - COOKIE_FILE.stat().st_mtime < COOKIE_MAX_AGE
        if fresh and not refresh:
            return COOKIE_FILE
        if profile_running() is False:  # dang mo (hoac FoxProfile tat) thi khong xuat duoc: dung ban cu
            base, s = fox_api()
            try:
                # Xuat ~20s; ngay sau khi vua dong profile co luc >30s (D69 2026-12-03 timeout, phai gui ban cu)
                r = s.get(f"{base}/profiles/{DOWNLOAD_PROFILE}/cookies", params={"format": "netscape"},
                          timeout=COOKIE_EXPORT_TIMEOUT)
                if r.ok and r.text.strip():
                    COOKIE_FILE.write_text(r.text, encoding="utf-8")
                    log(f"Da xuat {r.headers.get('X-Cookie-Count', '?')} cookie tu profile {DOWNLOAD_PROFILE}")
                    return COOKIE_FILE
                log(f"Xuat cookie {DOWNLOAD_PROFILE} loi: HTTP {r.status_code} {r.text[:120]}")
            except Exception as e:
                log(f"Xuat cookie {DOWNLOAD_PROFILE} loi: {e}")
        return COOKIE_FILE if COOKIE_FILE.is_file() else None


_browser_lock = threading.Lock()


def browser_busy():
    return _browser_lock.locked()


def stop_profile(name=DOWNLOAD_PROFILE):
    base, s = fox_api()
    try:
        s.post(f"{base}/browser/{name}/stop", timeout=60)
    except Exception:
        pass


class DownloadBrowser:
    """Mo profile Download (1 phien 1 luc), tra ve FoxProfileBrowser; ra khoi with -> TAT profile (chu yeu cau: tat khi
    khong dung). Sau khi tat thi xuat lai cookie (trinh duyet vua lam moi cookie Douyin / YouTube...)."""

    def __init__(self, log=log_none, stop=False):
        # stop=True: xong thi TAT profile ca khi no dang mo san (de xuat cookie: FoxProfile chi xuat khi profile tat)
        self.log, self.fb, self.launched, self.own_tab, self.stop_after = log, None, False, None, stop

    def __enter__(self):
        import sys
        sys.path.insert(0, str(HERE.parent / "foxprofile"))
        from foxprofile_client import FoxProfileBrowser
        _browser_lock.acquire()
        try:
            self.fb = FoxProfileBrowser(DOWNLOAD_PROFILE, log=self.log)
            self.launched = self.fb.ensure()
            if not self.launched:  # profile dang mo san (12-2026: Download con la 1 Muse, tab 0 = chat Muse): lam
                self._open_own_tab()  # viec trong tab rieng, xong dong tab, KHONG tat profile
        except BaseException as e:
            _browser_lock.release()
            raise FetchError(f"không mở được profile {DOWNLOAD_PROFILE}: {e}") from e
        return self.fb

    def _open_own_tab(self):
        if not self.fb.supports_tab():
            raise FetchError(f"profile {DOWNLOAD_PROFILE} đang mở cho việc khác và FoxProfile chưa hỗ trợ tab riêng")
        tabs = self.fb.tab_new("about:blank")
        self.own_tab = next(t["index"] for t in tabs if t["active"])
        self.fb.tab = self.own_tab

    def _close_own_tab(self):
        idx, self.fb.tab = self.own_tab, None
        try:
            tab = next((t for t in self.fb.tabs() if t["index"] == idx), None)
            if tab and "muse.ai" not in (tab.get("url") or ""):  # chi so tab bi xe dich: khong dong nham tab Muse
                self.fb.tab_close(idx)
        except Exception as e:
            self.log(f"Dong tab tai {idx}: {e}")

    def __exit__(self, *exc):
        if self.own_tab is not None:
            try:
                self._close_own_tab()
            except BaseException:
                _browser_lock.release()
                raise
            if not self.stop_after:
                _browser_lock.release()
                return
        try:
            if self.fb:
                self.fb.stop()
            for _ in range(20):  # cho tien trinh tat han roi moi xuat cookie
                if profile_running() is False:
                    break
                time.sleep(1)
            cookie_file(refresh=True, log=self.log)
        finally:
            _browser_lock.release()


# ---------- cookie gui Muse ([[cookie: youtube]], 2026-12-03) ----------
# Muse dung yt-dlp ben may cua no ma bi doi dang nhap / cookie -> nho bot: bot mo trang chu nen tang trong profile
# Download (lam moi cookie), TAT profile, xuat cookie va chi giu dung ten mien cua nen tang (YouTube: khong kem
# google.com) roi gui file Netscape cookies.txt cho Muse. Day la phien dang nhap that cua profile Download: khong ghi
# noi dung cookie vao log / Telegram.

COOKIE_SITES = {  # ten: (ten mien giu lai, trang mo de lam moi cookie, cookie cho biet da dang nhap)
    "youtube": (("youtube.com",), "https://www.youtube.com/", ("LOGIN_INFO", "SID", "__Secure-3PSID")),
    "tiktok": (("tiktok.com",), "https://www.tiktok.com/", ("sessionid", "sid_tt")),
    "facebook": (("facebook.com",), "https://www.facebook.com/", ("c_user",)),
    "bilibili": (("bilibili.com",), "https://www.bilibili.com/", ("SESSDATA", "DedeUserID")),
    "douyin": (("douyin.com",), "https://www.douyin.com/", ("sessionid", "sid_tt")),
}
COOKIE_ALIASES = {"youtube": "youtube", "yt": "youtube", "youtu": "youtube", "tiktok": "tiktok", "tt": "tiktok",
                  "facebook": "facebook", "fb": "facebook", "bilibili": "bilibili", "bili": "bilibili",
                  "b23": "bilibili", "douyin": "douyin", "dy": "douyin"}
COOKIE_PAGE_WAIT = 6  # giay cho trang chu nen tang dat / lam moi cookie


def parse_cookie_sites(args):
    """[[cookie: youtube, tiktok]] -> ["youtube", "tiktok"] (bo ten khong biet, giu thu tu, khong trung)."""
    out = []
    for word in re.split(r"[\s|,;/+]+", _ascii(" ".join(a for a in args or [] if a)).lower()):
        site = COOKIE_ALIASES.get(re.sub(r"[^a-z0-9]", "", word))
        if site and site not in out:
            out.append(site)
    return out


def filter_cookies(text, domains):
    """Chi giu dong cookie Netscape cua cac ten mien (ke ca ten mien con). Tra ve (text, so cookie, ten cookie)."""
    keep, names = ["# Netscape HTTP Cookie File", ""], []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) < 7 or (line.startswith("#") and not line.startswith("#HttpOnly_")):
            continue
        host = parts[0].replace("#HttpOnly_", "").lstrip(".").lower()
        if any(host == d or host.endswith("." + d) for d in domains):
            keep.append(line)
            names.append(parts[5])
    return "\n".join(keep) + "\n", len(names), names


def make_cookies(sites, folder, log=log_none, sleep=time.sleep):
    """Lam moi cookie cac nen tang tren profile Download, xuat va tach file cho tung nen tang. Tra ve
    [{"site", "path", "count", "logged_in", "fresh"}]. Khong xuat duoc cookie nao -> FetchError."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with DownloadBrowser(log, stop=True) as fb:
        for site in sites:
            try:
                fb.navigate(COOKIE_SITES[site][1], wait_until="domcontentloaded")
            except Exception as e:
                log(f"Cookie {site}: mo trang loi: {e}")
            sleep(COOKIE_PAGE_WAIT)
    fresh = COOKIE_FILE.is_file() and COOKIE_FILE.stat().st_mtime >= started - 1
    if not COOKIE_FILE.is_file():
        raise FetchError(f"không xuất được cookie từ profile {DOWNLOAD_PROFILE}")
    text = COOKIE_FILE.read_text(encoding="utf-8", errors="replace")
    out = []
    for site in sites:
        domains, _, login = COOKIE_SITES[site]
        body, count, names = filter_cookies(text, domains)
        if not count:
            out.append({"site": site, "path": "", "count": 0, "logged_in": False, "fresh": fresh})
            continue
        path = folder / f"cookies_{site}.txt"
        path.write_text(body, encoding="utf-8")
        out.append({"site": site, "path": str(path), "count": count, "logged_in": any(n in names for n in login),
                    "fresh": fresh})
    if not any(r["count"] for r in out):
        raise FetchError("profile " + DOWNLOAD_PROFILE + " không có cookie nào của " + ", ".join(sites))
    return out


# ---------- yt-dlp ----------

class _Log:
    def __init__(self, log):
        self.log, self.errors = log, []

    def debug(self, msg):
        pass

    info = debug

    def warning(self, msg):
        pass

    def error(self, msg):
        self.errors.append(str(msg))


def ytdlp_opts(folder, kind, cookiefile=None, log=log_none, subs=True):
    ffmpeg = ffmpeg_exe()
    opts = {
        "outtmpl": str(Path(folder) / "goc.%(ext)s"), "noplaylist": True, "quiet": True, "no_warnings": True,
        "noprogress": True, "logger": _Log(log), "socket_timeout": 30, "retries": 5, "fragment_retries": 5,
        "max_filesize": MAX_BYTES, "user_agent": UA, "restrictfilenames": True, "windowsfilenames": True,
        "writesubtitles": subs and kind == "video", "writeautomaticsub": subs and kind == "video", "subtitleslangs": SUB_LANGS,
        "subtitlesformat": "srt/vtt/best", "ignoreerrors": False,
        # tai theo khuc (luon gui header Range): CDN Bilibili tra 403 cho request khong co Range (12-2026)
        "http_chunk_size": 10 * 1024 * 1024,
    }
    if node_exe():  # YouTube: giai thu thach JS (nhu download_url.py)
        opts["js_runtimes"] = {"node": {"path": node_exe()}}
        if EJS:
            opts["remote_components"] = [EJS]
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    if kind == "mp3":
        opts["format"] = "ba/b"
        if ffmpeg:
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
    else:  # nét nhat co (hinh + tieng); khong ffmpeg: ban lien co tieng
        opts["format"] = "bv*+ba/b" if ffmpeg else "b"
        opts["merge_output_format"] = "mp4"
        opts["format_sort"] = ["res", "fps", "vcodec:h264", "acodec:aac"]
    if subs and kind == "video" and ffmpeg:
        opts["postprocessors"] = [{"key": "FFmpegSubtitlesConvertor", "format": "srt", "when": "before_dl"}]
    if cookiefile:
        opts["cookiefile"] = str(cookiefile)
    return opts


def _short_error(e):
    msg = " ".join(str(e).replace("ERROR:", "").split())
    msg = re.sub(r"\x1b\[[0-9;]*m", "", msg)
    return msg[:300] or type(e).__name__


def ytdlp_fetch(url, folder, kind, cookiefile=None, log=log_none, subs=True):
    """Tai bang yt-dlp. Tra ve (files, meta). Loi -> FetchError (thong bao goc cua yt-dlp, rut gon)."""
    try:
        import yt_dlp
    except ImportError as e:
        raise FetchError("máy chưa cài yt-dlp (pip install -U yt-dlp)") from e
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with yt_dlp.YoutubeDL(ytdlp_opts(folder, kind, cookiefile, log, subs)) as ydl:
            info = ydl.extract_info(url, download=False)
            if info.get("_type") == "playlist":
                entries = [e for e in info.get("entries") or [] if e]
                if not entries:
                    raise FetchError("link không có video")
                info = entries[0]
            if (info.get("duration") or 0) > MAX_SECONDS:
                raise FetchError(f"video dài {int(info['duration'] // 60)} phút, quá giới hạn "
                                 f"{MAX_SECONDS // 60} phút")
            info = ydl.process_ie_result(info, download=True) or info
    except FetchError:
        raise
    except Exception as e:
        raise FetchError(_short_error(e)) from e
    meta = {"title": info.get("title") or "", "uploader": info.get("uploader") or info.get("channel") or "",
            "description": info.get("description") or "", "duration": info.get("duration") or 0,
            "width": info.get("width") or 0, "height": info.get("height") or 0, "id": info.get("id") or "",
            "extractor": info.get("extractor_key") or ""}
    files = [p for p in folder.iterdir() if p.is_file() and p.name.startswith("goc") and not p.name.endswith(".part")]
    if not files:
        raise FetchError("yt-dlp không tải được file (quá nặng hoặc bị chặn)")
    return files, meta


def needs_login(msg):
    low = (msg or "").lower()
    return any(h in low for h in LOGIN_HINTS)


def ytdlp_with_retry(url, folder, kind, log=log_none, tries=YTDLP_TRIES, sleep=time.sleep):
    """Nhu download_video cua download_url.py: loi can dang nhap / cookie -> thu voi cookie profile Download (hoac bo
    cookie neu dang dung ma loi cookie); 429 -> nghi 10-30 giay; giua cac lan nghi 2-5 giay."""
    cookie, last, subs = None, None, True
    for attempt in range(1, tries + 1):
        try:
            return ytdlp_fetch(url, folder, kind, cookie, log, subs)
        except FetchError as e:
            last = e
            msg = str(e)
            log(f"yt-dlp lan {attempt}/{tries} loi: {msg[:200]}")
            if "quá giới hạn" in msg or "Unsupported URL" in msg:
                raise
            if "subtitles" in msg.lower():  # phu de loi (hay bi 429) lam hong ca lan tai: bo phu de
                subs = False
            if needs_login(msg):
                cookie = None if cookie else cookie_file(log=log)
                if cookie is None and attempt > 1:
                    cookie = cookie_file(refresh=True, log=log)
            if "429" in msg or "too many requests" in msg.lower():
                sleep(random.randint(10, 30))
            _clean_partial(folder)
            if attempt < tries:
                sleep(random.uniform(2, 5))
    raise last or FetchError("yt-dlp lỗi")


def _clean_partial(folder):
    for p in Path(folder).glob("goc*"):
        try:
            p.unlink()
        except OSError:
            pass


# ---------- anh: gallery-dl ----------

def gallery_fetch(url, folder, log=log_none):
    """Tai anh bang gallery-dl (neu co cai). Tra ve [anh]; khong co gallery-dl / loi -> FetchError."""
    exe = shutil.which("gallery-dl")
    cmd = [exe] if exe else None
    if not cmd:
        try:
            import gallery_dl  # noqa: F401
            import sys
            cmd = [sys.executable, "-m", "gallery_dl"]
        except ImportError as e:
            raise FetchError("máy chưa cài gallery-dl") from e
    folder = Path(folder)
    raw = folder / "gallery"
    cookie = cookie_file(log=log)
    args = [*cmd, "--range", f"1-{MAX_IMAGES}", "-D", str(raw), "-f", "{num:>02}.{extension}"]
    if cookie:
        args += ["--cookies", str(cookie)]
    try:
        r = subprocess.run([*args, url], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=600)
    except subprocess.TimeoutExpired as e:
        raise FetchError("gallery-dl quá 10 phút") from e
    got = sorted(p for p in raw.glob("*") if p.suffix.lower() in IMAGE_EXT | VIDEO_EXT) if raw.is_dir() else []
    if not got:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-1:] or ["không có ảnh"]
        raise FetchError(f"gallery-dl: {tail[0][:200]}")
    return got


# ---------- xep file ket qua ----------

def finalize(folder, files, kind, log=log_none):
    """Doi ten + chuan hoa: video.mp4 (H.264/AAC), audio.mp3, anh_01.jpg..., phu de *.srt. Tra ve [file]."""
    folder = Path(folder)
    videos = [Path(f) for f in files if Path(f).suffix.lower() in VIDEO_EXT]
    audios = [Path(f) for f in files if Path(f).suffix.lower() in AUDIO_EXT]
    images = [Path(f) for f in files if Path(f).suffix.lower() in IMAGE_EXT]
    subs = [Path(f) for f in files if Path(f).suffix.lower() in (".srt", ".vtt")]
    out = []
    if kind == "mp3":
        src = (audios or videos)[:1]
        if src:
            out.append(to_mp3(src[0], log))
    else:
        for i, v in enumerate(videos[:1]):
            out.append(to_mp4(v, log))
        if kind == "anh" or not videos:
            for i, img in enumerate(images[:MAX_IMAGES], 1):
                dest = folder / f"anh_{i:02d}{img.suffix.lower()}"
                if img != dest:
                    shutil.move(str(img), str(dest))
                out.append(dest)
        for a in audios[:1]:  # nhac nen cua bai anh (Douyin / TikTok)
            out.append(to_mp3(a, log))
    for s in subs:
        lang = s.stem.split(".")[-1] if "." in s.stem else "sub"
        dest = folder / f"phude_{lang}{s.suffix.lower()}"
        if s != dest:
            shutil.move(str(s), str(dest))
        out.append(dest)
    for f in out:
        if f.suffix.lower() not in (".srt", ".vtt"):
            check_file(f)
    return out


def describe(result):
    """1 dong mo ta ket qua cho Muse / log."""
    meta, files = result["meta"], result["files"]
    parts = []
    for f in files:
        size = Path(f).stat().st_size / 1048576 if Path(f).is_file() else 0
        parts.append(f"{Path(f).name} ({size:.1f} MB)")
    head = " ".join((meta.get("title") or "").split())
    dur = meta.get("duration") or 0
    return (f"{head[:120]}" + (f" — {int(dur // 60)}:{int(dur % 60):02d}" if dur else "")
            + (f" — {meta['uploader']}" if meta.get("uploader") else "") + ". File: " + ", ".join(parts))


# ---------- diem vao ----------

def fetch(url, folder, kind="", log=log_none):
    """Tai link ve folder. kind: video / mp3 / anh / "" (tu chon). Tra ve {"files", "meta", "method", "platform",
    "url"} va ghi info.json. Loi het moi cach -> FetchError (gom ly do tung cach)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    plat = platform(url)
    want = kind or "video"
    errors, files, meta, method = [], [], {}, ""
    if plat == "douyin":
        import douyin_fetch
        try:
            files, meta, method = douyin_fetch.fetch(url, folder, want, log=log)
        except FetchError as e:
            errors.append(f"douyin: {e}")
    else:
        if want == "anh" and plat in ("instagram", "x", "threads", "pinterest", "xiaohongshu", "web", "tiktok",
                                      "facebook"):
            try:
                files, meta, method = gallery_fetch(url, folder, log), {}, "gallery-dl"
            except FetchError as e:
                errors.append(str(e))
        if not files:
            try:
                files, meta = ytdlp_with_retry(url, folder, want, log)
                method = "yt-dlp"
            except FetchError as e:
                errors.append(f"yt-dlp: {e}")
        if not files and want != "anh" and plat in ("instagram", "x", "threads", "xiaohongshu", "pinterest"):
            try:  # bai chi co anh, Muse ghi nham "video"
                files, meta, method = gallery_fetch(url, folder, log), {}, "gallery-dl"
            except FetchError as e:
                errors.append(str(e))
    if not files:
        raise FetchError("; ".join(errors) or "không tải được")
    files = finalize(folder, files, want, log)
    result = {"url": url, "platform": plat, "kind": want, "method": method, "meta": meta,
              "files": [str(f) for f in files], "at": time.time()}
    (folder / "info.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result
