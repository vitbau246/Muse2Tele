# -*- coding: utf-8 -*-
"""
Doi anh dai dien, anh bia, tieu su cua 1 Trang Facebook CO SAN (rebrand tai cho, khong tao Trang moi). Ten Trang
KHONG doi o day: doi ten can mat khau tai khoan + Facebook duyet toi 3 ngay + khoa 60 ngay (lam tay).

Phai dung Facebook voi tu cach Trang: script mo Trang, bam "Chuyen ngay" neu can (wipe_posts.fb_act_as_page) va kiem
tra lai danh tinh (facebook.com/me) truoc MOI buoc sua; xong thi chuyen ve trang ca nhan (cac script khac dung Business
Suite tu trang ca nhan).

  python fb_page_edit.py --profile Muse2 --page 1462826416909430 --name "Daily moment" \
      --avatar Videos\\downloads\\brand\\x\\ready\\avatar.png --cover ...\\cover.png --bio "..." [--dry-run]

--page: ID Trang (asset_id Business Suite trong Bang dang bai, hoac id profile.php / URL).
--name: ten Trang hien tai (de chac dang sua dung Trang; bo trong = khong so ten).
In dong FB_EDIT_RESULT=<json>. Ma thoat: 0 = OK, 1 = loi (anh chup trong logs\\), 2 = thieu file, 5 = FoxProfile.
"""

import argparse
import json
import re
import sys
import time

from fox_common import (EXIT_ERROR, EXIT_FOX_UNAVAILABLE, EXIT_NO_FILE, EXIT_OK, FoxError, FoxSession, FoxUnavailable,
                        close_work_tab, log, open_work_tab, renew_work_tab, wait_for)

import create_channels as cc
import wipe_posts as wp

AVATAR_BTN = ('[aria-label="Hành động với ảnh đại diện"], [aria-label="Profile picture actions"], '
              '[aria-label="Cập nhật ảnh đại diện"], [aria-label="Update profile picture"]')
T_CHOOSE_AVATAR = ("Chọn ảnh đại diện", "Choose profile picture", "Tải ảnh lên", "Upload photo")
T_EDIT_COVER = ("Chỉnh sửa ảnh bìa", "Edit cover photo", "Thêm ảnh bìa", "Add cover photo")
T_UPLOAD_COVER = ("Tải ảnh lên", "Upload photo")
T_SAVE = ("Lưu", "Save")
T_SAVE_CHANGES = ("Lưu thay đổi", "Save changes")
T_EDIT_BIO = ("Chỉnh sửa tiểu sử", "Edit bio", "Thêm tiểu sử", "Add bio")
DIALOG = "[role=dialog]"


class EditError(Exception):
    pass


def step_avatar(fb, path):
    pt = cc.center_of(fb, AVATAR_BTN)
    if not pt:
        raise EditError("khong thay nut anh dai dien cua Trang")
    fb.click_at(*pt)
    time.sleep(2)
    cc.click_text(fb, T_CHOOSE_AVATAR, "[role=menuitem], [role=button], a")  # menu (co Trang mo thang hop thoai)
    # 2026-11-17: input file cua hop thoai "Chon anh dai dien" luon an va KHONG nam trong [role=dialog]; lay input dau
    # tien cua trang thi trung o anh bia. Bam nut "Tai anh len" cua hop thoai va bat hop chon file.
    upload_btn = ", ".join(f'{DIALOG} [role=button]:has-text("{x}")' for x in T_UPLOAD_COVER)
    if not wait_for(lambda: cc.js(fb, cc.FIND_JS, list(T_UPLOAD_COVER), f"{DIALOG} [role=button]"), 20):
        raise EditError("khong mo duoc hop thoai chon anh dai dien")
    fb.upload([cc.image(path)], trigger=upload_btn)
    time.sleep(8)
    cc.click_text_wait(fb, T_SAVE, 40, f"{DIALOG} [role=button], {DIALOG} button")
    if not wait_for(lambda: not cc.js(fb, cc.FIND_JS, list(T_SAVE), f"{DIALOG} [role=button], {DIALOG} button"), 60):
        raise EditError("bam Luu anh dai dien nhung hop thoai chua dong")
    log("Facebook: da doi anh dai dien")


def step_cover(fb, path):
    cc.click_text_wait(fb, T_EDIT_COVER, 20)
    time.sleep(2)
    if not cc.js(fb, "() => !!document.querySelector('input[type=file]')"):
        cc.click_text(fb, T_UPLOAD_COVER, "[role=menuitem], [role=button]")
        time.sleep(2)
    fb.upload([cc.image(path)], input_selector="input[type=file] >> nth=0")
    time.sleep(8)
    cc.click_text_wait(fb, T_SAVE_CHANGES, 40)
    if not wait_for(lambda: not cc.js(fb, cc.FIND_JS, list(T_SAVE_CHANGES), cc.BUTTONS), 60):
        raise EditError("bam Luu thay doi anh bia nhung nut van con")
    log("Facebook: da doi anh bia")


BIO_BTN = ", ".join(f'[aria-label="{x}"]' for x in T_EDIT_BIO)
T_PAGE_EDIT = ("Chỉnh sửa", "Edit")
T_WELCOME = ("Dùng Trang", "Use Page")
T_EMPTY_BIO = ("Giới thiệu về bạn", "About you", "Introduce yourself", "Thêm tiểu sử", "Add bio",
               "Viết một số điều về chính bạn", "Write some details about yourself")
BIO_BOX = "textarea, [role=dialog] [contenteditable=true]"  # KHONG lay contenteditable ngoai: o binh luan


def step_bio(fb, bio):
    # Giao dien Trang 2026-11: trang chinh khong co nut tieu su; nut "Chinh sua" o dau Trang mo tab Gioi thieu, dong
    # "Tieu su" co but chi aria-label "Chinh sua tieu su" (o giao dien cu: nut chu "Chinh sua tieu su" tren trang)
    # Trang chua co tieu su (Muse8 2026-11-17): khong co but chi, chi co dong chu "Gioi thieu ve ban" de bam.
    # Bam DUNG 1 lan: bam lai nut da mo o nhap se dong no (Muse2 2026-11-17 go nham vao o binh luan)
    empty = lambda: cc.js(fb, cc.FIND_JS, list(T_EMPTY_BIO), "span, [role=button]")  # noqa: E731
    # Mo thang tab Gioi thieu (sk=about): o trang chinh chu "Them tieu su" con nam trong the "Hoan tat quy trinh thiet
    # lap Trang" (Muse2 2026-11-17 bam nham vao do)
    # Giao dien Trang cu (Muse2): tab Gioi thieu chia muc, tieu su = "Gioi thieu ve ban than" o sk=about_details
    base = re.sub(r"[?&]sk=[a-z_]+", "", fb.url().split("#")[0])
    for sk in ("about", "about_details"):
        cc.goto(fb, base + ("&" if "?" in base else "?") + "sk=" + sk)
        if wait_for(lambda: (front(fb), cc.center_of(fb, BIO_BTN) or empty())[1], 40, 2):
            break
    else:
        raise EditError("khong thay nut 'Chinh sua tieu su' o tab Gioi thieu")
    fb.click_at(*(cc.center_of(fb, BIO_BTN) or empty()))
    if not wait_for(lambda: cc.center_of(fb, BIO_BOX), 15):
        raise EditError("khong thay o tieu su")
    pt = cc.center_of(fb, BIO_BOX)
    fb.click_at(*pt)
    fb.press("Control+A")
    fb.press("Backspace")
    fb.keyboard_type(bio[:255])
    time.sleep(1)
    cc.click_text_wait(fb, T_SAVE, 15)
    time.sleep(4)
    log("Facebook: da doi tieu su")


def front(fb):
    """Dua tab lam viec len truoc (cua so nam duoi khong ve: Facebook dung o man logo)."""
    if getattr(fb, "tab", None) is not None:
        try:
            fb.tab_select(fb.tab)
        except FoxError:
            pass


def edit(fb, page, name, avatar, cover, bio, dry):
    key, title = wp.fb_act_as_page(fb, page, name)
    log(f"Facebook: dang dung voi tu cach Trang {title} ({key})")
    done = {"page": title, "key": key}
    for what, value, fn in (("avatar", avatar, step_avatar), ("cover", cover, step_cover), ("bio", bio, step_bio)):
        if not value:
            continue
        if dry:
            done[what] = "dry-run"
            continue
        wp.fb_check_identity(fb, key, title)  # tien trinh khac co the chuyen phien giua chung
        # 2026-11-17: Trang ket o man logo khi tab lam viec bi day xuong duoi (bot / AutoPost dung cung trinh duyet keo
        # tab khac len; Camoufox giam nhip ve cua so nam duoi) -> trong luc cho, lien tuc dua tab len truoc. FB_NAME_JS
        # khong nhan ten o giao dien Trang moi -> cho nut anh dai dien / anh bia (co trong DOM khi trang da hien).
        def shown():
            front(fb)
            return (cc.js(fb, "(s) => !!document.querySelector(s)", AVATAR_BTN)
                    or cc.js(fb, cc.FIND_JS, list(T_EDIT_COVER), cc.BUTTONS))
        for i in range(3):  # van ket: tab ket thi tai lai van ket -> tab moi
            if i:
                renew_work_tab(fb)
            front(fb)
            cc.goto(fb, wp.fb_page_url(key if key.isdigit() else page))
            if wait_for(shown, 120, 3):
                break
        time.sleep(4)
        # Trang moi chua tung dung (Muse2 2026-11-17): hop thoai "Chao mung ban den voi Trang moi!" che het -> "Dung Trang"
        if cc.click_text(fb, T_WELCOME, f"{DIALOG} [role=button], {DIALOG} button"):
            log("Facebook: dong hop thoai chao mung Trang moi")
            time.sleep(3)
        cc.js(fb, "() => window.scrollTo(0, 0)")
        time.sleep(1)
        try:
            fn(fb, value)
            done[what] = "ok"
        except (EditError, cc.StepError, FoxError) as e:
            cc.shot(fb, f"fb_edit_{what}")
            fb.press("Escape")
            done[what] = f"loi: {e}"
            log(f"Facebook: {what} LOI {e}")
    return done


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Doi anh dai dien / anh bia / tieu su Trang Facebook co san")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--page", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--avatar", default="")
    ap.add_argument("--cover", default="")
    ap.add_argument("--bio", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    try:
        for p in (a.avatar, a.cover):
            if p:
                cc.image(p)
    except FileNotFoundError as e:
        log(str(e))
        return EXIT_NO_FILE
    result = {}
    try:
        wp.check_running(a.profile)
        with FoxSession(a.profile) as fb:
            open_work_tab(fb)
            try:
                result = edit(fb, a.page, a.name, a.avatar, a.cover, a.bio, a.dry_run)
            except (wp.WipeError, cc.StepError, FoxError) as e:
                cc.shot(fb, "fb_edit_error")
                result = {"error": str(e)[:300]}
            finally:
                try:
                    cc.fb_to_personal(fb, {})
                except (cc.StepError, FoxError) as e:
                    log(f"Facebook: chua chuyen ve trang ca nhan ({e})")
                close_work_tab(fb)
    except FoxUnavailable as e:
        log(f"FoxProfile chua san sang: {e}")
        return EXIT_FOX_UNAVAILABLE
    except wp.WipeError as e:
        result = {"error": str(e)[:300]}
    print("FB_EDIT_RESULT=" + json.dumps(result, ensure_ascii=False), flush=True)
    bad = result.get("error") or any(str(v).startswith("loi") for v in result.values())
    return EXIT_ERROR if bad else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
