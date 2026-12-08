# -*- coding: utf-8 -*-
"""
Bang hieu qua kenh (/hieuqua, 2026-12-02): cham TUNG KENH trong Bang dang bai tu so lieu DA LUU (data/stats/<profile>.jsonl
do stats.py ghi luc 8h / 20h) + lich su dang (data/posted_history.json). Khong mo trinh duyet -> tra loi ngay.

Moi kenh: trung vi view cac bai lan do gan nhat (stats.py lay ~10 bai moi nhat), so bai 0 view, nguoi theo doi bay gio
so voi ~DAYS ngay truoc, so bai dang / ngay trong DAYS ngay, trung vi 3 bai moi nhat (xu huong). Ket luan (VERDICTS):
  scale  Day manh   trung vi >= SCALE_MEDIAN hoac them >= SCALE_FOLLOWS nguoi theo doi trong DAYS ngay
  keep   Giu        trung vi >= KEEP_MEDIAN
  cut    Nen dung   trung vi < CUT_MEDIAN, du CUT_MIN_POSTS bai do duoc, da dang tu CUT_MIN_DAYS ngay, khong dang len
  watch  Theo doi   con lai (kenh moi / chua du bai cung o day)
  paused Da dung    chu tam dung (post_map "paused_<ngay>": {kenh: [tag cu]}), bo tick Tu dong dang cua profile giu
                    kenh (ticks), hoac khong dang bai nao trong IDLE_DAYS ngay
  nodata Chua do    chua co so lieu / do loi
"""

import json
import re
import statistics
from datetime import datetime, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
STATS_DIR = DATA_DIR / "stats"
MAP_FILE = DATA_DIR / "post_map.json"
HISTORY_FILE = DATA_DIR / "posted_history.json"

DAYS = 7
SCALE_MEDIAN = 300
SCALE_FOLLOWS = 100
KEEP_MEDIAN = 50
CUT_MEDIAN = 10
CUT_MIN_POSTS = 8
CUT_MIN_DAYS = 7
IDLE_DAYS = 3
RISING_RATIO = 3
RISING_MIN = 30
HIT_VIEWS = 1000  # bai noi: kenh song nho vai bai noi (trung vi thap) van dang xem lai cong thuc

VERDICTS = {  # thu tu hien thi
    "scale": ("🚀", "Đẩy mạnh"),
    "keep": ("✅", "Giữ"),
    "watch": ("👀", "Theo dõi"),
    "cut": ("⛔", "Nên dừng"),
    "paused": ("⏸", "Đã dừng"),
    "nodata": ("❔", "Chưa có số liệu"),
}
SHORT = {"tiktok": "TT", "youtube": "YT", "fanpage": "FB"}
HIST_PREFIX = {"tiktok": "tt", "youtube": "yt", "fanpage": "fb"}


def _read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def stats_path(profile, stats_dir=STATS_DIR):  # giong stats.stats_path
    return Path(stats_dir) / (re.sub(r"[^\w\-]+", "_", profile) + ".jsonl")


def load_snaps(profile, stats_dir=STATS_DIR):
    out = []
    try:
        lines = stats_path(profile, stats_dir).read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            snap = json.loads(line)
        except ValueError:
            continue
        if isinstance(snap, dict) and snap.get("at"):
            out.append(snap)
    return out


def channels(post_map):
    """Moi kenh trong Bang dang bai: [{platform, key, name, holder}] (key: id Trang / handle TikTok / handle YouTube)."""
    out = []
    for holder, c in (post_map.get("profiles") or {}).items():
        for fp in c.get("fanpages") or []:
            if fp.get("id"):
                out.append({"platform": "fanpage", "key": str(fp["id"]), "name": fp.get("name") or str(fp["id"]),
                            "holder": holder})
        if c.get("tiktok"):
            out.append({"platform": "tiktok", "key": c["tiktok"], "name": "@" + c["tiktok"], "holder": holder})
        for yt in ([c["youtube"]] if c.get("youtube") else []) + list(c.get("youtube_more") or []):
            out.append({"platform": "youtube", "key": yt, "name": "@" + yt, "holder": holder})
    return out


def _same(platform, a, b):
    a, b = str(a or "").lstrip("@"), str(b or "").lstrip("@")
    return a == b if platform == "fanpage" else a.casefold() == b.casefold()


def _find(snap, ch):
    for pl in (snap or {}).get("platforms") or []:
        if pl.get("platform") == ch["platform"] and _same(ch["platform"], pl.get("account"), ch["key"]):
            return pl
    return None


def paused_ids(post_map):
    """Kenh chu tam dung bang cach go chu de: moi khoa "paused_*" cua post_map = {"<platform>:<khoa>": [tag cu]}."""
    out = set()
    for k, v in post_map.items():
        if k.startswith("paused_") and isinstance(v, dict):
            out |= {str(cid).casefold() for cid in v}
    return out


def ticks_from_profiles(listed):
    """FoxProfile GET /profiles -> {profile: {platform: tick Tu dong dang}}."""
    return {p["name"]: {pl: bool(p.get(f"auto_post_{pl}")) for pl in HIST_PREFIX}
            for p in listed or [] if isinstance(p, dict) and p.get("name")}


def history_key(ch):
    key = ch["key"].lower() if ch["platform"] == "youtube" else ch["key"]
    return f"{HIST_PREFIX[ch['platform']]}:{key}"


def post_times(history):
    """posted_history -> {khoa lich su: [datetime dang]}."""
    out = {}
    for r in history if isinstance(history, list) else []:
        try:
            at = datetime.fromisoformat(r["at"])
        except (KeyError, TypeError, ValueError):
            continue
        k = r.get("key") or ""
        if k.startswith("yt:"):
            k = k.lower()
        out.setdefault(k, []).append(at)
    return out


def score_channel(ch, snaps, times, now, days=DAYS, stopped=""):
    """1 kenh -> dict so lieu + "verdict". stopped: ly do chu da dung kenh ("" = dang chay)."""
    since = now - timedelta(days=days)
    posted = sorted(times.get(history_key(ch)) or [])
    recent = [t for t in posted if t >= since]
    row = dict(ch, posts_window=len(recent), per_day=round(len(recent) / days, 1),
               first_post=posted[0] if posted else None, last_post=posted[-1] if posted else None, stopped=stopped)
    hits = [(s, _find(s, ch)) for s in snaps]
    hits = [(s, pl) for s, pl in hits if pl]
    last = hits[-1] if hits else None
    if last and (last[1].get("posts") or last[1].get("followers") is not None):
        snap, pl = last
        views = [p.get("views") or 0 for p in pl.get("posts") or []]
        before = [x for s, x in hits if datetime.fromisoformat(s["at"]) <= since]  # moc: lan do cuoi truoc DAYS ngay
        old = before[-1] if before else hits[0][1]
        fol, fol_old = pl.get("followers"), (old or {}).get("followers")
        row.update(measured_at=snap["at"], measured=len(views), views=sum(views),
                   median=statistics.median(views) if views else None,
                   recent_median=statistics.median(views[:3]) if views else None,
                   zero=sum(1 for v in views if not v), best=max(views) if views else None,
                   followers=fol, follow_gain=(fol - fol_old) if isinstance(fol, int) and isinstance(fol_old, int)
                   else None)
    else:
        row.update(measured=0, median=None, followers=None, follow_gain=None, views=0, zero=0,
                   error=(last[1].get("error") if last else "") or "")
    row["rising"] = bool(row.get("median") is not None and row.get("recent_median") is not None
                         and row["recent_median"] >= RISING_MIN
                         and row["recent_median"] >= RISING_RATIO * max(row["median"], 1))
    row["verdict"] = verdict(row, now)
    return row


def verdict(row, now):
    idle = (bool(row.get("stopped")) or not row.get("last_post")
            or row["last_post"] < now - timedelta(days=IDLE_DAYS))
    if row.get("median") is None:
        return "paused" if idle and (row.get("first_post") or row.get("stopped")) else "nodata"
    if idle:
        return "paused"
    med, gain = row["median"], row.get("follow_gain") or 0
    if med >= SCALE_MEDIAN or gain >= SCALE_FOLLOWS:
        return "scale"
    if med >= KEEP_MEDIAN:
        return "keep"
    old_enough = row.get("first_post") and row["first_post"] <= now - timedelta(days=CUT_MIN_DAYS)
    if med < CUT_MEDIAN and row.get("measured", 0) >= CUT_MIN_POSTS and old_enough and not row.get("rising"):
        return "cut"
    return "watch"


def scoreboard(now=None, days=DAYS, profile=None, post_map=None, history=None, stats_dir=STATS_DIR, ticks=None):
    """Moi kenh trong Bang dang bai (profile: chi kenh profile do giu) -> [row], tot nhat truoc. ticks: xem
    ticks_from_profiles (None = khong biet, khong xet tick)."""
    now = now or datetime.now()
    post_map = post_map if post_map is not None else _read_json(MAP_FILE, {})
    times = post_times(history if history is not None else _read_json(HISTORY_FILE, []))
    paused, snaps, rows = paused_ids(post_map), {}, []
    for ch in channels(post_map):
        if profile and ch["holder"].casefold() != profile.casefold():
            continue
        if ch["holder"] not in snaps:
            snaps[ch["holder"]] = load_snaps(ch["holder"], stats_dir)
        stopped = ("chủ tạm dừng" if f"{ch['platform']}:{ch['key']}".casefold() in paused
                   else "tắt tự đăng" if ticks is not None and not (ticks.get(ch["holder"]) or {}).get(ch["platform"], True)
                   else "")
        rows.append(score_channel(ch, snaps[ch["holder"]], times, now, days, stopped))
    order = list(VERDICTS)
    rows.sort(key=lambda r: (order.index(r["verdict"]), -(r.get("median") or 0)))
    return rows


def lookup(rows):
    """{"<platform>:<khoa thuong>": row} (cung khoa voi channel_plan.channel_stats)."""
    return {f"{r['platform']}:{str(r['key']).lower()}": r for r in rows}


def _n(v):
    if v is None:
        return "?"
    v = float(v)
    if v >= 1000:
        return f"{v / 1000:.1f}K".replace(".0K", "K")
    return f"{v:g}"


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def row_line(r):
    name = f"{SHORT[r['platform']]} {_esc(r['name'])}"
    if r.get("median") is None:
        why = r.get("error") or "chưa đo được"
        return (f"• <b>{name}</b> ({_esc(r['holder'])}): {_esc(why)[:80]} · {r['per_day']:g} bài/ngày"
            + (f" · {r['stopped']}" if r.get("stopped") else ""))
    gain = r.get("follow_gain")
    fol = f"{_n(r.get('followers'))} theo dõi" + (f" ({'+' if gain >= 0 else ''}{gain})" if gain is not None else "")
    extra = (" · 📈 đang lên" if r.get("rising") else "") + (
        " · 💥 có bài nổ" if (r.get("best") or 0) >= HIT_VIEWS and (r.get("median") or 0) < KEEP_MEDIAN else "") + (
        f" · {r['stopped']}" if r.get("stopped") else "")
    return (f"• <b>{name}</b> ({_esc(r['holder'])}): trung vị <b>{_n(r['median'])}</b> view, cao nhất {_n(r['best'])}, "
            f"{r['zero']}/{r['measured']} bài 0 view · {fol} · {r['per_day']:g} bài/ngày{extra}")


def verdict_line(r):
    """1 dong ngan cho ke hoach kenh (Muse doc khi de xuat)."""
    return f"đánh giá {DAYS} ngày: {VERDICTS[r['verdict']][1]}" + (" (đang lên)" if r.get("rising") else "") + (
        " (có bài nổ ≥ 1K view: xem lại bài đó)" if (r.get("best") or 0) >= HIT_VIEWS else "")


def report_html(rows, days=DAYS, now=None):
    now = now or datetime.now()
    if not rows:
        return "📈 <b>Bảng hiệu quả kênh</b>: chưa có kênh nào trong Bảng đăng bài."
    total = sum(r.get("views") or 0 for r in rows)
    live = [r for r in rows if r["verdict"] != "paused"]
    top = sorted(rows, key=lambda r: -(r.get("views") or 0))[:5]
    share = (sum(r.get("views") or 0 for r in top) / total * 100) if total else 0
    posts = sum(r["posts_window"] for r in rows)
    head = (f"📈 <b>Bảng hiệu quả kênh</b> {now.strftime('%H:%M %d/%m')} ({days} ngày)\n"
            f"{len(live)} kênh đang đăng · {posts / days:.0f} bài/ngày · 5 kênh tốt nhất chiếm {share:.0f}% lượt xem "
            f"(các bài lần đo gần nhất).")
    parts = [head]
    for key, (icon, label) in VERDICTS.items():
        group = [r for r in rows if r["verdict"] == key]
        if group:
            parts.append(f"{icon} <b>{label}</b> ({len(group)})\n" + "\n".join(row_line(r) for r in group))
    parts.append(f"<i>Đẩy mạnh: trung vị ≥ {SCALE_MEDIAN} hoặc +{SCALE_FOLLOWS} theo dõi/{days} ngày · Giữ: ≥ "
                 f"{KEEP_MEDIAN} · Nên dừng: &lt; {CUT_MEDIAN} sau ≥ {CUT_MIN_POSTS} bài, đăng từ {CUT_MIN_DAYS} ngày · "
                 f"Đã dừng: chủ tạm dừng / tắt tự đăng / không đăng {IDLE_DAYS} ngày. Số liệu từ lần đo 8h / 20h, đo mới: /thongke.</i>")
    return "\n\n".join(parts)
