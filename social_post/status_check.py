# -*- coding: utf-8 -*-
"""
Kiem tra trang thai phan phoi tung kenh cua 1 profile (2026-12-04, theo bao cao tang truong muc 1 / muc 6): doc, khong
sua gi tren kenh. Ket qua: data/status_check/<profile>.json + anh chup data/status_check/<profile>_<kenh>_<muc>.png.

Facebook (moi Trang trong Bang dang bai, ca Trang da dung):
  - Business Suite -> Kiem tien -> Van de lien quan den chinh sach (vi pham kiem tien, Limited Originality) theo asset_id
  - chuyen sang dung voi tu cach Trang (wipe_posts.fb_act_as_page, kiem tra facebook.com/me) -> Bang dieu khien chuyen
    nghiep -> Trang thai (professional_dashboard/status: vi pham, du dieu kien de xuat). Xong het: ve trang ca nhan.
TikTok: TikTok Studio -> tai khoan dang dang nhap, Bai dang (quyen rieng tu, view) + Phan tich 3 bai it view nhat
  (nhan "khong du dieu kien de xuat" / vi pham neu co). Trang thai tai khoan chi co trong app: khong doc duoc.
YouTube (moi kenh): Studio -> Tong quan (canh cao) + Noi dung Shorts (cot Han che tung video).
Giu kenh mang chung voi AutoPost (net_slot) va danh dau trinh duyet ban nhu stats.py.
Chay: python status_check.py --profile Muse2 [--only fanpage,tiktok,youtube]
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import net_slot
import stats
from fox_common import FoxError, FoxSession, FoxUnavailable, close_work_tab, eval_retry, log, open_work_tab, save_shot

DATA_DIR = Path(__file__).resolve().parent / "data"
OUT_DIR = DATA_DIR / "status_check"
FB_POLICY = "https://business.facebook.com/latest/monetization/monetization_policy_issues?asset_id={id}"
FB_STATUS = "https://www.facebook.com/professional_dashboard/status/"
TT_ANALYTICS = "https://www.tiktok.com/tiktokstudio/analytics/{id}"
YT_HOME = "https://studio.youtube.com/channel/{cid}"
YT_SHORTS = "https://studio.youtube.com/channel/{cid}/videos/short"
FLAG_RE = re.compile(r"[^\n]*(?:hạn chế|vi phạm|không đủ điều kiện|đủ điều kiện|đề xuất|gợi ý|nguyên bản|không nguyên gốc"
                     r"|cảnh cáo|bản quyền|content id|kiếm tiền|restrict|violat|eligib|recommend|original|strike"
                     r"|copyright|for you|dành cho bạn)[^\n]*", re.I)
NAV_NOISE = re.compile(r"^(Trang chủ|Thông báo|Hộp thư|Nội dung|Quảng cáo|Thông tin chi tiết|Kiếm tiền|Tất cả công cụ"
                       r"|Cài đặt|Trợ giúp|Tìm kiếm|Chỉnh sửa|Liên kết|Meta Business Suite)$")
YT_ROWS_JS = r"""() => [...document.querySelectorAll('ytcp-video-row')].map(r => {
  const cell = k => { const e = r.querySelector('.tablecell-' + k); return e ? e.innerText.replace(/\s+/g, ' ').trim() : ''; };
  const t = r.querySelector('#video-title');
  return {title: t ? t.innerText.trim().slice(0, 70) : '', date: cell('date'), visibility: cell('visibility'),
          restrictions: cell('restrictions'), views: cell('views')}; })"""


def body(fb, wait=8):
    time.sleep(wait)
    return eval_retry(fb, "() => document.body.innerText") or ""


def flags_in(text, limit=12):
    out = []
    for m in FLAG_RE.finditer(text or ""):
        line = m.group(0).strip()
        if line and not NAV_NOISE.match(line) and line not in out and len(line) < 400:
            out.append(line)
    return out[:limit]


def between(text, starts, ends, n=1200):
    i = min([text.find(s) for s in starts if s in text] or [-1])
    if i < 0:
        return ""
    j = min([text.find(e, i) for e in ends if e in text[i:]] or [i + n])
    return text[i:min(j, i + n)].strip()


def shot(fb, profile, key, what):
    path = OUT_DIR / f"{profile}_{re.sub(r'[^\w.-]+', '_', key)}_{what}.png"
    try:
        save_shot(fb, path)
        return str(path)
    except Exception as e:
        log(f"Khong chup duoc {path.name}: {e}")
        return ""


def check_fanpages(fb, profile, pages):
    import create_channels as cc
    import wipe_posts
    out = []
    for p in pages:
        pid, name = str(p["id"]), p.get("name") or str(p["id"])
        r = {"platform": "fanpage", "key": pid, "name": name}
        try:
            fb.navigate(FB_POLICY.format(id=pid), wait_until="domcontentloaded")
            t = body(fb)
            r["policy"] = between(t, ["Vi phạm gần đây", "Recent violations", "Recent Violations"],
                                  ["Bạn hài lòng", "How satisfied", "Meta Business Suite"]) or t[:800]
            r["policy_shot"] = shot(fb, profile, pid, "policy")
        except Exception as e:
            r["policy_error"] = f"{type(e).__name__}: {e}"[:200]
        try:
            key, title = wipe_posts.fb_act_as_page(fb, pid, name)
            r["acting_as"] = f"{title} ({key})"
            fb.navigate(FB_STATUS, wait_until="domcontentloaded")
            t = body(fb, 10)
            r["status_text"] = between(t, ["Trạng thái Trang", "Trạng thái", "Page status", "Status"],
                                       ["Đóng góp ý kiến", "Give feedback", "Meta ©"], 2500) or t[:2500]
            r["status_flags"] = flags_in(r["status_text"])
            r["status_shot"] = shot(fb, profile, pid, "status")
        except Exception as e:
            r["status_error"] = f"{type(e).__name__}: {e}"[:300]
            r["status_shot"] = shot(fb, profile, pid, "status_error")
        out.append(r)
        log(f"Fanpage {name}: {r.get('status_flags') or r.get('status_error') or '-'}")
    try:
        cc.fb_to_personal(fb, {})
        log("Facebook: da ve trang ca nhan")
    except Exception as e:
        log(f"Facebook: chua ve duoc trang ca nhan ({e})")
    return out


def check_tiktok(fb, profile, handle):
    from tiktok_post import ACCOUNT_JS
    r = {"platform": "tiktok", "key": handle, "name": "@" + handle}
    fb.navigate(stats.TT_STUDIO, wait_until="domcontentloaded")
    stats.wait_for(lambda: eval_retry(fb, stats.TT_ROWS_JS) or "login" in fb.url(), 40)
    if "login" in fb.url():
        r["error"] = "chưa đăng nhập TikTok"
        return r
    r["logged_in_as"] = str(eval_retry(fb, ACCOUNT_JS) or "").strip().lstrip("@")
    rows = stats.tiktok_rows(fb, 15)
    r["posts"] = [{"title": x["title"][:60], "date": x["date"], "privacy": x["privacy"],
                   "views": (x["nums"] or [None])[0], "href": x["href"]} for x in rows]
    r["content_flags"] = flags_in(body(fb, 1))
    r["content_shot"] = shot(fb, profile, handle, "content")
    if r["logged_in_as"].lower() != handle.lower():
        r["error"] = f"đang đăng nhập @{r['logged_in_as']}, không phải @{handle}: số liệu dưới là của tài khoản khác"
        return r
    low = sorted((x for x in r["posts"] if re.search(r"/video/(\d+)", x["href"] or "")),
                 key=lambda x: stats.num(x["views"]) or 0)[:3]
    r["analytics"] = []
    for i, x in enumerate(low):
        vid = re.search(r"/video/(\d+)", x["href"]).group(1)
        fb.navigate(TT_ANALYTICS.format(id=vid), wait_until="domcontentloaded")
        t = body(fb, 10)
        r["analytics"].append({"video": vid, "title": x["title"], "views": x["views"], "flags": flags_in(t),
                               "shot": shot(fb, profile, handle, f"analytics{i}")})
    return r


def check_youtube(fb, profile, handle, cid):
    r = {"platform": "youtube", "key": handle, "name": "@" + handle, "channel_id": cid}
    if not cid:
        r["error"] = "chưa có channel_id (stats chưa đo được kênh này)"
        return r
    stats.yt_open(fb, YT_HOME.format(cid=cid), cid, handle)
    t = body(fb, 6)
    r["home_flags"] = flags_in(t)
    r["home_shot"] = shot(fb, profile, handle, "home")
    fb.navigate(YT_SHORTS.format(cid=cid), wait_until="domcontentloaded")
    stats.wait_for(lambda: eval_retry(fb, YT_ROWS_JS), 30)
    rows = eval_retry(fb, YT_ROWS_JS) or []
    r["shorts"] = rows[:20]
    r["restricted"] = [x for x in rows if x.get("restrictions") and x["restrictions"] not in ("—", "-", "Không có", "None")]
    r["shorts_shot"] = shot(fb, profile, handle, "shorts")
    return r


def channel_ids(profile):
    out = {}
    path = stats.stats_path(profile)
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            for pl in json.loads(line).get("platforms") or []:
                if pl.get("platform") == "youtube" and pl.get("channel_id"):
                    out[str(pl.get("account")).lower()] = pl["channel_id"]
    except (OSError, ValueError):
        pass
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    pm = stats.channels_of(a.profile)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result = {"at": datetime.now().isoformat(timespec="minutes"), "profile": a.profile, "channels": []}
    slot = net_slot.acquire(f"status_check {a.profile}", 600, lambda h: log(f"Cho kenh mang ({h.get('who') or '?'})"))
    busy = DATA_DIR / f"browser_busy_{a.profile}.json"
    busy.write_text(json.dumps({"at": time.time(), "by": "status_check"}), encoding="utf-8")
    try:
        with FoxSession(a.profile, need_upload=False) as fb:
            open_work_tab(fb)
            try:
                pages = [p for p in pm.get("fanpages") or [] if p.get("id")]
                if pages and (not only or "fanpage" in only):
                    result["channels"] += check_fanpages(fb, a.profile, pages)
                if pm.get("tiktok") and (not only or "tiktok" in only):
                    try:
                        result["channels"].append(check_tiktok(fb, a.profile, pm["tiktok"]))
                    except Exception as e:
                        result["channels"].append({"platform": "tiktok", "key": pm["tiktok"],
                                                   "error": f"{type(e).__name__}: {e}"[:300]})
                cids = channel_ids(a.profile)
                for h in [h for h in [pm.get("youtube")] + list(pm.get("youtube_more") or []) if h]:
                    if only and "youtube" not in only:
                        break
                    try:
                        result["channels"].append(check_youtube(fb, a.profile, h, cids.get(h.lower(), "")))
                    except Exception as e:
                        result["channels"].append({"platform": "youtube", "key": h,
                                                   "error": f"{type(e).__name__}: {e}"[:300]})
            finally:
                close_work_tab(fb)
    except (FoxUnavailable, FoxError) as e:
        result["error"] = f"FoxProfile: {e}"[:300]
    finally:
        busy.unlink(missing_ok=True)
        net_slot.release(slot)
    (OUT_DIR / f"{a.profile}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("STATUS_JSON: " + json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
