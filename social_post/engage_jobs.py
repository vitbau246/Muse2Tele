# -*- coding: utf-8 -*-
"""Tuong tac cheo (/tuongtac cua bot): cai dat + cac dot tuong tac. Chi bot Telegram doc / ghi (1 tien trinh).

  data\\engage_config.json     {"leader": "<profile dau tau>" | "*" (moi profile) | "", "actions": ["like", "comment"],
                                "platforms": ["tiktok"] (chi tuong tac bai tren cac nen tang nay),
                                "known": {"<Page ID>": ["<ma reel da co>", ...]}}
  data\\engage_campaigns.json  {"<ma dot>": dot}

1 dot = 1 bai tren 1 kenh (1 Trang Facebook = 1 dot). "leader" = profile GIU kenh (trinh duyet tim link bai),
"source" = profile co video trong hang doi (bao ket qua ve topic cua no; khac leader khi dang lien profile):
  {"id", "at", "run_at", "leader", "source", "platform": tiktok|fanpage|youtube, "account": handle / Page ID, "file",
   "caption", "url",
   "status": find (dang tim link) | text (dang doc noi dung bai, link nhap tay) | run | done | failed,
   "next_at", "tries", "error", "actions", "followers": {profile: {"comment", "asks", "asked_at", "status": wait|done|failed,
   "attempts", "next_at", "result"}}}
Profile khac ("followers": moi profile FoxProfile tru profile giu kenh) vao bai: like -> comment -> share (engage.py act).
Binh luan: bot hoi Muse cua chinh profile do 1 lan (QUESTION kem link bai), lay nguyen cau tra loi; Muse khong tra loi
hoac loi thi chi like.
"""

import json
import os
import re
import threading
import time
from datetime import datetime

from fanpage_jobs import DATA_DIR

CONFIG_FILE = DATA_DIR / "engage_config.json"
CAMPAIGNS_FILE = DATA_DIR / "engage_campaigns.json"
ACTIONS = ("like", "share", "comment")
ACTION_LABEL = {"like": "Thích", "share": "Chia sẻ", "comment": "Bình luận"}
ACTION_WORDS = {"like": "like", "thich": "like", "tim": "like", "share": "share", "chiase": "share", "repost": "share",
                "comment": "comment", "binhluan": "comment", "cmt": "comment"}
PLATFORM_LABEL = {"tiktok": "TikTok", "fanpage": "Facebook", "youtube": "YouTube"}
PLATFORM_WORDS = {"tiktok": "tiktok", "tt": "tiktok", "facebook": "fanpage", "fb": "fanpage", "fanpage": "fanpage",
                  "reel": "fanpage", "youtube": "youtube", "yt": "youtube"}
ALL = "*"  # leader = moi profile: bai cua profile nao vua dang cung duoc cac profile con lai vao tuong tac
ALL_ACTIONS = ["like", "comment"]  # mac dinh khi bat cho moi profile
ALL_PLATFORMS = ["tiktok"]  # mac dinh khi bat cho moi profile: chi tuong tac bai tren cac nen tang nay
LIKE_ONLY = "CHỈ THÍCH"  # Muse tra loi cau nay: khong hieu bai / khong co gi tich cuc -> chi like, khong binh luan
# 2026-11-23: cau cu "cho toi nhan xet" -> Muse viet loi NHAN XET / gop y kieu chuyen gia ("hay nhung chi co chu, kho
# thu hut...") va Trang dang nguyen cau do duoi bai cua chinh minh (dot E5). Gio xin dung 1 BINH LUAN cua nguoi xem.
QUESTION = ("Viết giúp tôi 1 bình luận để đăng dưới bài này, như một người xem bình thường vừa xem xong: 1 câu ngắn "
            "(tối đa 20 chữ), tự nhiên, hưởng ứng / khen đúng nội dung bài, có thể thêm 1 emoji. KHÔNG nhận xét, góp "
            "ý hay phân tích bài; không nói \"bài này / bài viết / trang\"; không nhắc lượt thích, quảng cáo, tương "
            "tác. Chỉ trả lời đúng câu bình luận, không giải thích. Nếu không xem được / không hiểu nội dung bài thì "
            f"chỉ trả lời đúng: {LIKE_ONLY}")
# Binh luan co cac cum nay: Muse khong hieu bai / che -> chi like (2026-11-20: khong binh luan tieu cuc)
NEGATIVE = ("chỉ thích", "chi thich", "không hiểu", "không rõ", "không xem được", "không thể xem", "không mở được",
            "không truy cập", "chưa xem được", "không có nội dung", "không thấy", "khó hiểu", "nhàm chán", "dở",
            "tệ", "chán", "xấu", "kém", "vô nghĩa", "thất vọng", "không hay", "không ấn tượng", "can't", "cannot",
            "unable", "not sure", "boring", "bad")
# Loi nhan xet / gop y (khong phai binh luan nguoi xem): Muse hay viet "... nhung chi co chu, thieu vi du, kho thu hut"
# (dot E5 2026-11-20: ca 8 cau deu kieu nay) -> chi like
CRITIQUE = ("nhưng", "tuy nhiên", "thiếu", "chưa có", "không có", "không kèm", "chỉ có", "chỉ toàn", "hơi", "khó",
            "nên", "chung chung", "bài viết", "bài đăng", "bài này là", "bài của", "quảng cáo", "quảng bá", "lượt",
            "tương tác", "kêu gọi", "trọng tâm", "minh họa", "minh hoạ", "demo", "thuyết phục", "đúng trend",
            "however", "but", "lacks", "should")
COMMENT_TALK_MAX = 150  # binh luan nguoi xem: 1 cau ngan; dai hon la loi nhan xet / phan tich
OTHER_MARKS = ("POSTKIT", "BRANDKIT", "CHUDE")  # tin tra loi viec khac cua bot: khong phai binh luan
KEEP = 300  # so dot giu lai (dot cu da xong bi xoa)
COMMENT_MAX = 300
lock = threading.RLock()


def _read(path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _write(path, data) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def load_config() -> dict:
    cfg = _read(CONFIG_FILE, {})
    acts = [a for a in cfg.get("actions") or ACTIONS if a in ACTIONS]
    cfg["actions"] = acts or list(ACTIONS)
    plats = [x for x in cfg.get("platforms") or PLATFORM_LABEL if x in PLATFORM_LABEL]
    cfg["platforms"] = plats or list(PLATFORM_LABEL)
    cfg.setdefault("leader", "")
    cfg.setdefault("known", {})
    cfg["off"] = [p for p in cfg.get("off") or [] if isinstance(p, str)]  # profile bo tick: khong vao tuong tac
    return cfg


def update_config(change):
    with lock:
        cfg = load_config()
        out = change(cfg)
        _write(CONFIG_FILE, cfg)
        return out


def load_campaigns() -> dict:
    return _read(CAMPAIGNS_FILE, {})


def update_campaigns(change):
    """change(dict cac dot) -> ket qua; ghi lai file. Giu toi da KEEP dot (bo dot cu nhat da ket thuc)."""
    with lock:
        camps = load_campaigns()
        out = change(camps)
        ended = sorted((c for c in camps.values() if c.get("status") in ("done", "failed")), key=lambda c: c["at"])
        for c in ended[:max(0, len(camps) - KEEP)]:
            camps.pop(c["id"], None)
        _write(CAMPAIGNS_FILE, camps)
        return out


def add_campaign(leader: str, platform: str, account: str, followers: list[str], actions: list[str],
                 caption: str = "", url: str = "", file: str = "", status: str = "", wait_s: int = 0,
                 source: str = "", video: str = "") -> dict:
    """video: '<profile nguon>/<file>' -- cac dot cung 1 video (nen tang khac nhau) dung chung 1 cau tra loi cua Muse
    moi profile (hoi 1 lan / video)."""
    def add(camps):
        seq = 1 + max((int(k[1:]) for k in camps if re.fullmatch(r"E\d+", k)), default=0)
        cid = f"E{seq}"
        camps[cid] = {
            "id": cid, "at": datetime.now().isoformat(timespec="seconds"), "leader": leader,
            "source": source or leader, "video": video, "run_at": time.time() if url and not status else 0,
            "platform": platform,
            "account": account, "file": file, "caption": caption, "url": url, "actions": list(actions),
            "status": status or ("run" if url else "find"), "next_at": time.time() + wait_s, "tries": 0, "error": "",
            "followers": {f: {"comment": "", "asks": 0, "asked_at": 0, "status": "wait", "attempts": 0, "next_at": 0,
                              "result": ""} for f in followers},
        }
        return camps[cid]
    return update_campaigns(add)


def active() -> list[dict]:
    return sorted((c for c in load_campaigns().values() if c.get("status") in ("find", "text", "run")),
                  key=lambda c: c["at"])


def recent(n: int = 5) -> list[dict]:
    return sorted(load_campaigns().values(), key=lambda c: c["at"], reverse=True)[:n]


# ---------- Muse viet binh luan ----------

def prompt(c: dict, follower: str) -> str:
    """Tin gui Muse: link bai + dung 1 cau hoi (khong khung tra loi; bot lay nguyen cau Muse tra loi)."""
    return f"{c['url']}\n{QUESTION}"


def clean_comment(text: str) -> str:
    text = re.sub(r"https?://\S+", "", text or "")
    text = re.sub(r"(?<!\w)#\w+", "", text)
    text = re.sub(r"[*_`]+", "", text)  # dinh dang markdown cua Muse
    text = " ".join(text.strip().strip('"“”«»').split())
    return text[:COMMENT_MAX].strip()


def like_only(text: str) -> bool:
    """Cau tra loi cua Muse = khong hieu bai / nhan xet tieu cuc: chi like."""
    low = " ".join((text or "").lower().split())
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", low) for w in NEGATIVE)


def is_critique(text: str) -> bool:
    """Cau la loi nhan xet / gop y ve bai (khong phai binh luan cua nguoi xem): dai, nhieu cau, hoac co cum gop y."""
    low = " ".join((text or "").lower().split())
    if len(low) > COMMENT_TALK_MAX or len(re.findall(r"[.!?…]+(?=\s+\S)", low)) >= 2:
        return True
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", low) for w in CRITIQUE)


def comment_from_reply(text: str) -> str:
    """Binh luan tu cau tra loi cua Muse: 1-2 dong dau co chu (bo nhan kieu 'Nhận xét:'); '' neu khong dung duoc
    (tin rong, tin tra loi viec khac cua bot)."""
    upper = (text or "").upper()
    if any(m in upper for m in OTHER_MARKS):
        return ""
    lines = []
    for line in (text or "").splitlines():
        line = re.sub(r"^\s*(?:[-•>]+|\d+[.)])\s*", "", line).strip()
        line = re.sub(r"^[*_`\s]*(?:nhận xét|bình luận|comment)[*_`\s]*:[*_`\s]*", "", line, flags=re.I).strip()
        if line and not line.startswith("```"):
            lines.append(line)
        if len(lines) == 2:
            break
    comment = clean_comment(" ".join(lines))
    return comment if len(comment) >= 2 and not like_only(comment) and not is_critique(comment) else ""


# ---------- bao cao ----------

def followers_line(c: dict) -> str:
    fs = c.get("followers") or {}
    done = sum(1 for f in fs.values() if f["status"] == "done")
    failed = sum(1 for f in fs.values() if f["status"] == "failed")
    waiting = len(fs) - done - failed
    return f"{done}/{len(fs)} xong" + (f", {failed} lỗi" if failed else "") + (f", {waiting} đang chờ" if waiting else "")


def status_label(c: dict) -> str:
    return {"find": "đang tìm link bài", "text": "đang đọc nội dung bài", "run": "đang tương tác",
            "done": "xong", "failed": "bỏ"}.get(c.get("status"), c.get("status") or "")
