# -*- coding: utf-8 -*-
"""
Xuong phim (studio, 2026-12-04): doi Muse san xuat PHIM NGAN dien anh theo day chuyen co dinh. Bot la nha san xuat:
tu chuyen viec + file + kich ban giua cac khau, Muse chi lam dung khau cua minh.

Bat bang file studio.json (canh muse_team.json; file rieng de dashboard FoxProfile luu doi khong lam mat), theo ma
doi, cho doi o che do "chief" (chi huy = DAO DIEN, o muc General). Khoi "studio" trong muse_team.json (neu co) duoc uu
tien:
    {"default": {"on": true, "storyboard": "Muse9", "camera": "Muse4", "editor": "Muse8", "qa": "Muse9",
               "lang": "en", "shape": "doc", "seconds": 75, "gate_script": true, "gate_final": true,
               "final_pass": 9, "titles": {"Muse3": "🎬 Muse3 · Đạo diễn", ...}}}

Day chuyen 1 du an (ma P1, P2... trong state["projects"]):
  1. kichban    -> dao dien (chi huy)   : ho so phim + kich ban song ngu + anh thiet ke nhan vat. CHU duyet (nut).
  2. storyboard -> storyboard (Muse9)    : moi CANH 1 phan (bang shot + anh khung dau tung shot). DAO DIEN cham.
  3. quay       -> camera (Muse4)        : moi CANH 1 doan video (tao tu anh khung dau). DAO DIEN cham tung doan;
                                           du doan dat bot noi thanh BAN DUNG THO.
  4. dung       -> editor (Muse8)        : dung, mau, am thanh, THUYET MINH + PHU DE tieng Viet. QA (Muse9) cham,
                                           dat tu final_pass. Roi CHU duyet ban cuoi -> dang.
Viec cua du an: task["project"] = "P1", task["pstage"] = khau, task["review"] = "owner" | "chief" | <profile>.
Module nay chi co logic + noi dung chu (khong goi Telegram / Muse); muse_telebot.py lo phan chay.
"""

import json
import re
import time
import unicodedata
from pathlib import Path

FILE = Path(__file__).resolve().parent / "studio.json"
_file_cache = {"key": None, "data": {}}

STAGES = ("kichban", "storyboard", "quay", "dung")
STAGE_LABEL = {"kichban": "Kịch bản & nhân vật", "storyboard": "Storyboard", "quay": "Quay",
               "dung": "Dựng · âm thanh · thuyết minh & phụ đề"}
STAGE_ROLE = {"kichban": "director", "storyboard": "storyboard", "quay": "camera", "dung": "editor"}
ROLE_LABEL = {"director": "Đạo diễn – Biên kịch", "storyboard": "Storyboard", "camera": "Quay phim",
              "editor": "Dựng phim & Âm thanh", "qa": "QA cuối"}
ROLE_KEYS = ("storyboard", "camera", "editor", "qa")

LANGS = {"en": "tiếng Anh", "zh": "tiếng Trung (Quan thoại)"}
LANG_WORDS = {"en": ("en", "anh", "tienganh", "english", "eng"),
              "zh": ("zh", "cn", "trung", "tiengtrung", "chinese", "hoa", "tienghoa", "quanthoai")}
SHAPES = {"doc": {"label": "dọc 9:16", "ratio": "9:16", "size": "1080x1920", "shape": "dọc"},
          "ngang": {"label": "ngang 16:9", "ratio": "16:9", "size": "1920x1080", "shape": "ngang"}}
SHAPE_WORDS = {"doc": ("doc", "9:16", "916", "vertical", "dung"), "ngang": ("ngang", "16:9", "169", "horizontal")}
DEFAULTS = {"lang": "en", "shape": "doc", "seconds": 75, "gate_script": True, "gate_final": True, "final_pass": 9}
MIN_SECONDS, MAX_SECONDS = 30, 180
MIN_SCENES, MAX_SCENES, DEFAULT_SCENES = 2, 6, 4
SCRIPT_MAX = 12000            # ho so phim / kich ban gui kem cac khau sau
SHOTS_MAX = 4000              # bang shot 1 canh gui kem khau quay
BRIEF_MAX = 1500
REPORT_KEEP = 16000           # chu Muse viet cho 1 viec du an (ho so phim dai hon viec thuong)
FILE_MAX_BYTES = 300 * 1024 * 1024
FILE_CAP = {"kichban": 10, "storyboard": 8, "quay": 4, "dung": 4}  # file giu cho 1 luot nop
REF_MAX = 10                  # file tham chieu gui kem 1 tin giao viec
REPORT_FILES_MAX = 10         # file gui kem 1 bao cao cho nguoi cham
SHEETS_IN_DESIGN = 4          # anh thiet ke nhan vat / boi canh kem khau sau (toi da)
TEXT_EXT = {".md", ".txt", ".srt", ".vtt", ".json", ".csv"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
PROJECTS_KEEP = 30
OPEN = ("chay", "cho_chu")
STATUS_LABEL = {"chay": "đang làm", "cho_chu": "chờ chủ duyệt bản cuối", "xong": "xong", "bo": "đã bỏ",
                "dung": "dừng (chờ chủ xem)"}
PROJECT_RE = re.compile(r"^\s*P\s*(\d{1,5})\s*$", re.IGNORECASE)
CHIEF_VERBS = ("phim",)


def plain(text):
    """Chu thuong khong dau, bo khoang trang (so khop tu khoa tieng Viet)."""
    text = unicodedata.normalize("NFD", str(text or "").lower()).replace("đ", "d")
    return "".join(c for c in text if c.isalnum() or c == ":")


def load_file():
    """studio.json -> {ma doi: cai dat xuong phim} (doc lai khi file doi; loi / khong co -> {})."""
    try:
        stat = FILE.stat()
    except OSError:
        return {}
    key = (str(FILE), stat.st_mtime_ns, stat.st_size)
    if _file_cache["key"] != key:
        try:
            data = json.loads(FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        _file_cache.update(key=key, data=data if isinstance(data, dict) else {})
    return _file_cache["data"]


def _bool(raw, default):
    return default if raw is None else bool(raw)


def config(raw, chief):
    """Cai dat xuong phim cua doi ({} = doi khong phai xuong phim). Chi bat khi co chi huy (= dao dien)."""
    if not isinstance(raw, dict) or not raw.get("on") or not chief:
        return {}
    out = {"on": True, "director": chief}
    for key in ROLE_KEYS:
        out[key] = str(raw.get(key) or "").strip()
    out["qa"] = out["qa"] or out["storyboard"]
    out["lang"] = raw.get("lang") if raw.get("lang") in LANGS else DEFAULTS["lang"]
    out["shape"] = raw.get("shape") if raw.get("shape") in SHAPES else DEFAULTS["shape"]
    out["seconds"] = clamp_seconds(raw.get("seconds"))
    out["gate_script"] = _bool(raw.get("gate_script"), DEFAULTS["gate_script"])
    out["gate_final"] = _bool(raw.get("gate_final"), DEFAULTS["gate_final"])
    try:
        out["final_pass"] = min(10, max(1, int(raw.get("final_pass") or DEFAULTS["final_pass"])))
    except (TypeError, ValueError):
        out["final_pass"] = DEFAULTS["final_pass"]
    titles = raw.get("titles") if isinstance(raw.get("titles"), dict) else {}
    out["titles"] = {str(k).strip(): " ".join(str(v).split())[:120] for k, v in titles.items()
                     if str(k).strip() and str(v).strip()}
    return out


def clamp_seconds(raw):
    try:
        value = int(float(raw))
    except (TypeError, ValueError):
        return DEFAULTS["seconds"]
    return min(MAX_SECONDS, max(MIN_SECONDS, value))


def stage_owner(cfg, stage):
    """Muse lam khau stage."""
    return cfg.get(STAGE_ROLE[stage], "") if cfg else ""


def stage_reviewer(cfg, stage):
    """Ai cham khau stage: "owner" (chu bam nut), "chief" (dao dien), ten Muse (QA) hoac "auto" (bot tu cho dat)."""
    if stage == "kichban":
        return "owner" if cfg.get("gate_script", True) else "auto"
    if stage == "dung":
        return cfg.get("qa") or "chief"
    return "chief"


def members(cfg):
    """Muse thanh vien cua xuong (khong tinh dao dien), theo thu tu khau."""
    out = []
    for key in ROLE_KEYS:
        name = cfg.get(key)
        if name and name != cfg.get("director") and name not in out:
            out.append(name)
    return out


def roles_of(cfg, profile):
    """Vai cua 1 Muse trong xuong (co the 2 vai, vd Storyboard + QA)."""
    out = [ROLE_LABEL["director"]] if profile == cfg.get("director") else []
    out += [ROLE_LABEL[key] for key in ROLE_KEYS if cfg.get(key) == profile]
    return out


def topic_title(cfg, profile):
    """Ten topic Telegram cua Muse trong xuong (titles), "" = giu ten profile."""
    return (cfg or {}).get("titles", {}).get(profile, "") if cfg else ""


def project_id(raw):
    m = PROJECT_RE.match(raw or "")
    return f"P{int(m.group(1))}" if m else None


def parse_new(text, cfg):
    """'Ý tưởng... | en | dọc | 90 giây' (thu tu tuy y) -> {"brief", "lang", "shape", "seconds"}. Phan khong phai
    ngon ngu / khung / so giay la tom tat y tuong. Thieu thi lay mac dinh cua xuong."""
    spec = {"lang": cfg.get("lang", DEFAULTS["lang"]), "shape": cfg.get("shape", DEFAULTS["shape"]),
            "seconds": cfg.get("seconds", DEFAULTS["seconds"])}
    brief = []
    for part in re.split(r"\s*\|\s*", str(text or "").strip()):
        if not part:
            continue
        key = plain(part)
        lang = next((code for code, words in LANG_WORDS.items() if key in words or key in {f"tieng{w}" for w in words}),
                    None)
        shape = next((code for code, words in SHAPE_WORDS.items() if key in words or key in {f"khung{w}" for w in words}),
                     None)
        secs = re.fullmatch(r"(\d{2,3})\s*(s|giây|giay|sec|seconds?)?", part.strip(), re.IGNORECASE)
        mins = re.fullmatch(r"(\d(?:[.,]\d)?)\s*(phút|phut|p|min|minutes?)", part.strip(), re.IGNORECASE)
        if lang:
            spec["lang"] = lang
        elif shape:
            spec["shape"] = shape
        elif secs:
            spec["seconds"] = clamp_seconds(secs.group(1))
        elif mins:
            spec["seconds"] = clamp_seconds(float(mins.group(1).replace(",", ".")) * 60)
        else:
            brief.append(part)
    spec["brief"] = " | ".join(brief).strip()[:BRIEF_MAX]
    return spec


def new_project(state, spec, by="chủ"):
    """Them du an moi vao state["projects"] (ma P1, P2...). Tra ve du an."""
    projects = state.setdefault("projects", {})
    state["project_seq"] = state.get("project_seq", 0) + 1
    pid = f"P{state['project_seq']}"
    now = time.time()
    projects[pid] = {"id": pid, "brief": spec["brief"], "lang": spec["lang"], "shape": spec["shape"],
                     "seconds": spec["seconds"], "title": "", "scenes": 0, "status": "chay", "stage": "kichban",
                     "tasks": {}, "script": "", "script_v": 0, "shots": {}, "rough": "", "final": "", "finals": [],
                     "notes": [], "by": by, "created": now, "updated": now}
    if len(projects) > PROJECTS_KEEP:
        for old in sorted(projects.values(), key=lambda p: p["updated"]):
            if len(projects) <= PROJECTS_KEEP:
                break
            if old["status"] not in OPEN:
                projects.pop(old["id"])
    return projects[pid]


def spec_line(p):
    shape = SHAPES[p["shape"]]
    return (f"Dự án {p['id']}" + (f" «{p['title']}»" if p.get("title") else "")
            + f" · thoại gốc {LANGS[p['lang']]} · khung {shape['label']} ({shape['size']}) · dài mục tiêu khoảng "
              f"{p['seconds']} giây" + (f" · {p['scenes']} cảnh" if p.get("scenes") else ""))


# ---------- ho so phim (khau 1) ----------

_META = {"title": ("tenphim", "ten", "title"), "scenes": ("socanh", "canh", "scenes"),
         "seconds": ("thoiluong", "dodai", "duration")}


def script_meta(text):
    """Doc 3 dong dau ho so phim: TÊN PHIM / SỐ CẢNH / THỜI LƯỢNG -> {"title", "scenes", "seconds"} (thieu = rong)."""
    out = {"title": "", "scenes": 0, "seconds": 0}
    for line in str(text or "").splitlines():
        clean = re.sub(r"^[\s\-•*>#]+", "", line).replace("**", "").strip()
        head, sep, value = clean.partition(":")
        if not sep or not value.strip():
            continue
        key = plain(head)
        for field, names in _META.items():
            if key in names and not out[field]:
                if field == "title":
                    out["title"] = " ".join(value.split())[:120]
                else:
                    m = re.search(r"\d{1,3}", value)
                    if m:
                        out[field] = int(m.group(0))
    if out["scenes"]:
        out["scenes"] = min(MAX_SCENES, max(MIN_SCENES, out["scenes"]))
    if out["seconds"]:
        out["seconds"] = clamp_seconds(out["seconds"])
    return out


def read_text_files(files, limit=SCRIPT_MAX):
    """Noi dung cac file chu (.md / .txt / .srt...) Muse nop kem (vd kich ban day du)."""
    parts = []
    for f in files or []:
        path = Path(f)
        if path.suffix.lower() in TEXT_EXT and path.is_file():
            try:
                parts.append(path.read_text(encoding="utf-8", errors="replace").strip())
            except OSError:
                continue
    return "\n\n".join(x for x in parts if x)[:limit]


def script_from(task):
    """Ho so phim cua khau 1 da dat: file chu Muse nop (neu co, day du hon) + chu trong bao cao."""
    report = "\n\n".join(task.get("passed_report") or task.get("report") or []).strip()
    files = read_text_files(task.get("passed_files") or task.get("files"))
    text = (files + "\n\n" + report).strip() if files and len(files) > 200 else report
    return text[:SCRIPT_MAX]


def images(files):
    return [f for f in files or [] if Path(f).suffix.lower() in IMAGE_EXT and Path(f).is_file()]


def is_video(path):
    return Path(path).suffix.lower() in {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}


# ---------- loi giao tung khau ----------

ORIGINAL_RULE = ("Truyện, nhân vật, bối cảnh phải NGUYÊN BẢN: không dùng người thật / người nổi tiếng, nhân vật hay "
                 "thương hiệu có bản quyền, logo; không nội dung nhạy cảm (máu me, gợi dục, trẻ em gặp nguy, chính trị).")


def kichban_text(p, note=""):
    shape = SHAPES[p["shape"]]
    lang = LANGS[p["lang"]]
    return (
        f"{spec_line(p)}.\nÝ TƯỞNG CỦA CHỦ: {p['brief'] or '(chủ chưa ghi, bạn tự đề xuất 1 ý tưởng hay nhất)'}\n"
        + (f"GÓP Ý THÊM: {note}\n" if note else "")
        + "\nKHÂU 1 — HỒ SƠ PHIM (bạn là đạo diễn – biên kịch). Viết TOÀN BỘ trong 1 tin trả lời, đúng khung sau "
        "(3 dòng đầu bot đọc tự động, ghi đúng chữ):\n"
        "TÊN PHIM: <tên tiếng Việt> / <tên gốc " + ("tiếng Anh" if p["lang"] == "en" else "tiếng Trung") + ">\n"
        f"SỐ CẢNH: <{MIN_SCENES}–{MAX_SCENES}>\n"
        f"THỜI LƯỢNG: <tổng số giây, khoảng {p['seconds']}>\n"
        "1. LOGLINE 1 câu + tóm tắt 3 hồi (mở đầu có hook trong 3 giây đầu – xung đột leo thang – twist / kết "
        "đọng cảm xúc). Thể loại, cảm xúc chủ đạo, khán giả.\n"
        f"2. STYLE BIBLE: khung {shape['label']}; bảng màu 3–5 màu; ánh sáng (giờ trong ngày, hướng, tương phản); "
        "ống kính (vd 35 mm toàn cảnh, 85 mm cận mặt), độ sâu trường ảnh; chất phim (grain nhẹ, kiểu grade); 1–2 phim "
        "tham khảo về KHÔNG KHÍ (không sao chép).\n"
        "3. NHÂN VẬT (tối đa 3 chính): tên, tuổi, ngoại hình chi tiết (mặt, tóc, vóc người), TRANG PHỤC CỐ ĐỊNH (đổi "
        f"trang phục thì ghi cảnh nào), tính cách, GIỌNG GỐC {lang} (giới, tuổi, chất giọng) + GIỌNG THUYẾT MINH tiếng "
        "Việt gợi ý.\n"
        "4. BỐI CẢNH (tối đa 3): mô tả cố định (không gian, đồ vật chính, màu, ánh sáng).\n"
        "5. KỊCH BẢN PHÂN CẢNH: mỗi CẢNH: số cảnh, bối cảnh, mốc giây (bắt đầu–kết thúc, mỗi cảnh 10–30 giây), diễn "
        "biến từng nhịp (hành động nhìn thấy được, biểu cảm). Mỗi câu thoại 2 dòng: [Tên nhân vật – cảm xúc] thoại gốc "
        f"{lang} NGUYÊN VĂN / bản dịch tiếng Việt tự nhiên (đúng xưng hô; dùng cho thuyết minh + phụ đề). Thoại gốc "
        "ngắn: tối đa 12 từ tiếng Anh hoặc 15 chữ Hán mỗi câu, nói trong 8 giây (để máy quay AI khớp miệng).\n"
        "6. ÂM NHẠC & ÂM THANH: mood nhạc, nhạc cụ, chỗ cao trào; tiếng nền từng bối cảnh.\n"
        "ẢNH BẮT BUỘC (đính kèm, tối đa 8): mỗi nhân vật chính 1 ẢNH THIẾT KẾ NHÂN VẬT — khung ngang, nền trơn sáng, "
        "trong cùng 1 ảnh: toàn thân chính diện + cận mặt chính diện + cận mặt 3/4, đúng trang phục cố định, ảnh chân "
        "thực kiểu điện ảnh, không chữ; + mỗi bối cảnh chính 1 ẢNH CONCEPT đúng ánh sáng / bảng màu style bible. Mỗi ảnh "
        "ghi 1 dòng: ảnh này là ai / bối cảnh nào. Các khâu sau dựng MỌI hình từ các ảnh này, nên mặt phải rõ, đẹp, "
        "dễ nhận ra.\n"
        "GIỚI HẠN ĐỂ AI QUAY ĐƯỢC: tối đa 3 nhân vật chính, 3 bối cảnh; tránh đám đông, chữ dài trên màn hình, hát, "
        "đánh nhau / hành động nhanh, chạm tay phức tạp, động vật nói. " + ORIGINAL_RULE
        + "\nChủ duyệt hồ sơ này bằng nút trên Telegram trước khi bot chuyển sang storyboard.")


def storyboard_text(p):
    shape = SHAPES[p["shape"]]
    n = p.get("scenes") or DEFAULT_SCENES
    return (
        f"{spec_line(p)}.\nKHÂU 2 — STORYBOARD. Bot đính kèm HỒ SƠ PHIM đã chủ duyệt (kịch bản song ngữ, style "
        f"bible) + ảnh thiết kế nhân vật / bối cảnh. Phim có {n} cảnh: mỗi lần chỉ làm 1 CẢNH, nộp rồi dừng chờ đạo "
        "diễn chấm; đạt thì bot báo làm cảnh tiếp.\n"
        "Mỗi cảnh nộp:\n"
        "1. BẢNG SHOT: chia cảnh thành 2–6 shot, mỗi shot 3–8 giây, 1 hành động / 1 câu thoại chính. Mỗi shot 1 dòng: "
        "Shot <cảnh>.<số> | giây (bắt đầu–kết thúc trong phim) | cỡ cảnh (toàn / trung / cận / đặc tả) | góc máy + "
        "ống kính (mm) | chuyển động máy (đứng yên / dolly in / pan / tracking / handheld...) | hành động + biểu cảm | "
        f"thoại gốc {LANGS[p['lang']]} nguyên văn + dịch Việt (nếu có) | âm thanh, SFX | chuyển cảnh.\n"
        f"2. ẢNH KHUNG ĐẦU từng shot (đúng thứ tự shot), khung {shape['label']} {shape['size']}: tạo bằng CHỈNH SỬA ảnh "
        "thiết kế nhân vật / concept bối cảnh bot đính kèm (giữ nguyên mặt, tóc, trang phục, vóc người), đúng ánh "
        "sáng và bảng màu style bible, ảnh chân thực điện ảnh, rõ mặt, đúng tư thế BẮT ĐẦU hành động của shot, không "
        "chữ / logo / watermark. Muse quay sẽ tạo video TỪ chính ảnh này. Mỗi ảnh ghi 1 dòng \"Shot x.y: ...\".\n"
        "Ngôn ngữ điện ảnh: mở cảnh bằng establishing shot; đa dạng cỡ cảnh, không 2 shot liền cùng cỡ + góc; giữ trục "
        "180°; eyeline match; cận mặt ở khoảnh khắc cảm xúc; bố cục 1/3, chừa khoảng nhìn; chuyển động máy có lý do. "
        "Tự so các ảnh với ảnh thiết kế trước khi nộp (mặt, tóc, trang phục, đạo cụ, ánh sáng giữa các shot).")


def quay_text(p):
    shape = SHAPES[p["shape"]]
    n = p.get("scenes") or DEFAULT_SCENES
    lang = LANGS[p["lang"]]
    return (
        f"{spec_line(p)}.\nKHÂU 3 — QUAY (tạo video). Phim có {n} cảnh: mỗi lần quay 1 CẢNH = 1 file video, nộp rồi "
        "dừng chờ đạo diễn chấm; đạt thì bot báo quay cảnh tiếp. Bot đính kèm cho mỗi cảnh: ẢNH KHUNG ĐẦU từng shot "
        "(storyboard đã duyệt), BẢNG SHOT của cảnh, ảnh thiết kế nhân vật, hồ sơ phim; từ cảnh 2 kèm khung hình cuối "
        "của cảnh trước để nối liền.\n"
        "Cách quay:\n"
        "- Mỗi shot tạo TỪ ảnh khung đầu của shot đó (image-to-video), đúng chuyển động máy, hành động, thời lượng "
        "trong bảng shot. Không tạo nhân vật từ chữ, không đổi mặt / tóc / trang phục / bối cảnh / ánh sáng.\n"
        f"- Thoại: nhân vật nói ĐÚNG NGUYÊN VĂN thoại gốc {lang}, khớp miệng, mỗi nhân vật 1 giọng cố định suốt phim "
        "(lưu thiết lập giọng vào bộ nhớ theo mã dự án). Có tiếng nền + tiếng động tự nhiên.\n"
        "- KHÔNG nhạc nền, KHÔNG phụ đề, KHÔNG chữ / logo / watermark, KHÔNG cover: khâu dựng làm sau.\n"
        "- Mỗi shot tạo ít nhất 2 bản nếu công cụ cho phép, chọn bản tốt nhất: mặt giống ảnh thiết kế, tay / ngón / "
        "mắt không méo, chuyển động vật lý tự nhiên, không nháy hình, prompt có \"cinematic, natural skin texture, "
        "shallow depth of field, subtle film grain\".\n"
        "- Ghép các shot của cảnh đúng thứ tự thành 1 video: cắt gọn đầu / cuối, cắt theo hành động, không khung đen / "
        f"trắng, không mờ dần. Khung {shape['label']} tối thiểu {shape['size']}, 24–30 fps, H.264 + AAC.\n"
        "- Xem lại mỗi giây 1 khung trước khi nộp: lệch mặt hoặc méo hình thì tạo lại shot đó.\n"
        "Nộp: ĐÍNH KÈM 1 file video của cảnh + danh sách mốc giây từng shot trong file + shot nào khác storyboard và "
        "vì sao.")


def dung_text(p, rough_line="", note=""):
    shape = SHAPES[p["shape"]]
    lang = LANGS[p["lang"]]
    return (
        f"{spec_line(p)}.\nKHÂU 4 — HẬU KỲ: DỰNG, MÀU, ÂM THANH, THUYẾT MINH + PHỤ ĐỀ TIẾNG VIỆT. Bot đính kèm BẢN "
        f"DỰNG THÔ (các cảnh đạo diễn đã duyệt, nối đúng thứ tự, thoại gốc {lang}, chưa nhạc / phụ đề)"
        + (f" — {rough_line}" if rough_line else "") + ", hồ sơ phim (kịch bản song ngữ) và bảng shot.\n"
        + (f"GÓP Ý PHẢI SỬA: {note}\n" if note else "")
        + "Làm BẢN PHÁT HÀNH có thuyết minh + phụ đề tiếng Việt:\n"
        "1. DỰNG: tinh nhịp (bỏ khoảng chết, giữ phản ứng nhân vật), J-cut / L-cut ở thoại, nhịp nhanh dần tới cao "
        "trào; giữ đúng nội dung và thứ tự kịch bản; không khung đen / trắng; chuyển cảnh cắt thẳng hoặc match cut.\n"
        "2. MÀU: grade đồng nhất cả phim theo style bible, khớp màu giữa các shot, da người tự nhiên; grain / vignette "
        "nhẹ nếu hợp.\n"
        "3. ÂM THANH: lọc ồn; ambience + foley + SFX theo bảng shot; nhạc nền tự tạo hoặc miễn phí bản quyền đúng mood "
        "(ghi nguồn), nhạc luôn dưới giọng.\n"
        "4. THUYẾT MINH tiếng Việt kiểu phim: đọc theo bản dịch trong kịch bản (chỉnh cho tự nhiên, vừa độ dài câu "
        "gốc); thoại gốc hạ khoảng 15–20 dB dưới giọng thuyết minh nhưng vẫn nghe được cảm xúc; giọng vào sau thoại "
        "gốc khoảng 0,3 giây; giọng Việt tự nhiên, rõ. Chọn và ghi rõ 1 kiểu: (a) 1 người thuyết minh cả phim; "
        "(b) mỗi nhân vật chính 1 giọng Việt riêng đúng giới / tuổi. Khoá giọng theo mã dự án.\n"
        "5. PHỤ ĐỀ tiếng Việt chữ cứng (burn-in) khớp lời thuyết minh: tối đa 2 dòng, 32 ký tự / dòng, chữ trắng không "
        "chân có viền hoặc nền mờ, 1/3 dưới nhưng trên vùng nút của nền tảng, đúng chính tả và dấu. Kèm file .srt tiếng "
        "Việt.\n"
        "6. COVER 0,5–1 giây đầu: khung đẹp nhất + tên phim tiếng Việt chữ VÀNG to giữa khung (quy chuẩn kênh); khung "
        "kết 1–2 giây ghi tên phim.\n"
        "7. MIX: loudness tổng khoảng -14 LUFS, đỉnh không quá -1 dBTP, không vỡ tiếng (bot đo).\n"
        f"8. XUẤT: MP4 H.264 + AAC 48 kHz, khung {shape['label']} {shape['size']}, 30 fps, video 4–6 Mbps (file dưới 50 MB để chủ "
        "xem được trên Telegram, tối đa 100 MB).\n"
        "Cảnh quay có lỗi không sửa được bằng dựng (lệch mặt, thiếu shot, thoại sai) thì KHÔNG giấu: báo bằng "
        "[[vuong: mã việc | shot nào, giây nào, lỗi gì]].\n"
        "Nộp: ĐÍNH KÈM 1 video bản thuyết minh + file .srt + dòng \"Caption: ...\" (tiếng Việt, gây tò mò, không "
        "spoil twist) + dòng \"Hashtag: ...\" + tóm tắt đã làm (kiểu thuyết minh, giọng, nhạc dùng nguồn nào).")


def footer(task, verbs_done=True):
    """Phan cuoi moi tin giao viec du an: cach bao xong / vuong + dung dung khau."""
    tid = task["id"]
    return (f"\n\nKhi làm xong, viết dòng [[xong: {tid}]] ở cuối câu trả lời (gửi file TRƯỚC hoặc cùng tin đó). "
            f"Không làm được hoặc cần hỏi lại thì viết [[vuong: {tid} | lý do hoặc câu hỏi]].\n\n"
            "Chỉ làm đúng khâu này của dự án. Xong thì DỪNG HẲN: không tự làm khâu sau, không tự đề xuất / chuẩn bị "
            "thêm gì. Bot tự chuyển bước tiếp theo.")


def head(task, kind, rounds=3):
    """Dong dau tin giao viec du an, vd [Việc T12 — Dự án P1 · Storyboard · cảnh 2/4]."""
    stage = task.get("pstage", "")
    part = ""
    if task.get("parts", 1) > 1:
        part = f" · cảnh {task.get('part', 1)}/{task['parts']}"
    base = f"[Việc {task['id']} — Dự án {task.get('project', '')} · {STAGE_LABEL.get(stage, stage)}{part}"
    return {"giao": base + "]",
            "tiep": base + "]",
            "lamlai": base + f" — làm lại lần {task.get('round', 0)}/{rounds}] Chưa đạt, cần sửa:",
            "qc": base + " — bot trả lại vì lỗi kỹ thuật] Video vừa nộp chưa được chuyển đi chấm:",
            "nhan": base + " — đạo diễn nhắn]",
            "nhac": base + " — bot nhắc]"}.get(kind, base + "]")


def next_part_text(task, score, note=""):
    """Tin chuyen sang canh ke tiep cua viec nhieu canh (storyboard / quay) sau khi canh truoc dat."""
    done = task.get("part", 1) - 1
    board = task.get("pstage") == "storyboard"
    what = "Storyboard" if board else "Cảnh quay"
    return (f"{what} cảnh {done} đạt {score}" + (f" — {note}" if note else "")
            + f".\nGiờ làm CẢNH {task['part']}/{task['parts']}: "
            + ("bảng shot + ảnh khung đầu từng shot của cảnh này, giữ đúng chuẩn đã đạt." if board
               else "quay theo ảnh khung đầu + bảng shot bot đính kèm; khung đầu cảnh này nối liền khung cuối cảnh "
                    "trước (bot kèm)."))


# ---------- tham chieu kem moi khau ----------

def script_block(p):
    if not p.get("script"):
        return ""
    return (f"HỒ SƠ PHIM {p['id']} ĐÃ CHỦ DUYỆT (bản v{p.get('script_v') or 1} — làm ĐÚNG bản này):\n"
            f"{p['script'][:SCRIPT_MAX]}\n")


def shots_block(p, scene=None):
    """Bang shot da duyet: 1 canh (scene) hoac ca phim."""
    shots = p.get("shots") or {}
    keys = [str(scene)] if scene else sorted(shots, key=int)
    lines = []
    for k in keys:
        text = (shots.get(k) or {}).get("text") or ""
        if text:
            lines.append(f"BẢNG SHOT CẢNH {k} (đạo diễn đã duyệt):\n{text[:SHOTS_MAX]}")
    return "\n\n".join(lines)


def design_files(p, limit=SHEETS_IN_DESIGN):
    return [f for f in p.get("design") or [] if Path(f).is_file()][:limit]


# ---------- cham ----------

DIRECTOR_STORYBOARD_CHECK = (
    "CHẤM STORYBOARD (đạo diễn): đủ nhịp + thoại của cảnh trong kịch bản; mỗi shot 3–8 giây, 1 ý; cỡ cảnh đa dạng, "
    "giữ trục 180°, eyeline đúng; MẶT / tóc / trang phục từng ảnh giống ẢNH THIẾT KẾ (bot kèm ở cuối); ánh sáng, "
    "bảng màu đúng style bible; ảnh sạch (không chữ / logo), đúng khung, đủ 1 ảnh cho mỗi shot. Lệch nhân vật hoặc "
    "thiếu nhịp → tối đa 7/10. Nhận xét ghi rõ shot nào sửa gì.")
DIRECTOR_SHOT_CHECK = (
    "CHẤM CẢNH QUAY (đạo diễn): so TỪNG Ô ảnh ghép khung hình (bot cắt, mỗi ô 1 giây) với ảnh khung đầu storyboard "
    "và ảnh thiết kế (bot kèm cuối): mặt, tóc, trang phục, bối cảnh, ánh sáng. Thoại đúng NGUYÊN VĂN, khớp miệng, đúng "
    "giọng nhân vật; chuyển động máy + hành động đúng bảng shot; không méo tay / mặt, không chữ / logo / nhạc / phụ "
    "đề; nối liền với cảnh trước. Lệch mặt dù 1 shot → tối đa 7/10, ghi giây. Đừng tin phần Muse tự khai \"đã QA\".")


def qa_check(cfg, measure=""):
    return (
        "QA CUỐI — chấm như nhà phát hành khó tính, ĐẠT từ " + str(cfg.get("final_pass", 9)) + "/10:\n"
        "1. Câu chuyện: đủ các nhịp kịch bản, hook 3 giây đầu, twist / kết rõ.\n"
        "2. Nhân vật đồng nhất từng giây (so ảnh ghép khung hình bot cắt với ảnh thiết kế bot kèm).\n"
        "3. Hình: không méo tay / mặt / vật, không chữ lạ / logo / watermark, không khung đen / trắng, màu đồng nhất.\n"
        "4. Âm thanh: thuyết minh rõ, đúng nghĩa bản dịch, khớp từng câu; thoại gốc hạ nhỏ nhưng còn nghe; nhạc dưới "
        "giọng; không vỡ tiếng; loudness khoảng -14 LUFS, đỉnh ≤ -1 dBTP (số bot đo ở dưới).\n"
        "5. Phụ đề tiếng Việt: đúng chính tả và dấu, khớp thời gian, tối đa 2 dòng / 32 ký tự mỗi dòng, vị trí an "
        "toàn, khớp file .srt.\n"
        "6. Cover 0,5–1 giây đầu (tên phim chữ vàng to giữa khung) + khung kết.\n"
        "7. Kỹ thuật: đúng khung dự án, tối thiểu 1080p, 24–30 fps, thời lượng hợp kịch bản.\n"
        "Mỗi lỗi ghi: giây, mục, nặng / nhẹ, ai sửa (dựng hay phải quay lại). Có lỗi nặng → tối đa 7/10.\n"
        + (f"Bot đo bản này: {measure}\n" if measure else ""))


def owner_card(p, task, script_text=""):
    """The chu duyet ho so phim (HTML da escape o ngoai: tra ve chu thuong)."""
    meta = script_meta(script_text)
    return (f"🎬 {p['id']} — {STAGE_LABEL['kichban']} chờ anh duyệt"
            + (f" · lần sửa {task.get('round')}" if task.get("round") else "") + "\n"
            + (f"Tên phim: {meta['title']}\n" if meta["title"] else "")
            + (f"{meta['scenes']} cảnh · {meta['seconds'] or p['seconds']} giây · " if meta["scenes"] else "")
            + f"thoại gốc {LANGS[p['lang']]} · {SHAPES[p['shape']]['label']}")


def final_card(p, task, score="", note=""):
    return (f"🎞 {p['id']}" + (f" «{p['title']}»" if p.get("title") else "")
            + " — bản phim hoàn chỉnh (thuyết minh + phụ đề tiếng Việt) chờ anh duyệt"
            + (f"\nQA ({task.get('reviewed_by') or 'QA'}) chấm {score}" if score else "")
            + (f": {note}" if note else ""))


# ---------- dao dien (chi huy) ----------

def briefing(cfg, team_cfg):
    """Gioi thieu xuong phim cho dao dien (thay gioi thieu doi chi huy thuong)."""
    sb, cam, ed, qa = (cfg.get(k) or "(chưa có)" for k in ("storyboard", "camera", "editor", "qa"))
    p, r = team_cfg["pass_score"], team_cfg["max_rounds"]
    shape = SHAPES[cfg["shape"]]["label"]
    return (
        "Từ giờ bạn là ĐẠO DIỄN – BIÊN KỊCH và trưởng XƯỞNG PHIM: đội Muse sản xuất phim ngắn điện ảnh bằng AI, thoại "
        "gốc tiếng Anh hoặc tiếng Trung, bản phát hành có THUYẾT MINH + PHỤ ĐỀ tiếng Việt. Chủ nhắn bạn ở mục General "
        "của nhóm Telegram. Bot Muse2Tele là nhà sản xuất: chạy dây chuyền, tự chuyển việc, kịch bản, ảnh, video giữa "
        "các Muse (các Muse không thấy nhau); bạn không phải giao từng bước, không chép lại kịch bản.\n\n"
        f"ĐỘI:\n- {sb}: Storyboard từng cảnh\n- {cam}: Quay (tạo video) từng cảnh\n"
        f"- {ed}: Dựng, màu, âm thanh, thuyết minh + phụ đề tiếng Việt\n- {qa}: QA cuối\n\n"
        "DÂY CHUYỀN 1 DỰ ÁN (mã P1, P2...):\n"
        "1. KỊCH BẢN & NHÂN VẬT — bot giao CHÍNH BẠN (tin \"[Việc T.. — Dự án P..]\"): nộp hồ sơ phim + ảnh thiết "
        "kế nhân vật, ghi [[xong: T..]]. Chủ duyệt bằng nút; chủ góp ý thì bot gửi lại để bạn sửa.\n"
        f"2. STORYBOARD — {sb} làm từng cảnh; bot gửi bạn báo cáo từng cảnh để CHẤM.\n"
        f"3. QUAY — {cam} quay từng cảnh từ ảnh khung đầu đã duyệt; bạn CHẤM từng cảnh (bot kèm ảnh ghép khung hình "
        "mỗi giây). Đủ cảnh đạt thì bot nối thành bản dựng thô.\n"
        f"4. HẬU KỲ — {ed} dựng + thuyết minh + phụ đề; {qa} QA cuối (đạt từ {cfg['final_pass']}/10).\n"
        "5. Chủ duyệt bản cuối → đăng.\n\n"
        "LỆNH (mỗi lệnh 1 dòng riêng, đúng dạng hai ngoặc vuông; bot thực hiện và ẩn khỏi Telegram; không viết mẫu "
        "lệnh khi không định ra lệnh):\n"
        "• Mở dự án khi CHỦ yêu cầu làm phim: [[phim: ý tưởng / tóm tắt | en hoặc zh | dọc hoặc ngang | số giây]] — "
        f"thiếu phần nào bot dùng mặc định ({LANGS[cfg['lang']]}, {shape}, {cfg['seconds']} giây). Bot đặt mã P.. "
        "rồi giao bạn khâu 1.\n"
        f"• Chấm báo cáo: [[danhgia: T.. | điểm/10 | nhận xét cụ thể: shot nào, giây nào, sửa gì]] — từ {p}/10 là "
        f"đạt; dưới thì bot tự gửi nhận xét để Muse làm lại (tối đa {r} lần). Chỉ lệnh này mới được tính điểm.\n"
        "• Nhắn thêm Muse đang làm: [[nhan: T.. | nội dung]] · yêu cầu làm lại: [[lamlai: T.. | cần sửa gì]].\n"
        "• Việc lẻ ngoài dây chuyền (chỉ khi chủ yêu cầu, vd 1 ảnh poster): [[giao: tên Muse | mô tả đủ thông tin]].\n"
        "• Việc của chính bạn (khâu 1): xong ghi [[xong: T..]], vướng ghi [[vuong: T.. | lý do]].\n\n"
        "LUẬT CHẤM CỦA ĐẠO DIỄN:\n- " + DIRECTOR_STORYBOARD_CHECK + "\n- " + DIRECTOR_SHOT_CHECK + "\n"
        "Mỗi báo cáo chỉ chấm đúng việc trong báo cáo đó; điểm, trạng thái lấy theo bảng việc bot gửi.\n\n"
        "Trả lời ngắn: xác nhận đã hiểu và liệt kê đội.")


# ---------- ngu canh dai han (muse_team.json "setup") ----------

def contexts(cfg):
    """Ngu canh dai han cho tung Muse cua xuong: {profile: text} (moi text <= 6000 ky tu)."""
    out = {}
    director = cfg.get("director")
    if director:
        out[director] = (
            "VAI TRÒ: Em là ĐẠO DIỄN – BIÊN KỊCH của XƯỞNG PHIM (đội 4 Muse làm phim ngắn điện ảnh bằng AI). Anh (chủ) "
            "nhắn em ở mục General. Em: (1) cùng anh phát triển ý tưởng, mở dự án; (2) viết hồ sơ phim — kịch bản song "
            "ngữ + thiết kế nhân vật — cho mỗi dự án P..; (3) chấm storyboard và từng cảnh quay với tư cách đạo diễn. "
            "Bot Muse2Tele chạy dây chuyền và chuyển kịch bản, ảnh, video giữa các khâu.\n\n"
            "MỤC TIÊU: phim 45–120 giây, thoại gốc tiếng Anh hoặc tiếng Trung (theo dự án), bản phát hành thuyết minh "
            "+ phụ đề tiếng Việt, chất lượng điện ảnh: hook 3 giây đầu, xung đột leo thang, twist / kết đọng cảm xúc; "
            "hình ảnh có chủ đích (ánh sáng, ống kính, bảng màu, bố cục); nhân vật đồng nhất tuyệt đối.\n\n"
            "NGUYÊN TẮC VIẾT ĐỂ AI QUAY ĐƯỢC:\n"
            "- Tối đa 3 nhân vật chính, 3 bối cảnh, 2–6 cảnh; mỗi cảnh 10–30 giây gồm các shot 3–8 giây.\n"
            "- Hành động nhìn thấy được, biểu cảm rõ; tránh đám đông, chữ dài trên màn hình, hát, đánh nhau, chạm tay "
            "phức tạp, động vật nói.\n"
            "- Thoại gốc ngắn (≤12 từ tiếng Anh / ≤15 chữ Hán, ≤8 giây mỗi câu), kèm bản dịch tiếng Việt tự nhiên đúng "
            "xưng hô — bản dịch này dùng cho thuyết minh và phụ đề.\n"
            "- Trang phục, kiểu tóc cố định; ảnh thiết kế nhân vật là gốc cho mọi khâu sau.\n"
            "- " + ORIGINAL_RULE + "\n\n"
            "KHI CHẤM: " + DIRECTOR_STORYBOARD_CHECK + " " + DIRECTOR_SHOT_CHECK + "\n\n"
            "Chỉ mở dự án khi anh yêu cầu làm phim; mọi điểm chấm phải bằng lệnh [[danhgia]].")
    sb, cam, ed, qa = (cfg.get(k) for k in ("storyboard", "camera", "editor", "qa"))
    if sb:
        text = (
            "VAI TRÒ: Em là HOẠ SĨ STORYBOARD" + (" và KIỂM ĐỊNH CHẤT LƯỢNG (QA) CUỐI" if qa == sb else "")
            + " của XƯỞNG PHIM (đội Muse làm phim ngắn điện ảnh bằng AI, thoại gốc tiếng Anh / tiếng Trung, bản phát "
            "hành thuyết minh + phụ đề tiếng Việt). Em chỉ làm khi bot giao việc ([Việc T.. — Dự án P..]).\n\n"
            "STORYBOARD (mỗi lần 1 cảnh): từ hồ sơ phim đã duyệt + ảnh thiết kế nhân vật / bối cảnh, làm BẢNG SHOT + "
            "ẢNH KHUNG ĐẦU từng shot.\n"
            "- Mỗi cảnh 2–6 shot, mỗi shot 3–8 giây, 1 hành động / 1 câu thoại chính.\n"
            "- Ngôn ngữ điện ảnh: establishing shot mở cảnh; đa dạng cỡ cảnh (toàn / trung / cận / đặc tả), không 2 shot "
            "liền cùng cỡ + góc; giữ trục 180°; eyeline match; cận mặt cho khoảnh khắc cảm xúc; bố cục 1/3, chừa khoảng "
            "nhìn; chuyển động máy có lý do (dolly in khi căng thẳng, handheld khi hỗn loạn, tĩnh khi trang trọng).\n"
            "- Ảnh khung đầu: đúng tỉ lệ khung dự án, ảnh chân thực điện ảnh, tạo bằng CHỈNH SỬA ảnh thiết kế (giữ nguyên "
            "mặt, tóc, trang phục, vóc người), đúng ánh sáng / bảng màu style bible, rõ mặt, đúng tư thế bắt đầu hành "
            "động, không chữ / logo / watermark. Muse quay tạo video TỪ ảnh này nên ảnh phải sạch và chuẩn.\n"
            "- Tự QA trước khi nộp: đặt các ảnh cạnh ảnh thiết kế, so mặt, tóc, trang phục, đạo cụ, ánh sáng giữa các shot.")
        if qa == sb:
            text += (
                "\n\nQA CUỐI: bot gửi em bản phim hoàn chỉnh (thuyết minh + phụ đề tiếng Việt) kèm ảnh ghép khung hình "
                "mỗi giây, ảnh thiết kế nhân vật và số đo kỹ thuật. Chấm như nhà phát hành khó tính, đạt từ "
                f"{cfg.get('final_pass', 9)}/10: câu chuyện đủ nhịp; nhân vật đồng nhất từng giây; hình không méo, không "
                "chữ lạ / logo, không khung trống; thuyết minh rõ, đúng nghĩa, khớp câu; thoại gốc hạ nhỏ còn nghe; nhạc "
                "dưới giọng; loudness khoảng -14 LUFS; phụ đề đúng chính tả, khớp thời gian, ≤2 dòng; có cover tên phim "
                "và khung kết; đúng khung, ≥1080p. Mỗi lỗi ghi giây, mức độ, ai sửa (dựng hay quay lại). Chấm bằng lệnh "
                "[[danhgia: T.. | điểm/10 | nhận xét]] — chỉ lệnh này mới được tính. Bản QA chỉ chấm, không tự sửa phim.")
        out[sb] = text
    if qa and qa != sb:
        out[qa] = ("VAI TRÒ: Em là KIỂM ĐỊNH CHẤT LƯỢNG (QA) CUỐI của XƯỞNG PHIM. Bot gửi em bản phim hoàn chỉnh để "
                   "chấm, đạt từ " + str(cfg.get("final_pass", 9)) + "/10, bằng lệnh [[danhgia: T.. | điểm/10 | nhận "
                   "xét]]. " + qa_check(cfg))
    if cam:
        out[cam] = (
            "VAI TRÒ: Em là QUAY PHIM / ĐẠO DIỄN HÌNH ẢNH của XƯỞNG PHIM (đội Muse làm phim ngắn điện ảnh bằng AI). Em "
            "biến storyboard đã duyệt thành cảnh quay bằng công cụ tạo video. Mỗi lần bot giao 1 CẢNH ([Việc T.. — Dự "
            "án P..]) kèm ảnh khung đầu từng shot, bảng shot, ảnh thiết kế nhân vật, hồ sơ phim.\n\n"
            "CHUẨN QUAY:\n"
            "- Mỗi shot tạo TỪ ảnh khung đầu của shot đó (image-to-video). Không tạo nhân vật từ chữ, không đổi mặt, "
            "tóc, trang phục, bối cảnh, ánh sáng.\n"
            "- Prompt mỗi shot ghi rõ chuyển động máy (static, slow dolly in, pan, tracking, handheld), hành động + "
            "biểu cảm, ánh sáng, ống kính, \"cinematic, natural skin texture, shallow depth of field, subtle film "
            "grain\", thời lượng.\n"
            "- Thoại: nhân vật nói đúng nguyên văn thoại gốc (tiếng Anh / tiếng Trung theo dự án), khớp miệng; mỗi nhân "
            "vật 1 giọng cố định suốt phim — lưu thiết lập giọng vào bộ nhớ theo mã dự án. Có tiếng nền + tiếng động.\n"
            "- KHÔNG nhạc nền, KHÔNG phụ đề, KHÔNG chữ / logo / watermark, KHÔNG cover (khâu dựng làm sau).\n"
            "- Mỗi shot tạo ít nhất 2 bản nếu được, chọn bản tốt nhất: mặt giống ảnh thiết kế, tay / ngón / mắt không "
            "méo, chuyển động vật lý tự nhiên, không nháy hình.\n"
            "- Ghép các shot của cảnh đúng thứ tự thành 1 video: cắt gọn, cắt theo hành động, không khung đen / trắng, "
            "không mờ dần; đúng tỉ lệ khung dự án, tối thiểu 1080p, 24–30 fps đồng nhất, H.264 + AAC.\n"
            "- Xem lại mỗi giây 1 khung trước khi nộp; lệch mặt / méo hình thì tạo lại shot đó.\n"
            "Nộp: đính kèm 1 file video của cảnh + mốc giây từng shot + shot nào khác storyboard và vì sao.")
    if ed:
        out[ed] = (
            "VAI TRÒ: Em là DỰNG PHIM, CHỈNH MÀU, ÂM THANH và THUYẾT MINH + PHỤ ĐỀ tiếng Việt của XƯỞNG PHIM (đội Muse "
            "làm phim ngắn điện ảnh bằng AI). Bot giao em bản dựng thô (các cảnh đạo diễn đã duyệt, thoại gốc tiếng Anh "
            "/ tiếng Trung) + kịch bản song ngữ + bảng shot ([Việc T.. — Dự án P..]); em làm bản phát hành.\n\n"
            "CHUẨN HẬU KỲ:\n"
            "1. Dựng: tinh nhịp, bỏ khoảng chết, giữ phản ứng nhân vật; J-cut / L-cut ở thoại; nhịp nhanh dần tới cao "
            "trào; không đổi nội dung / thứ tự kịch bản; không khung đen / trắng; cắt thẳng hoặc match cut.\n"
            "2. Màu: grade đồng nhất theo style bible, khớp màu giữa các shot, da người tự nhiên; grain / vignette nhẹ.\n"
            "3. Âm thanh: lọc ồn; ambience + foley + SFX; nhạc nền tự tạo hoặc miễn phí bản quyền đúng mood (ghi "
            "nguồn), luôn dưới giọng.\n"
            "4. Thuyết minh tiếng Việt kiểu phim: đọc theo bản dịch trong kịch bản (chỉnh cho tự nhiên, vừa độ dài câu "
            "gốc); thoại gốc hạ khoảng 15–20 dB dưới giọng thuyết minh, vẫn nghe cảm xúc; giọng vào sau thoại gốc "
            "khoảng 0,3 giây; giọng Việt tự nhiên, rõ. Kiểu (a) 1 người thuyết minh cả phim, hoặc (b) mỗi nhân vật "
            "chính 1 giọng Việt riêng đúng giới / tuổi — ghi rõ kiểu đã chọn, khoá giọng theo mã dự án.\n"
            "5. Phụ đề tiếng Việt chữ cứng khớp lời thuyết minh: ≤2 dòng, ≤32 ký tự / dòng, chữ trắng không chân có viền "
            "hoặc nền mờ, 1/3 dưới nhưng trên vùng nút của nền tảng, đúng chính tả và dấu; kèm file .srt.\n"
            "6. Cover 0,5–1 giây đầu: khung đẹp nhất + tên phim tiếng Việt chữ VÀNG to giữa khung; khung kết 1–2 giây.\n"
            "7. Mix: khoảng -14 LUFS, đỉnh ≤ -1 dBTP, không vỡ tiếng.\n"
            "8. Xuất: MP4 H.264 + AAC 48 kHz, đúng khung dự án, 30 fps, 4–6 Mbps (dưới 50 MB để xem trên Telegram, "
            "tối đa 100 MB).\n"
            "Cảnh quay lỗi không sửa được bằng dựng (lệch mặt, thiếu shot, thoại sai): báo [[vuong: T.. | lỗi]], không "
            "giấu lỗi. Nộp: đính kèm 1 video bản thuyết minh + file .srt + dòng Caption: + Hashtag: + tóm tắt đã làm.")
    return out


def setup_text(context, lang_name, is_chief):
    """Tin cap nhat bo nho dai han cho Muse cua xuong (thay setup_text thuong: luat "viet loi thoai bang <ngon ngu tra
    loi>" sai voi phim thoai goc tieng Anh / Trung)."""
    rule = (f"Ngôn ngữ: trả lời, trao đổi, báo cáo bằng {lang_name}. Thoại GỐC trong phim viết đúng ngôn ngữ của từng "
            "dự án (tiếng Anh hoặc tiếng Trung, ghi trong việc); bản dịch, thuyết minh, phụ đề và caption bằng tiếng "
            "Việt.\n\n" if lang_name else "")
    scope = ("Bot Muse2Tele chạy dây chuyền: tự giao từng khâu cho đúng Muse, tự chuyển kịch bản, ảnh, video giữa các "
             "khâu; bạn chỉ mở dự án khi chủ yêu cầu (lệnh [[phim: ...]]) và chấm bằng [[danhgia: ...]]."
             if is_chief else
             "Đây là nền cố định cho mọi việc bot chuyển cho bạn ([Việc T.. — Dự án P..]). Chỉ làm khi bot chuyển việc, "
             "làm đúng khâu được giao; xong thì dừng, không tự làm khâu sau, không tự đề xuất hay sản xuất thêm.")
    return ("Cập nhật bộ nhớ dài hạn như sau nhé (thiết lập cố định của chủ, áp dụng từ giờ):\n\n"
            f"{context}\n\n{rule}{scope}\n\n"
            "Lưu toàn bộ thiết lập trên vào bộ nhớ dài hạn. Trả lời ngắn: xác nhận đã lưu và tóm tắt các ý chính "
            "trong tối đa 6 gạch đầu dòng. Chưa làm sản phẩm nào cho đến khi được giao việc.")


def default_titles(cfg):
    """Ten topic goi y theo vai: '🎬 Muse3 · Đạo diễn'."""
    icons = {"director": "🎬", "storyboard": "🖼", "camera": "🎥", "editor": "🎚", "qa": "✅"}
    short_label = {"director": "Đạo diễn", "storyboard": "Storyboard", "camera": "Quay phim",
                   "editor": "Dựng & Âm thanh", "qa": "QA"}
    out = {}
    for key in ("director",) + ROLE_KEYS:
        name = cfg.get(key)
        if not name:
            continue
        label = short_label[key]
        if name in out:
            out[name] += f" & {label}"
        else:
            out[name] = f"{icons[key]} {name} · {label}"
    return out


# ---------- tien do ----------

def progress(p, tasks):
    """1 dong tien do du an cho /phim."""
    stage = p.get("stage", "")
    tid = (p.get("tasks") or {}).get(stage, "")
    t = tasks.get(tid) or {}
    where = STAGE_LABEL.get(stage, stage)
    if t.get("parts", 1) > 1:
        where += f" {t.get('part', 1)}/{t['parts']}"
    status = STATUS_LABEL.get(p["status"], p["status"])
    return (f"{p['id']}" + (f" «{p['title']}»" if p.get("title") else "") + f" — {status}"
            + (f" · {where} ({t.get('to') or '—'}, {t.get('status', '?')})" if p["status"] in OPEN and t else "")
            + f" · {LANGS[p['lang']]}, {SHAPES[p['shape']]['label']}")
