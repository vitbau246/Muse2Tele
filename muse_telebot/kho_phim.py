"""Kho phim (2026-12-08): moi video Muse lam -> bot gui vao 1 nhom Telegram "Kho phim" (luu tru, xem lai).

Chu: "Toan bo video Muse tao ra va long tieng / phu de dang len group Kho phim" -> moi video Muse lam, tu gio + file
con tren may.

Nguon video (moi video gui 1 lan, chong trung bang dau van tay noi dung, doi ten / chep lai van nhan ra):
- Hang doi dang <hang doi>/<profile>/: video Muse gui (kenh, long tieng / vietsub, ban sua...), ke ca video dang cho
  duyet / chua co bo dang bai. Cho bo dang bai toi KIT_WAIT de caption co tieu de; qua han thi gui voi ten file.
  Them khong_dang\\ (chu de chu chon khong dang) va failed\\ (dang loi). Bo qua done\\ (moc 0 byte), lam_lai\\ (chu
  bo video).
- kho_phim_cho/<profile>/ (canh hang doi): AutoPost dang xong thi xoa video; truoc khi xoa no giu 1 ban o day
  (social_post/queue_dirs.keep_for_kho) de video dang nhanh truoc khi bot kip gui van vao kho. Gui xong / da co thi xoa.
- Ban phat hanh Xuong Phim (du an xong, thuyet minh + phu de): bot dua danh sach (finals).

Bot API gui toi da 50 MB: video lon hon -> nen lai (x264) cho vua LIMIT; video qua dai (bitrate qua thap) -> cat thanh
nhieu phan (khong ma hoa lai). Gui tu ban chep tam: khong giu file trong hang doi lau (AutoPost xoa / chuyen duoc).

Tai len giu "kenh mang" chung (social_post/net_slot.py) nhu stats / drive_fetch: khong tranh mang voi AutoPost.

Cai dat + nhat ky: kho_phim.json {"chat", "title", "enabled", "bound_at", "skip_profiles": [..], "sent": {fp: {...}},
"fails": {fp: {...}}}. Chu gan nhom: them bot vao nhom, go /khophim trong nhom. /khophim tat | bat.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import math
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import post_kit
import queue_dirs
import video_sample

logger = logging.getLogger("muse.telebot")

HERE = Path(__file__).resolve().parent
FILE = HERE / "kho_phim.json"
VIDEO_EXT = {".mp4", ".mov", ".webm", ".m4v", ".mkv"}
QUEUE_SUBDIRS = ("", "khong_dang", "failed")  # "" = video o goc thu muc profile
SKIP_PROFILE_DIRS = {"done", "failed", "lam_lai", "khong_dang"}
STABLE_SECONDS = 90          # file dung yen bay nhieu giay (tai / chep xong) moi gui
KIT_WAIT = 2 * 3600          # video trong hang doi: cho bo dang bai (caption co tieu de) toi da bay lau
LIMIT = 49 * 1024 * 1024     # Bot API: toi da 50 MB / file
TARGET = 46 * 1024 * 1024    # nen nham toi muc nay (chua du phong vuot)
AUDIO_BPS = 128_000
MIN_VIDEO_BPS = 350_000      # nen ma bitrate hinh duoi muc nay thi xau qua: cat phan
SCALE_BELOW_BPS = 1_500_000  # bitrate hinh duoi muc nay: thu nho canh ngan ve 720
MAX_PER_TICK = 3
MAX_FAILS = 5
FAIL_RETRY = 15 * 60
CAPTION_MAX = 1000           # Telegram: caption toi da 1024 ky tu
CHECK_SECONDS = 60
_lock = threading.Lock()
_fp_cache: dict[tuple, str] = {}  # (duong dan, kich thuoc, mtime) -> dau van tay: khong doc lai 8 MB moi vong


# ---------- cai dat / nhat ky ----------

def load() -> dict:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    data.setdefault("sent", {})
    data.setdefault("fails", {})
    return data


def save(data: dict) -> None:
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


def update(change):
    with _lock:
        data = load()
        result = change(data)
        save(data)
        return result


def active(data: dict | None = None) -> bool:
    data = data if data is not None else load()
    return bool(data.get("chat")) and data.get("enabled", True)


def bind(chat_id: int, title: str, queue: Path) -> dict:
    """Gan nhom Kho phim (+ bat), tao kho_phim_cho de AutoPost giu video da dang cho bot."""
    queue_dirs.kho_dir(queue).mkdir(parents=True, exist_ok=True)
    return update(lambda d: d.update(chat=chat_id, title=title or str(chat_id), enabled=True, bound_at=time.time())
                  or dict(d))


def set_enabled(on: bool, queue: Path) -> dict:
    if on:
        queue_dirs.kho_dir(queue).mkdir(parents=True, exist_ok=True)
    return update(lambda d: d.update(enabled=bool(on)) or dict(d))


# ---------- tim video ----------

def fingerprint(path: Path) -> str:
    """Kich thuoc + 4MB dau + 4MB cuoi (giong auto_post.fingerprint): cung video doi ten / chep lai van nhan ra."""
    st = path.stat()
    key = (str(path), st.st_size, st.st_mtime_ns)
    if key in _fp_cache:
        return _fp_cache[key]
    size = st.st_size
    h = hashlib.sha1(str(size).encode())
    with path.open("rb") as f:
        h.update(f.read(4 << 20))
        if size > 8 << 20:
            f.seek(-(4 << 20), os.SEEK_END)
            h.update(f.read())
    if len(_fp_cache) > 5000:
        _fp_cache.clear()
    _fp_cache[key] = h.hexdigest()
    return _fp_cache[key]


def _videos(folder: Path) -> list[Path]:
    try:
        return [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXT
                and not post_kit.is_side_file(f)]
    except OSError:
        return []


def candidates(queue: Path, finals: list[tuple[Path, str, str]] = ()) -> list[dict]:
    """Moi video co the gui: [{path, profile, source: queue|drop|final, label}] (cu truoc, moi sau)."""
    out = []
    if queue.is_dir():
        for prof in sorted(p for p in queue.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))
                           and p.name not in SKIP_PROFILE_DIRS):
            for sub in QUEUE_SUBDIRS:
                for f in _videos(prof / sub if sub else prof):
                    out.append({"path": f, "profile": prof.name, "source": "queue", "sub": sub, "label": ""})
    drop = queue_dirs.kho_dir(queue)
    if drop.is_dir():
        for prof in sorted(p for p in drop.iterdir() if p.is_dir()):
            for f in _videos(prof):
                out.append({"path": f, "profile": prof.name, "source": "drop", "sub": "", "label": ""})
    for path, profile, label in finals:
        out.append({"path": Path(path), "profile": profile, "source": "final", "sub": "", "label": label})

    def mtime(c):
        try:
            return c["path"].stat().st_mtime
        except OSError:
            return 0
    return sorted(out, key=mtime)


def ready(c: dict, now: float) -> bool:
    """Gui duoc chua: file dung yen STABLE_SECONDS; video goc hang doi con cho bo dang bai thi cho toi KIT_WAIT."""
    try:
        st = c["path"].stat()
    except OSError:
        return False
    if st.st_size <= 0 or now - st.st_mtime < STABLE_SECONDS:
        return False
    if c["source"] == "queue" and not c["sub"] and post_kit.load_kit(c["path"]) is None:
        return now - st.st_mtime >= KIT_WAIT
    return True


def caption(c: dict) -> str:
    """Caption: profile / nguon + tieu de + mo ta ngan + hashtag (tu bo dang bai) hoac ten file."""
    path, kit = c["path"], post_kit.load_kit(c["path"], partial=True) or {}
    if c["source"] == "final":
        head = f"🎬 Xưởng Phim · {c['profile']}"
    else:
        head = f"🎬 {c['profile']}" + (f" · {kit['topic']}" if kit.get("topic") else "")
    lines = [head, kit.get("title") or c.get("label") or path.stem]
    desc = (kit.get("description") or "").strip()
    if desc:
        lines.append(desc if len(desc) <= 500 else desc[:497].rstrip() + "…")
    if kit.get("hashtags"):
        lines.append(" ".join(kit["hashtags"][:10]))
    text = "\n\n".join(x for x in lines if x)
    return text if len(text) <= CAPTION_MAX else text[:CAPTION_MAX - 1].rstrip() + "…"


# ---------- vua 50 MB ----------

def plan(size: int, duration: float) -> tuple[str, int]:
    """("send", 0) | ("compress", bitrate hinh) | ("split", so phan)."""
    if size <= LIMIT:
        return "send", 0
    if duration > 0:
        vbps = int((TARGET * 8 / duration - AUDIO_BPS) * 0.92)
        if vbps >= MIN_VIDEO_BPS:
            return "compress", vbps
    return "split", max(2, math.ceil(size / TARGET))


def compress(src: Path, out: Path, vbps: int, info: dict) -> Path:
    """Nen lai (x264 + aac) cho <= LIMIT; vuot thi ha bitrate thu lai. Loi -> ValueError."""
    ffmpeg = video_sample.ffmpeg_exe()
    if not ffmpeg:
        raise ValueError("thiếu ffmpeg")
    scale = []
    if vbps < SCALE_BELOW_BPS and min(info.get("width") or 0, info.get("height") or 0) > 720:
        scale = ["-vf", "scale='if(gt(iw,ih),-2,720)':'if(gt(iw,ih),720,-2)'"]
    for _ in range(3):
        out.unlink(missing_ok=True)
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-map", "0:v:0",
                        "-map", "0:a:0?", *scale, "-c:v", "libx264", "-preset", "veryfast", "-b:v", str(vbps),
                        "-maxrate", str(int(vbps * 1.3)), "-bufsize", str(vbps * 2), "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", str(AUDIO_BPS), "-movflags", "+faststart", str(out)],
                       capture_output=True, timeout=3600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if out.is_file() and 0 < out.stat().st_size <= LIMIT:
            return out
        vbps = int(vbps * 0.8)
    raise ValueError("nén không xuống được dưới 50 MB")


def split(src: Path, out_dir: Path, parts: int, duration: float) -> list[Path]:
    """Cat thanh cac phan <= LIMIT (khong ma hoa lai). Loi -> ValueError."""
    ffmpeg = video_sample.ffmpeg_exe()
    if not ffmpeg or duration <= 0:
        raise ValueError("không cắt được video (thiếu ffmpeg / không đọc được thời lượng)")
    for _ in range(4):
        shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(src), "-map", "0", "-c", "copy",
                        "-f", "segment", "-segment_time", f"{max(2.0, duration / parts):.2f}", "-reset_timestamps",
                        "1", str(out_dir / f"phan%02d{src.suffix or '.mp4'}")],
                       capture_output=True, timeout=1800, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        found = sorted(out_dir.glob("phan*"))
        if found and all(p.stat().st_size <= LIMIT for p in found):
            return found
        parts = math.ceil(parts * 1.5)
    raise ValueError("không cắt được video thành các phần dưới 50 MB")


def prepare(src: Path, work: Path) -> tuple[list[Path], dict]:
    """Ban chep tam cua src -> [file gui] (1 file, hoac cac phan) + thong so video."""
    info = video_sample.probe(src) or {}
    how, n = plan(src.stat().st_size, info.get("duration") or 0)
    if how == "send":
        return [src], info
    if how == "compress":
        try:
            return [compress(src, work / f"nen{src.suffix if src.suffix.lower() == '.mp4' else '.mp4'}", n, info)], \
                info
        except ValueError as e:
            logger.warning(f"Kho phim: nen {src.name} loi ({e}), cat phan")
            n = max(2, math.ceil(src.stat().st_size / TARGET))
    return split(src, work / "phan", n, info.get("duration") or 0), info


# ---------- vong gui ----------

class Kho:
    """send(chat, path, caption, info) -> message_id; finals() -> [(path, profile, nhan)]; notify(text)."""

    def __init__(self, queue: Path, work: Path, send, finals=lambda: [], notify=lambda text: None,
                 slot=lambda who: contextlib.nullcontext(True)):
        self.queue, self.work, self.send, self.finals, self.notify = queue, work, send, finals, notify
        self.slot = slot  # slot(who) -> context manager tra True khi giu duoc kenh mang

    def pending(self, now: float | None = None) -> list[dict]:
        """Video chua gui (da qua buoc tim, chua co dau van tay trong nhat ky); kem c["fp"]."""
        data = load()
        skip = set(data.get("skip_profiles") or [])
        out, seen = [], set()
        for c in candidates(self.queue, self.finals()):
            if c["profile"] in skip:
                continue
            try:
                fp = fingerprint(c["path"])
            except OSError:
                continue
            if fp in data["sent"] or fp in seen:
                if c["source"] == "drop":
                    _drop_cleanup(c["path"])
                continue
            seen.add(fp)
            c["fp"] = fp
            out.append(c)
        return out

    def tick(self, now: float | None = None) -> int:
        """1 vong: gui toi da MAX_PER_TICK video san sang. Tra so video da gui."""
        now = now or time.time()
        data = load()
        if not active(data):
            return 0
        sent = 0
        for c in self.pending(now):
            if sent >= MAX_PER_TICK:
                break
            fail = data["fails"].get(c["fp"]) or {}
            if fail.get("n", 0) >= MAX_FAILS or now - fail.get("at", 0) < FAIL_RETRY or not ready(c, now):
                continue
            if self.send_one(data["chat"], c, now):
                sent += 1
        return sent

    def send_one(self, chat, c: dict, now: float) -> bool:
        work = self.work / c["fp"][:12]
        try:
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True, exist_ok=True)
            copy = work / ("goc" + c["path"].suffix.lower())
            shutil.copy2(c["path"], copy)  # gui tu ban chep: khong giu file hang doi trong luc nen / tai len
            text = caption(c)
            files, info = prepare(copy, work)
            ids = []
            with self.slot(f"kho phim {c['profile']}") as ok:
                if not ok:  # AutoPost / viec khac giu kenh mang qua lau: vong sau thu lai, khong tinh lan loi
                    logger.info(f"Kho phim: kenh mang ban, hoan {c['profile']}/{c['path'].name}")
                    return False
                for i, f in enumerate(files, 1):
                    part = f"\n\n(phần {i}/{len(files)})" if len(files) > 1 else ""
                    ids.append(self.send(chat, f, (text if i == 1 else c["path"].stem) + part, info))
        except Exception as e:
            if not c["path"].exists():
                return False  # AutoPost vua dang + xoa: ban giu lai trong kho_phim_cho, vong sau gui
            self._failed(c, now, e)
            return False
        finally:
            shutil.rmtree(work, ignore_errors=True)
        update(lambda d: (d["sent"].__setitem__(c["fp"], {
            "name": c["path"].name, "profile": c["profile"], "source": c["source"], "at": now, "msg": ids,
            "parts": len(ids)}), d["fails"].pop(c["fp"], None)))
        logger.info(f"Kho phim: da gui {c['profile']}/{c['path'].name} ({len(ids)} tin)")
        if c["source"] == "drop":
            _drop_cleanup(c["path"])
        return True

    def _failed(self, c: dict, now: float, e: Exception) -> None:
        why = f"{type(e).__name__}: {e}"[:300]
        code = getattr(e, "error_code", None)
        moved = ((getattr(e, "result_json", None) or {}).get("parameters") or {}).get("migrate_to_chat_id")
        if moved:  # nhom thuong len supergroup: doi ma nhom, gui lai vong sau (khong tinh lan loi)
            update(lambda d: d.update(chat=moved))
            logger.info(f"Kho phim: nhom doi ma -> {moved}")
            return

        def note(d):
            f = d["fails"].setdefault(c["fp"], {"n": 0})
            f.update(n=f["n"] + 1, at=now, why=why, name=c["path"].name, profile=c["profile"])
            return f["n"]
        n = update(note)
        logger.warning(f"Kho phim: loi gui {c['profile']}/{c['path'].name} (lan {n}): {why}")
        if code in (400, 403) and "chat" in why.lower():  # bot bi xoa khoi nhom / nhom khong con
            update(lambda d: d.update(enabled=False))
            self.notify(f"⚠️ Kho phim: bot không gửi được vào nhóm ({why}). Đã tạm tắt; thêm lại bot vào nhóm rồi "
                        f"gõ /khophim trong nhóm.")
        elif n == MAX_FAILS:
            self.notify(f"⚠️ Kho phim: bỏ qua video {c['profile']}/{c['path'].name} sau {n} lần gửi lỗi: {why}")

    def loop(self, sleep=time.sleep) -> None:
        while True:
            try:
                self.tick()
            except Exception:
                logger.exception("Kho phim: loi vong gui")
            sleep(CHECK_SECONDS)


def _drop_cleanup(video: Path) -> None:
    for f in (video, post_kit.kit_path(video)):
        try:
            f.unlink(missing_ok=True)
        except OSError:
            pass


def status(queue: Path, finals: list = ()) -> dict:
    """{chat, title, enabled, sent, pending, failed} cho /khophim (pending: ca video chua san sang)."""
    data = load()
    pend = 0
    for c in candidates(queue, finals):
        try:
            if fingerprint(c["path"]) not in data["sent"]:
                pend += 1
        except OSError:
            pass
    return {"chat": data.get("chat"), "title": data.get("title", ""), "enabled": active(data),
            "sent": len(data["sent"]), "pending": pend,
            "failed": sum(1 for f in data["fails"].values() if f.get("n", 0) >= MAX_FAILS)}
