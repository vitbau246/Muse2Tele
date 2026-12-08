# -*- coding: utf-8 -*-
"""
Sua chu (caption) cua bai / thuoc phim DA DANG tren Trang Facebook, CHI qua Meta Business Suite (khong vao facebook.com):
mo trinh sua bai (composer/?business_content_id=<ID>, giong "Mo menu tha xuong -> Chinh sua bai viet" trong Noi dung),
ghi chu vao o Van ban (Draft.js, xem fanpage_post.fill_text), bam Dang, roi mo lai trinh sua de doc chu da luu.

2026-12-04: cac thuoc phim AutoPost truoc ban sua fill_text deu len KHONG co chu ("Thuoc phim cua ban").
ID = so trong "Chon muc co ID ..." cua hang trong Noi dung -> Bai viet va thuoc phim (business_content_id).

Chay: python fb_edit_caption.py --profile Muse10 --page 651287654732276 --id 1222067... --caption-file cap.txt [--no-save]
      python fb_edit_caption.py --profile Muse10 --page 651287654732276 --plan plan.json   (list {id, caption})
Ket qua tung bai: dong "EDIT_JSON: {...}" (ok / loi). Giu kenh mang chung (net_slot) va danh dau trinh duyet ban.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import fanpage_post as fp
import net_slot
from fanpage_jobs import DATA_DIR, LOG_DIR
from fox_common import FoxSession, close_work_tab, open_work_tab

EDIT_URL = ("https://business.facebook.com/latest/composer/?asset_id={page}&business_content_id={id}&nav_ref=internal_nav"
            "&ref=biz_tools_published_fb_posts_tab_edit_composer&context_ref=INSIGHTS")
EDIT_TITLE_RE = r"Chỉnh sửa bài viết đã đăng|Edit published post|Edit post"
SAVE_BUTTONS = ("Đăng", "Lưu", "Post", "Save")
SAVED_RE = r"Đã cập nhật|Đã lưu|đã được cập nhật|updated|saved"


def open_editor(page: str, cid: str) -> None:
    fp.fb.navigate(EDIT_URL.format(page=page, id=cid), wait_until="load")
    check = f"() => new RegExp({json.dumps(EDIT_TITLE_RE)}, 'i').test(document.body.innerText)"
    deadline = time.time() + 60
    while time.time() < deadline:
        if fp.eval_retry(check) and fp.fb.visible(fp.CONTENTEDITABLE, 300):
            time.sleep(2)  # Draft nap chu cu vao o sau khi hien khung
            return
        time.sleep(2)
    raise TimeoutError(f"Khong mo duoc trinh sua bai {cid} (khong thay 'Chinh sua bai viet da dang')")


def current_text() -> str:
    """Chu dang co trong o Van ban (state Draft; o khong phai Draft thi DOM)."""
    boxes = fp.eval_retry(fp.DRAFT_TEXTS_JS) or []
    return "\n".join((b.get("dom") or "") if b.get("draft") is None else b["draft"] for b in boxes).strip()


def edit_one(page: str, cid: str, caption: str, save: bool, shot_dir: Path) -> dict:
    res = {"id": cid}
    fp.retry_step("mo trinh sua", lambda: open_editor(page, cid))
    res["before"] = current_text()
    fp.fill_text(caption)
    if not fp.caption_ok(caption):
        raise RuntimeError("O Van ban khong nhan chu moi")
    if not save:
        fp.save_shot(shot_dir / f"edit_{cid}_nosave.png")
        res["saved"] = False
        return res
    final = fp.ready_button(SAVE_BUTTONS, 60, bottom=True)
    fp.assert_caption_before_post(caption)
    fp.log(f"Click '{final}' (luu bai {cid})")
    fp.fb.click(fp.role_btn(final, "last"), timeout=fp.SLOW_CLICK_MS)
    try:
        fp.confirm_done(SAVED_RE, "luu bai", 90)
    except TimeoutError as e:
        fp.log(f"{e} -> kiem tra lai bang cach mo lai trinh sua")
    time.sleep(5)
    open_editor(page, cid)  # doc lai tu Facebook: chu da luu that chua
    after = current_text()
    res["after"] = after
    probe = " ".join(caption.split())[:40]
    if probe not in " ".join(after.split()):
        fp.save_shot(shot_dir / f"edit_{cid}_verify_fail.png")
        raise RuntimeError(f"Mo lai bai {cid} khong thay chu moi (dang la: {after[:80]!r})")
    res["saved"] = True
    return res


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--page", required=True, help="asset_id cua Trang")
    ap.add_argument("--id", default="", help="ID bai (business_content_id)")
    ap.add_argument("--caption-file", default="")
    ap.add_argument("--plan", default="", help="JSON [{id, caption}] sua lan luot")
    ap.add_argument("--no-save", action="store_true", help="Dien chu roi chup anh, KHONG bam Dang")
    a = ap.parse_args()
    if a.plan:
        items = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    elif a.id and a.caption_file:
        items = [{"id": a.id, "caption": Path(a.caption_file).read_text(encoding="utf-8").strip()}]
    else:
        ap.error("can --plan hoac --id + --caption-file")
    shot_dir = LOG_DIR
    shot_dir.mkdir(parents=True, exist_ok=True)
    slot = net_slot.acquire(f"fb_edit_caption {a.profile}", 900, lambda h: fp.log(f"Cho kenh mang ({h.get('who') or '?'})"))
    busy = DATA_DIR / f"browser_busy_{a.profile}.json"
    busy.write_text(json.dumps({"at": time.time(), "by": "fb_edit_caption"}), encoding="utf-8")
    failed = 0
    try:
        with FoxSession(a.profile, need_upload=False) as fb:
            fp.fb = fb
            open_work_tab(fb)
            try:
                fp.use_personal_account()
                for it in items:
                    try:
                        res = edit_one(a.page, str(it["id"]), it["caption"], not a.no_save, shot_dir)
                        res["ok"] = True
                    except Exception as e:
                        failed += 1
                        res = {"id": str(it["id"]), "ok": False, "error": str(e)[:300]}
                        fp.save_shot(shot_dir / f"edit_{it['id']}_error.png")
                    print("EDIT_JSON: " + json.dumps(res, ensure_ascii=False), flush=True)
                    time.sleep(3)
            finally:
                close_work_tab(fb)
    finally:
        busy.unlink(missing_ok=True)
        net_slot.release(slot)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
