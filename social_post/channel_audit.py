# -*- coding: utf-8 -*-
"""
Danh gia kenh theo bao cao "Toi uu tang truong he thong kenh video ngan dang noi dung long tieng / phu de lai tu video
gia dinh Trung Quoc" (cuoi 2026). Chi DOC so lieu da luu, khong mo trinh duyet, khong sua gi:
  data/post_map.json, data/posted_history.json, data/stats/<profile>.jsonl, post kit trong <queue>/<Muse>/done/,
  FoxProfile GET /profiles (tick Tu dong dang; khong hoi duoc thi bo qua).

Moi kenh trong Bang dang bai -> cac tin hieu bao cao dung de chan doan (so muc bao cao trong ngoac):
  dub      ty le bai la video Douyin / Bilibili long tieng + phu de (muc 5: Meta coi phu de + long tieng doc lai = bien doi nho)
  verbatim ty le post kit tu ghi "giu nguyen video goc" (muc 5, lop 3: khong them gia tri moi)
  copy     ty le bai la BAN SAO cua video da dang o kenh khac trong he thong (muc 1, nguyen nhan 5)
  zero     ty le bai >= 24h tuoi van 0 view; >= 80% = nghi cap tai khoan, 30-80% = cap tung bai (muc 1, muc 6)
  cold     so ngay tu bai cuoi, khoang nghi dai nhat 14 ngay (muc 2)
  conv     nguoi theo doi moi / 1.000 view (muc 3)
  series   ty le bai co so tap / phan, ty le caption hen tap sau (muc 3, muc 6)
  health   loi do lan cuoi (dang nhap nham tai khoan, checkpoint...)
Chay: python social_post/channel_audit.py [--days 14] [--out docs/DANH_GIA_KENH_<ngay>.md]
"""

import argparse
import json
import os
import re
import statistics
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import channel_score  # noqa: E402

ROOT = HERE.parent
DATA_DIR = HERE / "data"
FOX_URL = "http://127.0.0.1:8090/api/v1/profiles"

DAYS = 14
AGED_HOURS = 24          # bai moi hon chung nay chua tinh 0 view
ZERO_ACCOUNT = 0.8       # >= ty le nay bai 0 view: nghi kenh bi bo de xuat ca tai khoan
ZERO_POST = 0.3
MIN_AGED = 5
DUB_HIGH = 0.5
COPY_HIGH = 0.3
COLD_DAYS = 3
CONV_MIN_VIEWS = 2000
CONV_LOW = 1.0           # nguoi theo doi / 1.000 view
BURST_PER_DAY = 4

PROMO_CUT = re.compile(r"🎬|tìm muse_tbot|muse_tbot", re.I)
DUB_RE = re.compile(r"lồng tiếng|long-tieng|longtieng|vietsub|thuyết minh|douyin|bilibili|video gốc|phụ đề việt"
                    r"|[\u4e00-\u9fff]", re.I)
VERBATIM_RE = re.compile(r"giữ nguyên (?:toàn bộ |nguyên )?(?:video|hình|clip|tiếng)[^.\n]{0,25}gốc"
                         r"|nguyên bản video gốc", re.I)
EPISODE_RE = re.compile(r"(?:\btập|\bphần|\bep\.?|\bpart|-tap-|-phan-)\s*-?\d+", re.I)
NEXT_RE = re.compile(r"tập (?:sau|tiếp|cuối|kế)|phần (?:sau|tiếp)|đón xem|hẹn (?:gặp|các bạn)|follow để|theo dõi để",
                     re.I)
PLATFORM_VI = {"fanpage": "Facebook", "tiktok": "TikTok", "youtube": "YouTube"}


def _read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def queue_dir():
    env = os.environ.get("SOCIAL_QUEUE_DIR")
    if not env:
        for line in _read_text(ROOT / ".env").splitlines():
            if line.strip().startswith("SOCIAL_QUEUE_DIR="):
                env = line.split("=", 1)[1].strip().strip('"')
    return Path(env) if env else ROOT / "Videos" / "downloads" / "social_queue"


def _read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""


def load_kits(qdir):
    """Post kit trong <queue>/<Muse>/done/<stamp>_<ten>.post.json -> {ten: kit} (ca ten day du lan ten bo stamp)."""
    out = {}
    for f in Path(qdir).glob("*/done/*.post.json"):
        kit = _read_json(f, None)
        if not isinstance(kit, dict):
            continue
        stem = f.name[:-len(".post.json")]
        out[stem] = kit
        m = re.match(r"\d{8}-\d{6}_(.+)$", stem)
        if m:
            out.setdefault(m.group(1), kit)
            out.setdefault(_base(m.group(1)), kit)
    return out


def _base(name):
    return re.sub(r"-v\d+$", "", name or "")


def kit_for(rec, kits):
    for k in (Path(rec.get("file") or "").stem, rec.get("name") or "", _base(rec.get("name"))):
        if k and k in kits:
            return kits[k]
    return None


def _fold(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().casefold()


def dub_topics(post_map):
    """Chu de la long tieng video TQ theo ke hoach kenh / quota (kind "longtieng"): {nhan chu de, slug} da casefold."""
    bot = ROOT / "muse_telebot"
    items = []
    for lst in (_read_json(bot / "channel_plans.json", {}).get("fixed") or {}).values():
        items += lst or []
    for rec in _read_json(bot / "channel_plans_state.json", {}).values():
        items += ((rec or {}).get("plan") or {}).get("channels") or [] if isinstance(rec, dict) else []
    for lst in (_read_json(bot / "channel_quota.json", {}).get("topics") or {}).values():
        items += lst or []
    labels = {_fold(v): k for k, v in (post_map.get("topic_labels") or {}).items()}
    out = set()
    for it in items:
        if isinstance(it, dict) and it.get("kind") == "longtieng" and it.get("topic"):
            out.add(_fold(it["topic"]))
            if _fold(it["topic"]) in labels:
                out.add(_fold(labels[_fold(it["topic"])]))
    return out


def strip_promo(text):
    m = PROMO_CUT.search(text or "")
    return (text or "")[:m.start()] if m else (text or "")


def post_text(rec, kit):
    parts = [strip_promo(rec.get("caption")), rec.get("name") or ""]
    if kit:
        parts += [str(kit.get(k) or "") for k in ("topic", "title", "description")]
        parts += [" ".join(kit.get("hashtags") or [])]
    return "\n".join(parts)


def classify(rec, kit, dubs=frozenset(), channel_dub=False):
    """dubs: chu de long tieng (dub_topics); channel_dub: moi chu de cua kenh deu la long tieng (dung khi thieu kit)."""
    text = post_text(rec, kit)
    by_topic = _fold((kit or {}).get("topic")) in dubs if kit and kit.get("topic") else channel_dub
    return {"dub": bool(DUB_RE.search(text)) or by_topic, "verbatim": bool(VERBATIM_RE.search(text)),
            "episode": bool(EPISODE_RE.search(text)), "next": bool(NEXT_RE.search(strip_promo(rec.get("caption"))))}


def copy_flags(history):
    """posted_history -> {id(rec): (la ban sao?, kenh dang truoc)}: cung van tay video tren CUNG nen tang (bao cao muc 1:
    Meta / TikTok giam phan phoi ban sao trong nen tang), kenh dang dau tien la ban goc. Cung 1 video dang FB + TikTok +
    YouTube khong tinh la ban sao."""
    groups = {}
    for r in history:
        if r.get("fp") and r.get("key"):
            groups.setdefault((r["fp"], r["key"].split(":")[0]), []).append(r)
    out = {}
    for recs in groups.values():
        recs.sort(key=lambda r: r.get("at") or "")
        first = recs[0]["key"]
        for r in recs:
            out[id(r)] = (r["key"] != first, first)
    return out


def _dt(s):
    try:
        return datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def post_table(snaps, ch):
    """Moi bai cua kenh qua moi lan do -> {id: {views, at, first_seen, title}} (view lay lan do moi nhat)."""
    posts = {}
    for snap in snaps:
        pl = channel_score._find(snap, ch)
        if not pl:
            continue
        seen = _dt(snap["at"])
        for p in pl.get("posts") or []:
            pid = p.get("id") or p.get("url") or p.get("title")
            if not pid:
                continue
            row = posts.setdefault(pid, {"first_seen": seen, "at": _dt(p.get("at")), "title": p.get("title") or ""})
            row["views"] = p.get("views") or 0
            row["follows"] = p.get("follows")
            row["shares"] = p.get("shares")
    return posts


def follower_series(snaps, ch):
    out = []
    for snap in snaps:
        pl = channel_score._find(snap, ch)
        if pl and isinstance(pl.get("followers"), int):
            out.append((_dt(snap["at"]), pl["followers"]))
    return out


def fox_ticks():
    try:
        with urllib.request.urlopen(FOX_URL, timeout=8) as r:
            rows = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        return None
    rows = rows if isinstance(rows, list) else rows.get("profiles") or rows.get("items") or []
    return channel_score.ticks_from_profiles(rows)


def audit_channel(ch, base, snaps, history, copies, kits, now, days, dubs=frozenset(), channel_dub=False):
    since = now - timedelta(days=days)
    hkey = channel_score.history_key(ch)
    recs = [r for r in history if (r.get("key") or "").lower() == hkey.lower() and (_dt(r.get("at")) or now) >= since]
    cls = [classify(r, kit_for(r, kits), dubs, channel_dub) for r in recs]
    n = len(recs)
    share = (lambda k: sum(1 for c in cls if c[k]) / n if n else None)
    last3 = [c for r, c in zip(recs, cls) if (_dt(r.get("at")) or now) >= now - timedelta(days=3)]
    copy_from = [copies.get(id(r), (False, ""))[1] for r in recs if copies.get(id(r), (False, ""))[0]]

    times = sorted(_dt(r["at"]) for r in history if (r.get("key") or "").lower() == hkey.lower() and _dt(r.get("at")))
    window = [t for t in times if t >= since]
    gaps = [(b - a).total_seconds() / 86400 for a, b in zip(window, window[1:])]
    if window:
        gaps.append((now - window[-1]).total_seconds() / 86400)
    last_age = (now - times[-1]).total_seconds() / 86400 if times else None

    posts = post_table(snaps, ch)
    aged = [p for p in posts.values()
            if ((p["at"] or p["first_seen"]) and (now - (p["at"] or p["first_seen"])) >= timedelta(hours=AGED_HOURS))
            and (p["at"] or p["first_seen"]) >= since]
    zero = sum(1 for p in aged if not p["views"])
    in_win = [p for p in posts.values() if (p["at"] or p["first_seen"]) and (p["at"] or p["first_seen"]) >= since]
    win_views = sum(p["views"] for p in in_win)
    shares = sum(p.get("shares") or 0 for p in in_win)
    fol = follower_series(snaps, ch)
    fol_old = [f for t, f in fol if t <= since]
    gain = (fol[-1][1] - (fol_old[-1] if fol_old else fol[0][1])) if fol else None
    conv = (gain / win_views * 1000) if gain is not None and win_views else None
    top = sorted(posts.values(), key=lambda p: -p["views"])[:1]
    err = ""
    if snaps:
        last = snaps[-1]
        bad = [pl for pl in last.get("platforms") or [] if pl.get("platform") == ch["platform"] and pl.get("error")]
        if bad and not channel_score._find(last, ch):
            err = f"{last['at']}: {bad[0]['error']}"

    return dict(base, days=days, posts=n, per_day=round(n / days, 1),
                dub=share("dub"), verbatim=share("verbatim"),
                dub_3d=(sum(1 for c in last3 if c["dub"]) / len(last3)) if last3 else None, posts_3d=len(last3), episode=share("episode"), next=share("next"),
                copy=(len(copy_from) / n) if n else None, copy_from=sorted(set(copy_from)),
                last_age=last_age, max_gap=max(gaps) if gaps else None,
                aged=len(aged), zero_aged=zero, zero_share=(zero / len(aged)) if aged else None,
                win_views=win_views, win_posts_measured=len(in_win), gain=gain, conv=conv, shares=shares,
                followers=fol[-1][1] if fol else base.get("followers"),
                best=top[0]["views"] if top else None, best_title=(top[0]["title"] if top else "")[:70],
                error=base.get("error") or err)


def flags(r):
    """[(ma, muc bao cao, mo ta)] cho 1 kenh."""
    out = []
    if r.get("error"):
        out.append(("health", "§1 #4", f"Đo lỗi: {r['error'][:90]}"))
    plat = r["platform"]
    if (r.get("dub") or 0) >= DUB_HIGH:
        if plat in ("fanpage", "tiktok"):
            out.append(("orig", "§5", f"{r['dub']:.0%} bài là video TQ lồng tiếng/phụ đề → rủi ro unoriginal cao "
                                      f"({'Meta' if plat == 'fanpage' else 'TikTok FYF'})"))
        else:
            out.append(("orig_yt", "§5 (suy rộng)", f"{r['dub']:.0%} bài là video TQ lồng tiếng/phụ đề → YouTube có "
                                                    "chính sách reused content riêng (báo cáo không đo YouTube)"))
    d3 = r.get("dub_3d")
    if d3 is not None and r.get("posts_3d", 0) >= 2 and d3 >= DUB_HIGH and (r.get("dub") or 0) < DUB_HIGH:
        out.append(("pivot", "§5", f"3 ngày gần đây {d3:.0%} bài đã chuyển sang video TQ lồng tiếng/vietsub "
                                   f"(cả kỳ {r['dub']:.0%}) → đang đi vào vùng rủi ro"))
    if (r.get("verbatim") or 0) > 0:
        out.append(("verbatim", "§5 lớp 3", f"{r['verbatim']:.0%} post kit tự ghi \"giữ nguyên video gốc\""))
    if (r.get("copy") or 0) >= COPY_HIGH:
        out.append(("copy", "§1 #5", f"{r['copy']:.0%} bài là bản sao video đã đăng trước ở kênh khác"))
    zs = r.get("zero_share")
    if zs is not None and r["aged"] >= MIN_AGED:
        if zs >= ZERO_ACCOUNT:
            out.append(("zero_acc", "§1 #2 / §6 #1", f"{r['zero_aged']}/{r['aged']} bài ≥24h vẫn 0 view → nghi mất "
                                                      "tư cách đề xuất cấp tài khoản"))
        elif zs >= ZERO_POST:
            out.append(("zero_post", "§1 #1/#3", f"{r['zero_aged']}/{r['aged']} bài ≥24h 0 view → bị cờ/thua vòng "
                                                  "thử nghiệm từng bài"))
    if r.get("last_age") is not None and r["last_age"] > COLD_DAYS and not r.get("stopped"):
        out.append(("cold", "§2", f"{r['last_age']:.0f} ngày chưa có bài mới → trang nguội"))
    if r["per_day"] >= BURST_PER_DAY and any(f[0] in ("orig", "zero_acc", "zero_post", "copy") for f in out):
        out.append(("burst", "§1 khôi phục", f"{r['per_day']:g} bài/ngày cùng dạng đang bị bóp → đăng dồn làm sâu hồ sơ"))
    if r.get("verdict") == "cut" and not any(f[0] in ("zero_acc", "zero_post") for f in out):
        out.append(("weak", "§1 #3 / §3", f"trung vị {channel_score._n(r.get('median'))} view sau ≥ "
                                          f"{channel_score.CUT_MIN_POSTS} bài → thua vòng phân phối thử nghiệm "
                                          "(hook 3 giây, giữ chân)"))
    if (r.get("win_views") or 0) >= CONV_MIN_VIEWS and r.get("conv") is not None and r["conv"] < CONV_LOW:
        out.append(("conv", "§3", f"{r['win_views']:,} view nhưng {r['gain']:+d} theo dõi "
                                  f"({r['conv']:.2f}/1.000 view) → view không thành follower"))
    return out


TIERS = {
    "A": "Dừng đăng dạng hiện tại, kiểm tra trạng thái tài khoản ngay",
    "B": "Đổi cách làm nội dung trước khi đăng tiếp",
    "C": "Giữ, tối ưu hook / series / chuyển đổi",
    "D": "Đẩy mạnh (nhân công thức)",
    "P": "Đã dừng / tắt tự đăng (chỉ dùng để quyết định mở lại)",
}


def tier(r, fl):
    codes = {f[0] for f in fl}
    if r.get("stopped") or r.get("verdict") == "paused":
        return "P"
    if "health" in codes or "zero_acc" in codes or ("orig" in codes and (r.get("median") or 0) < channel_score.CUT_MEDIAN):
        return "A"
    if codes & {"orig", "verbatim", "copy", "zero_post", "pivot", "weak"}:
        return "B"
    if r.get("verdict") == "scale":
        return "D"
    return "C"


def actions(r, fl):
    """Viec cu the theo bao cao cho 1 kenh."""
    codes, plat, out = {f[0] for f in fl}, r["platform"], []
    if "health" in codes:
        out.append("Sửa đăng nhập/checkpoint trên trình duyệt Muse trước; số liệu kênh này chưa đáng tin.")
    if codes & {"zero_acc", "zero_post", "orig", "orig_yt"}:
        out.append({"fanpage": "Mở Page Status (Settings → Page setup → Page Status) + post insights của Reel 0 view + "
                               "Support home; bị cờ sai thì Request review (§1).",
                    "tiktok": "TikTok Studio → Account check + thanh cảnh báo Analytics từng video; có nút Appeal thì "
                              "kháng nghị, KHÔNG xoá–đăng lại (§6).",
                    "youtube": "YouTube Studio → kiểm tra cảnh báo bản quyền/Content ID và lượt hiển thị Shorts feed của "
                               "các bài 0 view (ngoài phạm vi báo cáo, áp logic §1)."}[plat])
    if codes & {"orig", "orig_yt", "verbatim", "pivot"}:
        out.append("Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, "
                   "dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).")
    if "weak" in codes:
        out.append("Xem retention 3 giây đầu trong Analytics: mở bằng khoảnh khắc gây tò mò nhất, chữ hook lớn nêu xung "
                   "đột, bỏ intro/logo; đổi công thức nếu 14 ngày tới vẫn < 10 view (§1 #3, §3 #3).")
    if "copy" in codes:
        out.append("Ngừng đăng cùng 1 file lên nhiều kênh: mỗi kênh 1 bản dựng riêng (hook, cắt, lời dẫn khác), "
                   "hoặc chỉ kênh mạnh nhất đăng (§1 #5).")
    if "burst" in codes:
        out.append(f"Giảm còn ~1 bài/ngày cho tới khi trạng thái sạch (đang {r['per_day']:g}/ngày) (§1, §2).")
    if "cold" in codes:
        out.append("Hồi sức: 1 bài/ngày × 14 ngày, làm phần tiếp/biến thể của bài từng thắng, đo views/ngày (§2).")
    if "conv" in codes:
        out.append("Chuyển đổi: bio 1 dòng (đăng gì, cho ai, giờ nào), ghim 3 bài, CTA gắn tập sau (§3).")
    ep, nx = r.get("episode") or 0, r.get("next") or 0
    if ep >= 0.5 and nx < 0.5:
        out.append(f"Series ({ep:.0%} bài có số tập) nhưng chỉ {nx:.0%} caption hẹn tập sau: mỗi tập hook riêng + "
                   "recap 1 câu + cliffhanger + giờ ra tập cố định; Playlist/ghim tập 1 (§6).")
    elif ep < 0.3 and r["posts"] >= 5 and not r.get("stopped"):
        out.append("Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).")
    return out


def run(now=None, days=DAYS, ticks="fox"):
    now = now or datetime.now()
    post_map = _read_json(DATA_DIR / "post_map.json", {})
    history = _read_json(DATA_DIR / "posted_history.json", [])
    history = history if isinstance(history, list) else []
    ticks = fox_ticks() if ticks == "fox" else ticks
    base_rows = channel_score.scoreboard(now=now, days=7, post_map=post_map, history=history, ticks=ticks)
    kits, copies, snaps, rows = load_kits(queue_dir()), copy_flags(history), {}, []
    labels = post_map.get("topic_labels") or {}
    tags = {k.casefold(): v for k, v in (post_map.get("channel_topics") or {}).items()}
    dubs = dub_topics(post_map)
    for b in base_rows:
        if b["holder"] not in snaps:
            snaps[b["holder"]] = channel_score.load_snaps(b["holder"])
        ch_tags = tags.get(f"{b['platform']}:{b['key']}".casefold(), [])
        ch_dub = bool(ch_tags) and all(_fold(t) in dubs or _fold(labels.get(t, t)) in dubs
                                       or DUB_RE.search(labels.get(t, t)) for t in ch_tags)
        r = audit_channel(b, b, snaps[b["holder"]], history, copies, kits, now, days, dubs, ch_dub)
        r["topics"] = [labels.get(t, t) for t in ch_tags]
        r["flags"] = flags(r)
        r["tier"] = tier(r, r["flags"])
        r["actions"] = actions(r, r["flags"])
        rows.append(r)
    order = list(TIERS)
    rows.sort(key=lambda r: (order.index(r["tier"]), -(r.get("median") or 0)))
    return rows, {"history": history, "copies": copies, "kits": len(kits), "now": now, "days": days,
                  "ticks": ticks is not None}


# ---------------- Markdown ----------------


def _pct(v):
    return "–" if v is None else f"{v:.0%}"


def _num(v):
    return "–" if v is None else channel_score._n(v)


def system_summary(rows, meta):
    now, days, hist = meta["now"], meta["days"], meta["history"]
    since = now - timedelta(days=days)
    recent = [r for r in hist if (_dt(r.get("at")) or now) >= since]
    copies = sum(1 for r in recent if meta["copies"].get(id(r), (False,))[0])
    fps = {}
    for r in recent:
        fps.setdefault(r.get("fp"), set()).add(r["key"])
    multi = [v for k, v in fps.items() if k and len(v) > 1]
    live = [r for r in rows if r["tier"] != "P"]
    pairs = {}
    for r in recent:
        is_copy, first = meta["copies"].get(id(r), (False, ""))
        if is_copy:
            pairs[(first, r["key"])] = pairs.get((first, r["key"]), 0) + 1
    fb = [r for r in rows if r["platform"] == "fanpage"]
    return {
        "posts": len(recent), "copies": copies, "videos": len(fps), "multi": len(multi),
        "max_spread": max((len(v) for v in multi), default=0),
        "pairs": sorted(pairs.items(), key=lambda kv: -kv[1])[:6],
        "fb_posts": sum(r.get("win_posts_measured") or 0 for r in fb),
        "fb_views": sum(r.get("win_views") or 0 for r in fb), "fb_shares": sum(r.get("shares") or 0 for r in fb),
        "live": len(live), "dub_live": sum(1 for r in live if (r.get("dub") or 0) >= DUB_HIGH),
        "zero_acc": sum(1 for r in live if any(f[0] == "zero_acc" for f in r["flags"])),
        "tiers": {t: sum(1 for r in rows if r["tier"] == t) for t in TIERS},
    }


def channel_line(r):
    name = f"{PLATFORM_VI[r['platform']]} {r['name']}"
    return (f"| {r['tier']} | {name} | {r['holder']} | {', '.join(r['topics']) or '–'} | {r['posts']} "
            f"({r['per_day']:g}/ngày) | {_num(r.get('median'))} | {r['zero_aged']}/{r['aged']} | {_pct(r.get('dub'))} | "
            f"{_pct(r.get('copy'))} | {_num(r.get('followers'))} ({'' if r.get('gain') is None else f'{r['gain']:+d}'}) | "
            f"{'–' if r.get('conv') is None else f'{r['conv']:.1f}'} |")


def channel_card(r):
    name = f"{PLATFORM_VI[r['platform']]} · {r['name']}"
    lines = [f"#### [{r['tier']}] {name} — {r['holder']}",
             f"- Chủ đề: {', '.join(r['topics']) or 'không có (không nhận video mới)'}"
             + (f" · **{r['stopped']}**" if r.get("stopped") else ""),
             f"- {r['days']} ngày: {r['posts']} bài ({r['per_day']:g}/ngày); bài cuối cách "
             f"{'–' if r.get('last_age') is None else f'{r['last_age']:.1f}'} ngày; nghỉ dài nhất "
             f"{'–' if r.get('max_gap') is None else f'{r['max_gap']:.1f}'} ngày",
             f"- View: trung vị {_num(r.get('median'))} (10 bài mới nhất), bài tốt nhất {_num(r.get('best'))}"
             + (f" «{r['best_title']}»" if r.get("best_title") else "")
             + f"; {r['zero_aged']}/{r['aged']} bài ≥24h 0 view",
             f"- Nội dung: lồng tiếng TQ {_pct(r.get('dub'))} · \"giữ nguyên gốc\" {_pct(r.get('verbatim'))} · "
             f"bản sao kênh khác {_pct(r.get('copy'))} · có số tập {_pct(r.get('episode'))} · hẹn tập sau "
             f"{_pct(r.get('next'))}",
             f"- Theo dõi: {_num(r.get('followers'))}"
             + ("" if r.get("gain") is None else f" ({r['gain']:+d} / {r['days']} ngày, "
                f"{'–' if r.get('conv') is None else f'{r['conv']:.2f}'} / 1.000 view)")]
    if r["flags"]:
        lines.append("- Chẩn đoán: " + "; ".join(f"{d} ({ref})" for _, ref, d in r["flags"]))
    if r.get("copy_from"):
        lines.append("- Bản gốc nằm ở: " + ", ".join(r["copy_from"][:6]))
    if r["actions"]:
        lines.append("- Việc cần làm:\n" + "\n".join(f"  {i}. {a}" for i, a in enumerate(r["actions"], 1)))
    return "\n".join(lines)


def tables_md(rows):
    head = ("| Hạng | Kênh | Muse giữ | Chủ đề | Bài | Trung vị view | 0 view (≥24h) | Lồng tiếng TQ | Bản sao | "
            "Theo dõi (±) | Follow/1K view |\n|---|---|---|---|---|---|---|---|---|---|---|")
    return head + "\n" + "\n".join(channel_line(r) for r in rows)


METHOD = """| Mục báo cáo | Chỉ số đo được ở đây | Ngưỡng cờ |
|---|---|---|
| §1 Reel 0 view, §6 #1 FYF ineligible | bài ≥ 24h vẫn 0 view (mọi lần đo trong kỳ) | ≥ 80% (≥ 5 bài) = nghi cấp tài khoản; 30–80% = cấp từng bài |
| §1 #5 trùng lặp trong hệ thống | cùng vân tay video đã đăng trước ở kênh khác **cùng nền tảng** | ≥ 30% bài |
| §1 #3 thua vòng thử nghiệm | trung vị view < 10 sau ≥ 8 bài, kênh ≥ 7 ngày | (`channel_score` "Nên dừng") |
| §1 #4 lỗi kỹ thuật/tài khoản | lần đo gần nhất báo lỗi (đăng nhập nhầm, checkpoint) | có lỗi |
| §2 trang nguội | ngày từ bài cuối, khoảng nghỉ dài nhất | > 3 ngày |
| §3 view không thành follower | người theo dõi mới / 1.000 view của bài trong kỳ | < 1 khi ≥ 2.000 view |
| §3 #1, §6 series | % bài có số tập/phần; % caption hẹn tập sau | series ≥ 50% mà hẹn < 50% |
| §5 nội dung lồng tiếng/phụ đề lại | % bài là video Douyin/Bilibili lồng tiếng/vietsub (caption + post kit + chủ đề `longtieng`) | ≥ 50% trên FB/TikTok = rủi ro cao |
| §5 lớp 3 không thêm giá trị | post kit tự ghi "giữ nguyên video/hình/tiếng gốc" | có bài |
| §1 khôi phục: không đăng dồn | bài/ngày khi kênh đang có cờ nội dung | ≥ 4/ngày |"""

CHECKLIST = """**Facebook (mỗi Page, chuyển sang tư cách Page)** — §1
1. Professional Dashboard → insights của từng Reel 0 view → mục lý do phân phối bị giới hạn / "Review issues".
2. Settings & privacy → Settings → Page setup → **Page Status**: vi phạm, IP, "sharing too much content from other sources", "not eligible for suggestions".
3. Support home: "at risk of content recommendation or monetization penalties".
4. Meta Business Suite → Monetization → Policy issues (Limited Originality) → Request review nếu bị cờ sai.
5. Đối chiếu view 1 Reel ở app và Business Suite (loại trừ lỗi đếm).

**TikTok** — §6
1. TikTok Studio → **Account check** ("Ineligible for recommendation" dưới username).
2. Analytics từng video 0 view: thanh cảnh báo đầu tab Performance → Appeal. Không xoá–đăng lại.

**YouTube** (ngoài phạm vi báo cáo): Studio → Content → cột Restrictions (bản quyền/Content ID) + Analytics → nguồn "Shorts feed" của bài 0 view."""


def report_md(rows, meta):
    s, now, days = system_summary(rows, meta), meta["now"], meta["days"]
    out = [f"## Số liệu toàn hệ thống ({days} ngày tới {now:%H:%M %d/%m/%Y})",
           f"- {s['posts']} lượt đăng ({s['posts'] / days:.0f}/ngày) của {s['videos']} video; {s['multi']} video lên "
           f"≥ 2 kênh, tối đa {s['max_spread']} kênh/video.",
           f"- {s['copies']} lượt đăng là **bản sao cùng nền tảng** (video đã có trên kênh khác của hệ thống). Cặp nhiều "
           "nhất: " + "; ".join(f"{a} → {b} ({n})" for (a, b), n in s["pairs"]) + ".",
           f"- {s['live']} kênh đang đăng, {s['dub_live']} kênh ≥ 50% video TQ lồng tiếng/vietsub.",
           f"- Facebook: {s['fb_posts']} Reel đo được trong kỳ, {s['fb_views']:,} view, **{s['fb_shares']} lượt chia sẻ** "
           "(chia sẻ/gửi là tín hiệu nặng nhất cho người chưa theo dõi — §3).",
           "- Xếp hạng: " + " · ".join(f"{t} {TIERS[t]}: {s['tiers'][t]}" for t in TIERS),
           "", "## Bảng tổng hợp", "", tables_md(rows),
           "", "## Chi tiết từng kênh"]
    for t, label in TIERS.items():
        group = [r for r in rows if r["tier"] == t]
        if group:
            out += ["", f"### {t}. {label} ({len(group)})", ""] + ["\n\n".join(channel_card(r) for r in group)]
    out += ["", "## Kiểm tra tay trạng thái phân phối (máy không đọc được)", "", CHECKLIST,
            "", "## Cách chấm", "", METHOD,
            "", f"Nguồn: `social_post/data/stats/*.jsonl` (đo 8h/20h, ~10 bài mới nhất mỗi lần), "
                f"`posted_history.json`, {meta['kits']} post kit trong `social_queue/*/done/`, Bảng đăng bài, tick Tự động "
                f"đăng FoxProfile ({'có' if meta['ticks'] else 'không hỏi được'}). Chạy lại: "
                f"`.venv\\Scripts\\python.exe social_post\\channel_audit.py --out <file.md>`."]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--days", type=int, default=DAYS)
    ap.add_argument("--out", default="")
    ap.add_argument("--json", action="store_true", help="in so lieu tung kenh dang JSON (de viet bao cao)")
    a = ap.parse_args(argv)
    rows, meta = run(days=a.days)
    if a.json:
        keep = ("tier", "platform", "name", "key", "holder", "topics", "stopped", "verdict", "posts", "per_day", "median",
                "best", "best_title", "zero_aged", "aged", "dub", "verbatim", "copy", "copy_from", "episode", "next",
                "last_age", "max_gap", "followers", "gain", "conv", "win_views", "error", "flags", "actions")
        print(json.dumps({"summary": system_summary(rows, meta), "kits": meta["kits"], "ticks": meta["ticks"],
                          "rows": [{k: r.get(k) for k in keep} for r in rows]}, ensure_ascii=False, indent=1,
                         default=str))
        return
    body = report_md(rows, meta)
    if a.out:
        Path(a.out).write_text(body + "\n", encoding="utf-8")
    else:
        print(body)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
