# -*- coding: utf-8 -*-
"""
Quy tac dat ten video theo tieu de (chong dang 1 video 2 lan, ban sua thay ban cu). Dung chung cho
muse_telebot\\muse_telebot.py (nhan link video cua Muse) va social_post\\auto_post.py (dang).

Ten chuan: <tieu de khong dau, chu thuong, noi bang '-'>[-vN].mp4
  long-tam-tap-9-lang-khong-ten.mp4      ban dau (v1)
  long-tam-tap-9-lang-khong-ten-v2.mp4   ban sua: GIU ten goc + -v2, -v3... -> THAY ban cu
Khoa video = ten khong '-vN'. Cung khoa + cung ban = cung 1 video: khong nhan / khong dang lan 2. Cung khoa + ban moi
hon = ban sua: ban cu chua dang thi bo khoi hang doi (thu muc thay_the\\), ban cu DA dang thi AutoPost giu ban sua cho
toi khi bai cu tren kenh do duoc xoa (chu bam "Da xoa ban cu" tren Telegram -> data\\removed_posts.json).

Bot gui quy tac (RULE_TEXT) vao bo nho dai han cua moi Muse; gui lai sau khi reset Muse / khi doi RULE_VERSION. Muse
quen ten da dung (vd sau reset) cung khong sao: bot va AutoPost kiem tra theo file that trong hang doi + lich su dang.

Canh video trong hang doi, AutoPost ghi <stem>.replace.json khi ban sua dang cho xoa bai cu:
  {"key", "ver", "video", "profile", "old": [{"target", "hkey", "ver", "at", "url"}], "at"}
"""

import json
import os
import re
import time
import unicodedata
from pathlib import Path

RULE_VERSION = "n1"
REPLACE_SUFFIX = ".replace.json"
REPLACED_DIR = "thay_the"     # ban cu (chua dang) bi ban sua thay: chuyen vao day, khong dang
VIDEO_EXT = (".mp4", ".mov", ".webm", ".m4v", ".mkv")
STAMP_RE = re.compile(r"^\d{8}-\d{6}_")          # tien to finish() cua AutoPost (done\\ failed\\)
QUEUE_PREFIX_RE = re.compile(r"^duyet\d+_")      # ten cu cua video tai tu link tam
VER_RE = re.compile(r"-v(\d{1,3})$")
KEY_MAX = 80

RULE_TEXT = (
    "Cập nhật bộ nhớ dài hạn (thiết lập cố định của chủ, áp dụng từ giờ cho MỌI video, thay cho quy tắc đặt tên video "
    "trước đó):\n\n"
    "QUY TẮC ĐẶT TÊN VIDEO THEO TIÊU ĐỀ\n"
    "1. Tên file video = tiêu đề của video, viết không dấu, chữ thường, các từ nối bằng dấu gạch ngang, đuôi .mp4. Ví dụ "
    "tiêu đề \"Long Tâm Tập 9 - Làng Không Tên\" → long-tam-tap-9-lang-khong-ten.mp4. Tiêu đề chính trong bộ đăng bài "
    "(title) phải đúng tiêu đề này.\n"
    "2. Mỗi video khác nhau có tiêu đề riêng, nên tên riêng. KHÔNG BAO GIỜ dùng lại tên đã gửi cho một video khác (video "
    "nhiều tập / nhiều phần thì ghi rõ số tập, số phần trong tiêu đề).\n"
    "3. Bản sửa của video đã gửi: GIỮ NGUYÊN tên gốc, thêm -v2, -v3... vào cuối (long-tam-tap-9-lang-khong-ten-v2.mp4), "
    "không đổi tiêu đề. Bản sửa THAY bản cũ: bản cũ chưa đăng thì bot bỏ khỏi hàng đợi; bản cũ đã đăng thì bài cũ phải "
    "được XOÁ trên kênh trước, rồi mới đăng bản sửa. Gửi bản sửa xong thì xoá file bản cũ trên Google Drive nếu làm được.\n"
    "4. Không gửi lại video cũ dưới tên mới, không gửi lại link đã gửi (trừ khi chủ / bot nhờ gửi lại link).\n"
    "5. Bot kiểm tra mọi tên. Bot báo tên trùng thì: video mới khác hẳn → đặt tiêu đề mới; bản sửa → dùng đúng tên bot "
    "gợi ý (-vN). Sửa tên rồi gửi lại link theo quy định gửi video.\n\n"
    "Lưu quy tắc trên vào bộ nhớ dài hạn. Trả lời ngắn: xác nhận đã lưu.")


def slug(text: str) -> str:
    """'Long Tâm Tập 9 - Làng Không Tên' -> 'long-tam-tap-9-lang-khong-ten' (ASCII, khong dau cach)."""
    flat = unicodedata.normalize("NFKD", (text or "").replace("đ", "d").replace("Đ", "D"))
    flat = "".join(c for c in flat if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", flat).strip("-")


def parse(name: str) -> tuple[str, int]:
    """Ten file (ca ten trong done\\ / ten cu 'duyetN_...') -> (khoa, so ban). '' neu khong co ten.
    'duyet16_Capybara di cho_v2.mp4' -> ('capybara-di-cho', 2); '20261118-152427_wangxiaomai-1.mp4' ->
    ('wangxiaomai-1', 1)."""
    base = os.path.basename((name or "").strip())
    stem, ext = os.path.splitext(base)
    if ext.lower() not in VIDEO_EXT:
        stem = base
    stem = QUEUE_PREFIX_RE.sub("", STAMP_RE.sub("", stem))
    s = slug(stem)
    m = VER_RE.search(s)
    ver = int(m.group(1)) if m else 1
    if m and m.start() > 0:
        s = s[:m.start()]
    return s[:KEY_MAX].strip("-"), max(ver, 1)


def canonical(key: str, ver: int, ext: str = ".mp4") -> str:
    ext = ext.lower() if ext.lower() in VIDEO_EXT else ".mp4"
    return f"{key}{f'-v{ver}' if ver > 1 else ''}{ext}"


# ---------- video da co cua 1 profile (theo file that, khong phu thuoc bo nho Muse / state bot) ----------

def _videos(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXT]


def known(queue: Path, key: str, exclude: Path | None = None) -> dict:
    """Cac ban cua khoa nay trong hang doi 1 profile: {"queue": [(ver, path)], "done": [...], "failed": [...],
    "other": [...] (lam_lai\\, thay_the\\ ...: khong dang)}. exclude: file vua tai ve (khong tinh chinh no)."""
    out = {"queue": [], "done": [], "failed": [], "other": []}
    if not key or not queue.is_dir():
        return out
    for f in _videos(queue):
        k, v = parse(f.name)
        if k == key and f != exclude:
            out["queue"].append((v, f))
    for sub in queue.iterdir():
        if not sub.is_dir():
            continue
        bucket = sub.name if sub.name in ("done", "failed") else "other"
        for f in _videos(sub):
            k, v = parse(f.name)
            if k == key:
                out[bucket].append((v, f))
    return out


def check(queue: Path, name: str, exclude: Path | None = None) -> dict:
    """Video ten `name` sap vao hang doi `queue` (thu muc cua 1 profile). Tra {"action", "key", "ver", "name",
    "old": [(ver, path)], "why"}:
      "new"      : khoa moi -> nhan, dat ten chuan
      "revision" : ban moi hon ban da co -> nhan; "old" = ban cu dang trong hang doi (bo di); "posted_ver" = ban cu da dang
      "bump"     : trung ten mot ban KHONG dang (lam lai / that bai / da thay) -> nhan nhu ban sua, so ban = cao nhat + 1
      "dup"      : trung ten video dang cho / da dang -> KHONG nhan
      "unknown"  : khong doc duoc ten -> nhan, khong kiem tra"""
    key, ver = parse(name)
    if not key:
        return {"action": "unknown", "key": "", "ver": 1, "name": name, "old": [], "why": ""}
    k = known(queue, key, exclude)
    live = k["queue"] + k["done"]  # dang cho / da dang
    top_live = max((v for v, _ in live), default=0)
    top_all = max([top_live] + [v for v, _ in k["failed"] + k["other"]])
    base = {"key": key, "old": [], "posted_ver": max((v for v, _ in k["done"]), default=0)}
    if top_live and ver <= top_live:
        where = "đã đăng" if any(v >= ver for v, _ in k["done"]) else "đang chờ đăng"
        return {**base, "action": "dup", "ver": ver, "name": canonical(key, ver),
                "suggest": canonical(key, top_all + 1), "why": f"trùng tên video {where} (bản v{top_live})"}
    if ver <= top_all:  # chi trung ban lam lai / that bai / da thay: nhan nhu ban sua moi
        ver = top_all + 1
        action = "bump"
    else:
        action = "revision" if top_all else "new"
    return {**base, "action": action, "ver": ver, "name": canonical(key, ver),
            "old": sorted([(v, p) for v, p in k["queue"] if v < ver], key=lambda x: x[0]), "why": ""}


def move_aside(video: Path, side: list[Path], why_dir: str = REPLACED_DIR) -> Path | None:
    """Chuyen video (va file di kem) sang <hang doi>\\<why_dir>\\ (khong dang). Tra duong dan moi / None."""
    dest = video.parent / why_dir
    dest.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    moved = None
    for f in (video, *side):
        if f.is_file():
            target = dest / f"{stamp}_{f.name}"
            os.replace(f, target)
            if f == video:
                moved = target
    return moved


def rename_with_side(video: Path, new_name: str, side: list[Path]) -> Path:
    """Doi ten video + file di kem cung stem (cover, bo dang bai...) sang ten chuan. Trung ten co san: giu nguyen."""
    new = video.with_name(new_name)
    if new == video or new.exists():
        return video
    old_stem, new_stem = video.stem, new.stem
    for f in side:
        if f.is_file() and f.name.startswith(old_stem):
            target = f.with_name(new_stem + f.name[len(old_stem):])
            if not target.exists():
                os.replace(f, target)
    os.replace(video, new)
    return new


# ---------- ban sua cho xoa bai cu ----------

def replace_path(video: Path) -> Path:
    return video.with_name(video.stem + REPLACE_SUFFIX)


def read_replace(path: Path) -> dict | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) and raw.get("key") else None


def write_replace(video: Path, data: dict) -> bool:
    """Ghi yeu cau xoa bai cu; True neu noi dung doi (bot can bao lai chu)."""
    path = replace_path(video)
    old = read_replace(path) or {}
    if old.get("old") == data.get("old") and old.get("ver") == data.get("ver"):
        return False
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps({**data, "at": time.strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    os.replace(tmp, path)
    return True


def load_removed(path: Path) -> list[dict]:
    """data\\removed_posts.json: [{"name": khoa, "ver", "hkey" (fb:<id> / tt:<user> / yt:<handle>), "at"}] = bai cu
    chu da xac nhan xoa tren kenh."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r for r in raw if isinstance(r, dict)] if isinstance(raw, list) else []


def add_removed(path: Path, rows: list[dict]) -> None:
    cur = load_removed(path)
    have = {(r.get("name"), r.get("ver"), r.get("hkey")) for r in cur}
    now = time.strftime("%Y-%m-%dT%H:%M")
    cur += [{**r, "at": now} for r in rows if (r.get("name"), r.get("ver"), r.get("hkey")) not in have]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def old_posts(history: list[dict], removed: list[dict], key: str, ver: int, hkeys: list[str]) -> list[dict]:
    """Bai ban cu (ver nho hon) cua khoa nay con tren cac kenh hkeys (chua xac nhan xoa)."""
    gone = {(r.get("name"), r.get("ver"), r.get("hkey")) for r in removed}
    out, seen = [], set()
    for h in history:
        hv = int(h.get("ver") or 1)
        ident = (h.get("name"), hv, h.get("key"))
        if (h.get("name") != key or hv >= ver or h.get("key") not in hkeys or ident in gone or ident in seen):
            continue
        seen.add(ident)
        out.append({"hkey": h["key"], "ver": hv, "at": h.get("at", ""), "url": h.get("url", ""),
                    "platform": h.get("platform", "")})
    return out


def same_posted(history: list[dict], key: str, ver: int, hkeys: list[str]) -> bool:
    """Ban nay (cung khoa, cung ban) da dang len 1 trong cac kenh hkeys."""
    return any(h.get("name") == key and int(h.get("ver") or 1) == ver and h.get("key") in hkeys for h in history)
