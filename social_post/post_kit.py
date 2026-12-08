# -*- coding: utf-8 -*-
"""
Bo dang bai (post kit) cua 1 video trong hang doi dang: tieu de, mo ta, hashtag, caption tung nen tang, 3 tieu de +
3 anh cover de thu nghiem. Do Muse lam: auto_post.py thay video chua co bo dang bai thi KHONG dang, ghi file yeu cau;
bot Telegram (muse_telebot.py) doc yeu cau, gui Muse (kem vai khung hinh cua video), nhan tra loi va ghi bo dang bai.
Dung chung cho social_post\\auto_post.py va muse_telebot\\muse_telebot.py (khong phu thuoc thu vien ngoai).

Canh video <stem>.mp4 trong social_queue\\<profile>\\:
  <stem>.post.json          bo dang bai {"kit_id", "topic", "title", "titles": [<=3], "description", "hashtags": [...],
                            "tiktok", "facebook", "source", "at"}
  <stem>.cover1.jpg .. 3    anh cover (YouTube: 1 anh = thumbnail, 2-3 anh = Thu nghiem A/B)
  <stem>.kit_request.json   yeu cau dang cho Muse {"kit_id", "video", "profile", "muse", "targets", "at"[, "redo"]}
                            (con file nay sau khi Muse da tra loi 1 phan: bot nho Muse BO SUNG dung phan thieu)
Bo dang bai DU (missing() rong) = tieu de + mo ta + hashtag + caption tung nen tang se dang + 3 cover. Chi bo du moi
duoc gui the duyet va duoc AutoPost dang.
  <stem>.review.json        video Muse gui link (bot tai ve): CHO CHU DUYET sau khi co bo dang bai {"rid", "profile",
                            "at"[, "card_at"]}. Con file nay thi auto_post.py KHONG dang; chu bam Duyet dang -> bot xoa.

Muse tra loi 1 khoi chu:
  POSTKIT <kit_id>
  {"title": "...", "titles": ["...", "...", "..."], "description": "...", "hashtags": ["#..."], "tiktok": "...",
   "facebook": "..."}
va 3 anh ten <kit_id>-a.jpg, <kit_id>-b.jpg, <kit_id>-c.jpg.
"""

import hashlib
import json
import re
import time
from pathlib import Path

KIT_SUFFIX = ".post.json"
REQUEST_SUFFIX = ".kit_request.json"
REVIEW_SUFFIX = ".review.json"
REPLACE_SUFFIX = ".replace.json"  # ban sua cho xoa bai cu (video_names.py)
MARK = "POSTKIT"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
COVER_RE = re.compile(r"\.cover\d+$", re.I)  # <stem>.coverN: anh cover di kem video, khong la bai rieng
TITLE_MAX, DESC_MAX, TIKTOK_MAX, FB_MAX = 100, 5000, 2200, 5000
TOPIC_MAX = 60  # chu de / tag cua video: Bang dang bai dang video cung chu de len cung kenh (post_routes.topics)
COVERS_WANTED = 3


def kit_path(video: Path) -> Path:
    return video.with_name(video.stem + KIT_SUFFIX)


def request_path(video: Path) -> Path:
    return video.with_name(video.stem + REQUEST_SUFFIX)


def review_path(video: Path) -> Path:
    return video.with_name(video.stem + REVIEW_SUFFIX)


def write_review(video: Path, data: dict) -> Path:
    """Danh dau video cho chu duyet (ghi de: cap nhat card_at...)."""
    path = review_path(video)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
    return path


def read_review(video: Path) -> dict | None:
    """Noi dung file cho duyet; None neu video khong cho duyet. File hong van tinh la dang cho duyet ({})."""
    path = review_path(video)
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def kit_id(video: Path) -> str:
    """Ma ngan, on dinh theo ten file: Muse dat ten anh theo ma nay (K + 6 ky tu)."""
    return "K" + hashlib.sha1(video.name.encode("utf-8")).hexdigest()[:6].upper()


def is_side_file(path: Path) -> bool:
    """File di kem video (cover / bo dang bai / yeu cau), khong phai 1 bai dang rieng."""
    name = path.name.lower()
    return bool(COVER_RE.search(path.stem)) or name.endswith((KIT_SUFFIX, REQUEST_SUFFIX, REVIEW_SUFFIX,
                                                              REPLACE_SUFFIX))


def covers(video: Path) -> list[Path]:
    """Anh cover cua video: <stem>.coverN.<anh>, toi da 3 anh so nho nhat."""
    found = [f for f in video.parent.glob(video.stem.replace("[", "[[]") + ".cover*")
             if f.suffix.lower() in IMAGE_EXT and COVER_RE.search(f.stem)]
    return sorted(found, key=lambda f: int(COVER_RE.search(f.stem).group(0)[6:]))[:COVERS_WANTED]


def side_files(video: Path) -> list[Path]:
    """Moi file di kem video (caption .txt, bo dang bai, yeu cau, cover) de chuyen cung video sang done\\ / failed\\."""
    return [p for p in (video.with_suffix(".txt"), kit_path(video), request_path(video), review_path(video),
                        video.with_name(video.stem + REPLACE_SUFFIX), *covers(video)) if p.is_file()]


def clear_kit(video: Path) -> None:
    """Xoa bo dang bai + cover cua video (chu yeu cau lam lai bo dang bai)."""
    for p in (kit_path(video), request_path(video), *covers(video)):
        p.unlink(missing_ok=True)


def _clean(text: object, limit: int) -> str:
    return str(text or "").replace("<", "").replace(">", "").strip()[:limit]


def normalize(raw: dict, partial: bool = False) -> dict | None:
    """Bo dang bai hop le (co tieu de + mo ta) hoac None. partial: nhan ca bo thieu (Muse gui bo sung tung phan),
    None chi khi khong co truong nao."""
    if not isinstance(raw, dict):
        return None
    title = _clean(raw.get("title"), TITLE_MAX)
    titles = [_clean(t, TITLE_MAX) for t in raw.get("titles") or [] if _clean(t, TITLE_MAX)]
    title = title or (titles[0] if titles else "")
    description = _clean(raw.get("description"), DESC_MAX)
    if title and title not in titles:
        titles.insert(0, title)
    tags = raw.get("hashtags") or []
    if isinstance(tags, str):
        tags = re.split(r"[\s,]+", tags)
    hashtags = []
    for t in tags:
        t = "#" + str(t).strip().lstrip("#").replace(" ", "")
        if len(t) > 1 and t not in hashtags:
            hashtags.append(t)
    kit = {"kit_id": str(raw.get("kit_id") or ""), "topic": _clean(raw.get("topic"), TOPIC_MAX),
           "title": title, "titles": titles[:3], "description": description,
           "hashtags": hashtags[:15], "tiktok": _clean(raw.get("tiktok"), TIKTOK_MAX),
           "facebook": _clean(raw.get("facebook"), FB_MAX)}
    if partial:
        return kit if any(kit[k] for k in ("title", "description", "hashtags", "tiktok", "facebook")) else None
    return kit if title and description else None


def merge(old: dict | None, new: dict) -> dict:
    """Bo dang bai cu + phan Muse gui bo sung: truong nao moi co thi thay, khong co thi giu cu."""
    out = dict(old or {})
    for k, v in new.items():
        if v or k not in out:
            out[k] = v
    if out.get("title") and out["title"] not in (out.get("titles") or []):
        out["titles"] = [out["title"], *(out.get("titles") or [])][:3]
    return out


MARK_RE = re.compile(MARK + r"[\s*_`'\"#:\-–—]*(K[0-9A-F]{6})?", re.I)  # Muse hay boc **POSTKIT** `K1A2B3C`
_LENIENT = json.JSONDecoder(strict=False)  # cho phep xuong dong that trong chuoi (Muse viet mo ta nhieu dong)


def decode_json(text: str, start: int = 0) -> dict | None:
    """JSON dau tien tu vi tri start; chiu duoc ngoac kep cong, dau phay thua, xuong dong trong chuoi."""
    i = text.find("{", start)
    if i < 0:
        return None
    chunk = text[i:]
    for fix in (lambda s: s,
                lambda s: s.replace("“", '"').replace("”", '"'),
                lambda s: re.sub(r",\s*([}\]])", r"\1", s.replace("“", '"').replace("”", '"'))):
        try:
            raw, _ = _LENIENT.raw_decode(fix(chunk))
        except ValueError:
            continue
        return raw if isinstance(raw, dict) else None
    return None


def parse_reply(text: str, partial: bool = False) -> dict | None:
    """Tim khoi 'POSTKIT <ma>' + JSON trong tin Muse. Tra ve bo dang bai (kem kit_id neu co) hoac None.
    partial: nhan ca khoi chi co vai truong (bo sung phan con thieu)."""
    for m in MARK_RE.finditer(text or ""):
        raw = decode_json(text, m.end())
        if raw is None:
            continue
        kit = normalize(raw, partial)
        if kit:
            kit["kit_id"] = (m.group(1) or kit["kit_id"] or "").upper()
            return kit
    return None


def _read_raw(video: Path) -> dict | None:
    try:
        raw = json.loads(kit_path(video).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) else None


def load_kit(video: Path, partial: bool = False) -> dict | None:
    """Bo dang bai cua video (co tieu de + mo ta); partial: ca bo con thieu (dang cho Muse bo sung)."""
    raw = _read_raw(video)
    kit = normalize(raw, partial) if raw else None
    if kit:
        kit["source"], kit["at"] = raw.get("source", ""), raw.get("at", "")
    return kit


# Bo dang bai DU = tieu de + mo ta + hashtag + caption tung nen tang se dang + 3 cover. Thieu bat ky phan nao: khong
# gui the duyet, AutoPost khong dang; bot nho Muse bo sung dung phan thieu.
PART_LABELS = {"title": "tiêu đề", "description": "mô tả", "hashtags": "hashtag", "tiktok": "caption TikTok",
               "facebook": "caption Facebook", "covers": "3 ảnh cover"}


def missing(video: Path, targets: list[str] | tuple = ()) -> list[str]:
    """Phan con thieu cua bo dang bai (khoa PART_LABELS; "covers" kem so: "covers:1/3"). Rong = du bo."""
    kit = load_kit(video, partial=True) or {}
    out = [k for k in ("title", "description", "hashtags") if not kit.get(k)]
    if "tiktok" in targets and not kit.get("tiktok"):
        out.append("tiktok")
    if "fanpage" in targets and not kit.get("facebook"):
        out.append("facebook")
    have = len(covers(video))
    if have < COVERS_WANTED:
        out.append(f"covers:{have}/{COVERS_WANTED}")
    return out


def missing_label(parts: list[str]) -> str:
    out = []
    for p in parts:
        key, _, n = p.partition(":")
        out.append(f"ảnh cover (mới có {n})" if key == "covers" and n else PART_LABELS.get(key, key))
    return ", ".join(out)


def missing_covers(video: Path) -> list[int]:
    """So thu tu cover (1..3) chua co."""
    have = set()
    for f in covers(video):
        have.add(int(COVER_RE.search(f.stem).group(0)[6:]))
    return [i for i in range(1, COVERS_WANTED + 1) if i not in have]


def save_kit(video: Path, kit: dict, source: str) -> Path:
    path = kit_path(video)
    data = {**kit, "kit_id": kit.get("kit_id") or kit_id(video), "source": source,
            "at": time.strftime("%Y-%m-%d %H:%M")}
    data.pop("partial", None)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
    return path


def cover_slot(name: str, kid: str) -> int | None:
    """So thu tu cover (1-3) theo ten anh Muse gui: '<kid>-a.jpg' / '<kid>_b.png' / '<kid>-cover-3.jpg'."""
    m = re.search(re.escape(kid) + r"[\s_\-.]*(?:cover)?[\s_\-.]*([abc123])\b", name or "", re.I)
    if not m:
        return None
    c = m.group(1).lower()
    return "abc".index(c) + 1 if c in "abc" else int(c)


def save_cover(video: Path, slot: int, data: bytes, ext: str) -> Path:
    ext = ext.lower() if ext.lower() in IMAGE_EXT else ".jpg"
    for old in video.parent.glob(video.stem.replace("[", "[[]") + f".cover{slot}.*"):
        old.unlink(missing_ok=True)
    path = video.with_name(f"{video.stem}.cover{slot}{ext}")
    path.write_bytes(data)
    return path


def write_request(video: Path, profile: str, targets: list[str], muse: str = "", redo: int = 0) -> Path:
    """redo: lan thu may chu yeu cau lam lai bo dang bai (0 = lan dau)."""
    path = request_path(video)
    if not path.exists():
        data = {"kit_id": kit_id(video), "video": str(video), "profile": profile, "muse": muse,
                "targets": targets, "at": time.strftime("%Y-%m-%d %H:%M")}
        if redo:
            data["redo"] = redo
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def read_request(path: Path) -> dict | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) and raw.get("kit_id") and raw.get("video") else None


def captions(kit: dict) -> dict:
    """Noi dung tung nen tang tu bo dang bai."""
    tags = " ".join(kit.get("hashtags") or [])
    desc = kit["description"] + (f"\n\n{tags}" if tags else "")
    return {
        "youtube_title": kit["title"],
        "youtube_description": desc,
        "tiktok": kit.get("tiktok") or (kit["title"] + (f" {tags}" if tags else "")),
        "facebook": kit.get("facebook") or f"{kit['title']}\n\n{desc}",
    }


# ---------- Loi moi dung bot (quang ba dich vu tao anh / video AI tren Telegram) gan cuoi moi bai dang ----------
# data/promo.json (tuy chon): {"enabled": true, "bot": "muse_tbot", "platforms": [...], "skip": ["fb:<id>", ...]}.
# Link moi kenh co ma nguon rieng (?start=src_<kenh>) de bot biet khach den tu kenh nao (khach.py rec["src"]).
PROMO_FILE = Path(__file__).resolve().parent / "data" / "promo.json"
PROMO_DEFAULTS = {"enabled": True, "bot": "muse_tbot", "platforms": ["youtube", "fanpage", "tiktok"], "skip": []}
PROMO_LIMITS = {"youtube": 5000, "fanpage": FB_MAX, "tiktok": TIKTOK_MAX}


def promo_config() -> dict:
    try:
        raw = json.loads(PROMO_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    return {**PROMO_DEFAULTS, **(raw if isinstance(raw, dict) else {})}


def promo_code(history_key: str) -> str:
    """'yt:tiemcuoi3d' -> 'yt_tiemcuoi3d' (tham so /start cua Telegram: chu, so, _ -, toi da 64 ky tu)."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", (history_key or "").replace(":", "_", 1))[:56]


def promo_line(platform: str, history_key: str = "", cfg: dict | None = None) -> str:
    cfg = cfg or promo_config()
    bot = cfg["bot"].lstrip("@")
    if platform == "tiktok":  # TikTok khong bam duoc link: ghi ten bot, KHONG co "@" (bat goi y mention, lech phim)
        return f"🎬 Video làm bằng AI, tự tạo miễn phí: tìm {bot} trên Telegram"
    link = f"https://t.me/{bot}" + (f"?start=src_{promo_code(history_key)}" if history_key else "")
    return (f"🎬 Video này làm bằng AI. Bạn muốn tự tạo ảnh / video AI, lồng tiếng hay chèn phụ đề cho video? "
            f"Nhắn bot Telegram, dùng thử miễn phí: {link}")


def with_promo(text: str, platform: str, history_key: str = "", cfg: dict | None = None) -> str:
    """Gan loi moi dung bot vao cuoi noi dung dang (khong vuot gioi han ky tu nen tang; tat / bo qua kenh -> giu nguyen)."""
    cfg = cfg or promo_config()
    if (not cfg.get("enabled") or platform not in cfg.get("platforms", []) or history_key in (cfg.get("skip") or [])
            or not text):
        return text
    line = promo_line(platform, history_key, cfg)
    if line in text:
        return text
    # TikTok: noi CUNG DONG. Caption 1 dong duoc chen bang insertText (on dinh); nhieu dong thi tiktok_post phai go
    # tung phim, Draft.js rot / dao ky tu -> 2026-11-20 17:00 hom-nay-lam-chieu-mat loi caption ca 3 lan.
    sep = " " if platform == "tiktok" and "\n" not in text.strip() else "\n\n"
    out = text.rstrip() + sep + line
    return out if len(out) <= PROMO_LIMITS.get(platform, 2000) else text


# ---------- Dong nhan AI cuoi moi caption AutoPost (2026-12-04, chu yeu cau) ----------
# Business Suite khong co nut nhan "Noi dung AI" -> ghi bang chu. data/ai_label.json (tuy chon):
# {"enabled": true, "text": "...", "platforms": [...], "skip": ["fb:<id>", "tt:<handle>", ...]}
AI_LABEL_FILE = Path(__file__).resolve().parent / "data" / "ai_label.json"
AI_LABEL_DEFAULTS = {"enabled": True, "text": "🤖 Video được tạo bằng AI",
                     "platforms": ["youtube", "fanpage", "tiktok"], "skip": []}
AI_SAID_RE = re.compile(r"(làm|tạo|tạo ra|sản xuất)\s+bằng\s+AI|AI[- ]generated|made with AI", re.I)


def ai_label_config() -> dict:
    try:
        raw = json.loads(AI_LABEL_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    return {**AI_LABEL_DEFAULTS, **(raw if isinstance(raw, dict) else {})}


def with_ai_label(text: str, platform: str, history_key: str = "", cfg: dict | None = None) -> str:
    """Gan dong nhan AI vao cuoi caption (da noi la video AI thi giu nguyen; khong vuot gioi han nen tang).
    TikTok: noi CUNG DONG khi caption 1 dong (xem with_promo: caption nhieu dong lam tiktok_post go loi)."""
    cfg = cfg or ai_label_config()
    line = (cfg.get("text") or "").strip()
    if (not cfg.get("enabled") or not line or platform not in cfg.get("platforms", [])
            or history_key in (cfg.get("skip") or []) or not text or AI_SAID_RE.search(text)):
        return text
    sep = " " if platform == "tiktok" and "\n" not in text.strip() else "\n\n"
    out = text.rstrip() + sep + line
    return out if len(out) <= PROMO_LIMITS.get(platform, 2000) else text


PLATFORM_NAMES = {"youtube": "YouTube", "fanpage": "Facebook", "tiktok": "TikTok"}
PLATFORM_ORDER = ("tiktok", "fanpage", "youtube")
JSON_TEMPLATE = ('{"topic": "...", "title": "...", "titles": ["...", "...", "..."], "description": "...", '
                 '"hashtags": ["#...", "#..."], "tiktok": "...", "facebook": "..."}')


def platforms_label(targets: list[str]) -> str:
    return ", ".join(PLATFORM_NAMES.get(t, t) for t in targets) or "mạng xã hội"


def _covers_spec(kid: str) -> str:
    return (f"3 ảnh cover khung 16:9, 1280x720, JPG hoặc PNG, mỗi ảnh dưới 2 MB, 3 hướng khác nhau rõ rệt để YouTube "
            f"thử nghiệm A/B (vd cận cảnh cảm xúc nhân vật / khoảnh khắc hoành tráng nhất / bí ẩn gây tò mò), dùng đúng "
            f"nhân vật và bối cảnh của video, chữ to dễ đọc trên điện thoại. Đặt tên file {kid}-a.jpg, {kid}-b.jpg, "
            f"{kid}-c.jpg và đính kèm ảnh trực tiếp trong chat.")


def _fields_spec() -> str:
    return ("- topic: CHỦ ĐỀ / tag của video, 2-5 từ (vd tên series, nhân vật chính hoặc mảng nội dung). Video cùng "
            "chủ đề phải ghi ĐÚNG y hệt chữ đã dùng: chủ dùng chủ đề để chọn kênh đăng; chỉ đặt chủ đề mới khi video "
            "thuộc mảng nội dung mới\n"
            f"- title: tiêu đề YouTube chính (dưới {TITLE_MAX} ký tự, gây tò mò); titles: 3 tiêu đề khác nhau để thử "
            "nghiệm, tiêu đề đầu = title\n"
            "- description: mô tả YouTube 2-4 câu; hashtags: 3-8 hashtag (BẮT BUỘC, không để trống)\n"
            "- tiktok: caption TikTok ngắn kèm hashtag (dưới 300 ký tự)\n"
            "- facebook: nội dung bài đăng Facebook\n"
            "Mọi trường đều BẮT BUỘC; thiếu trường nào hoặc thiếu ảnh cover nào thì bài KHÔNG được gửi chủ duyệt.\n")


def prompt_fill(kid: str, video_name: str, parts: list[str], slots: list[int]) -> str:
    """Nho Muse gui BO SUNG phan con thieu cua bo dang bai (da co mot phan). slots: so cover (1-3) con thieu."""
    letters = [f"{kid}-{'abc'[i - 1]}.jpg" for i in slots]
    text_parts = [p for p in parts if not p.startswith("covers")]
    lines = [f"{MARK} {kid} — Bộ đăng bài của video \"{video_name}\" còn THIẾU: {missing_label(parts)}. Bài chỉ được "
             f"gửi chủ duyệt khi đủ tiêu đề, caption, hashtag và 3 ảnh cover. Gửi bổ sung ngay, trong cùng một lượt:"]
    if letters:
        lines.append(f"- {len(letters)} ảnh cover còn thiếu, đặt tên đúng {', '.join(letters)} (16:9, 1280x720, đúng "
                     f"nhân vật / bối cảnh video, khác các cover đã gửi), đính kèm trực tiếp trong chat.")
    if text_parts:
        keys = ", ".join(f'"{k}"' for k in text_parts)
        lines.append(f"- Khối chữ dòng đầu \"{MARK} {kid}\", ngay sau là JSON hợp lệ chứa {keys} (có thể gửi lại cả "
                     f"bộ):\n{MARK} {kid}\n{JSON_TEMPLATE}")
    return "\n".join(lines)


def topics_note(topics: list[str]) -> str:
    """Nhac Muse dung lai dung chu de da co."""
    if not topics:
        return ""
    return ("Chủ đề (topic) đã dùng: " + "; ".join(f'"{t}"' for t in topics[:20]) + ". Video thuộc chủ đề nào thì ghi "
            "đúng y hệt chủ đề đó; khác hẳn thì đặt chủ đề mới. ")


def prompt(kid: str, video_name: str, duration: str, frames: int, targets: list[str], lang: str = "",
           extra: str = "", remembered: bool = False, topics: list[str] | None = None) -> str:
    """Yeu cau Muse lam bo dang bai cho 1 video. remembered: Muse da luu quy tac bo dang bai vao bo nho dai han
    (memory_rule) -> nhac ngan, van ghi dinh dang khoi POSTKIT (bot can doc dung). topics: chu de da dung (nhan)."""
    head = (f"Chuẩn bị đăng video \"{video_name}\"{f' ({duration})' if duration else ''} lên {platforms_label(targets)}. "
            + (f"{extra} " if extra else "")
            + topics_note(topics or [])
            + (f"Ảnh đính kèm là {frames} khung hình trích từ video. " if frames else ""))
    block = f"{MARK} {kid}\n{JSON_TEMPLATE}\n"
    if remembered:
        return (f"{MARK} {kid} — {head}Làm bộ đăng bài cho video này theo quy tắc bộ đăng bài trong bộ nhớ dài hạn: "
                f"3 ảnh cover {kid}-a.jpg, {kid}-b.jpg, {kid}-c.jpg (16:9, 1280x720) + khối chữ:\n\n{block}\n"
                + (f"Viết chữ bằng {lang}. " if lang else "")
                + "Gửi khối chữ và 3 ảnh trong cùng lượt trả lời.")
    return (
        head + "Hãy làm bộ đăng bài cho video này:\n\n"
        f"1. {_covers_spec(kid)}\n"
        f"2. Một khối chữ đúng định dạng dưới đây (giữ nguyên dòng {MARK} {kid}, JSON hợp lệ):\n\n"
        f"{block}\n"
        + _fields_spec()
        + (f"Viết chữ bằng {lang}.\n" if lang else "")
        + "\nGửi khối chữ và 3 ảnh trong cùng lượt trả lời."
    )


# ---------- Bo nho dai han cua Muse: quy tac bo dang bai ----------
# Bot gui 1 lan vao bo nho dai han cua Muse nao se duoc nho lam bo dang bai (profile tick "Tu dong dang" + Muse lam
# video cho doi co dang video), gui lai khi doi nen tang / kenh, sau khi reset Muse; bo tick het thi nhan Muse bo quy tac.
MEMORY_VERSION = "v2"  # v2: them "topic" (chu de / tag) vao khoi POSTKIT


def memory_sig(targets: list[str], channels: list[str]) -> str:
    """Chu ky quy tac da gui; "" = khong can quy tac (khong dang tu dong)."""
    return json.dumps([MEMORY_VERSION, list(targets), list(channels)], ensure_ascii=False) if targets else ""


def memory_rule(targets: list[str], channels: list[str]) -> str:
    """Tin cap nhat bo nho dai han: quy tac bo dang bai (tieu de, mo ta, hashtag, 3 cover) cho cac nen tang targets.
    channels: mo ta kenh se dang (vd 'YouTube @Kenh', 'Trang Facebook "Ten"') de Muse viet dung giong kenh."""
    where = platforms_label(targets)
    lines = "\n".join(f"- {c}" for c in channels)
    return (
        "Cập nhật bộ nhớ dài hạn (thiết lập cố định của chủ, áp dụng từ giờ, thay cho quy tắc bộ đăng bài trước đó):\n\n"
        f"Chủ đã bật TỰ ĐỘNG ĐĂNG video lên {where}. Video chỉ được đăng khi có BỘ ĐĂNG BÀI do bạn làm: tiêu đề, "
        "mô tả, hashtag, caption từng nền tảng và 3 ảnh cover.\n"
        + (f"Kênh sẽ đăng:\n{lines}\n" if lines else "")
        + f"\nMỗi khi bot gửi tin có dòng \"{MARK} <mã>\" (mã dạng K + 6 ký tự, kèm vài khung hình của video), trả lời "
        "trong CÙNG MỘT lượt gồm:\n"
        f"1. {_covers_spec('<mã>')}\n"
        f"2. Một khối chữ, dòng đầu giữ nguyên \"{MARK} <mã>\", ngay sau là JSON hợp lệ (không bọc trong ``` và không "
        f"thêm chữ vào giữa):\n{MARK} <mã>\n{JSON_TEMPLATE}\n"
        + _fields_spec()
        + "Nội dung phải đúng nhân vật, bối cảnh, ngôn ngữ của video; không hứa hẹn sai sự thật, không giật tít gây "
        "hiểu lầm. Không tự làm bộ đăng bài khi chưa có yêu cầu kèm mã.\n\n"
        "Lưu quy tắc trên vào bộ nhớ dài hạn. Trả lời ngắn: xác nhận đã lưu."
    )


def memory_off() -> str:
    return ("Cập nhật bộ nhớ dài hạn: chủ đã TẮT tự động đăng video. Bỏ quy tắc bộ đăng bài (" + MARK + ") khỏi bộ nhớ "
            "dài hạn; chỉ làm tiêu đề, mô tả, cover khi chủ hoặc bot yêu cầu trực tiếp.\n\nTrả lời ngắn: xác nhận đã lưu.")
