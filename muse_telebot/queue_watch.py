"""Canh o hang doi dang (social_post/queue_dirs.py): o chinh loi -> tu chuyen sang o du phong + nhan chu qua Telegram.

2026-11-23: o E: (HDD USB) chua hang doi rot tu 22/11 23:25, moi Muse dung dang / tai video ca dem. Tu do:
- Moi CHECK_SECONDS ghi thu o dang dung. O chinh loi FAIL_CHECKS lan lien tiep (1 lan giat khong tinh) va o du phong
  ghi duoc -> chuyen sang du phong (queue_dirs.switch), nhan chu, khoi dong lai bot + AutoPost (apps_monitor) de moi
  app doc lai thu muc hang doi. Video dang cho tren o chinh tam khong dang (con nguyen, quay ve thi dang tiep).
- Ca 2 o loi: nhan chu (toi da 1 lan / DOWN_NOTIFY_GAP).
- Dang o chinh: moi MIRROR_SECONDS chep moc done\\ sang o du phong (chong dang trung khi phai chuyen).
- Dang o du phong: o chinh on dinh lai BACK_STABLE giay -> nhan chu kem nut "Quay ve o chinh" (KHONG tu quay ve: o
  chinh tung hong, chu quyet). Bam nut: tam dung AutoPost, cho bai dang dang xong, chuyen video + bo dang bai tu o du
  phong ve o chinh, sua duong dan trong state bot, khoi dong lai. O du phong loi ma o chinh ghi duoc: tu quay ve o chinh
  (khong chuyen file duoc) va bao chu.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path

import post_control
import queue_dirs

logger = logging.getLogger("muse.telebot")

CHECK_SECONDS = 60
FAIL_CHECKS = 3
BACK_STABLE = 30 * 60
BACK_NOTIFY_GAP = 6 * 3600
DOWN_NOTIFY_GAP = 3600
MIRROR_SECONDS = 30 * 60
POST_WAIT_MAX = 45 * 60  # cho AutoPost dang xong bai dang dang truoc khi chuyen file
RESTART_FILE = Path(__file__).resolve().parents[2] / "apps_restart_request.json"  # apps_monitor doc
RESTART_APPS = ["Muse2tele_Bot", "Muse2tele_AutoPost"]
DATA = "qdisk:"  # nut: "back"


def start_thread(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


def request_restart(apps=RESTART_APPS) -> None:
    RESTART_FILE.write_text(json.dumps({"id": f"{time.time():.3f}", "apps": list(apps), "by": "queue_watch"}),
                            encoding="utf-8")


class Watch:
    """send(text, buttons) nhan chu (buttons: [(nhan, callback_data)] | None); rewrite(cu, moi) sua duong dan hang doi
    trong state bot; restart() khoi dong lai bot + AutoPost."""

    def __init__(self, send, rewrite, restart=request_restart, sleep=time.sleep):
        self.send, self.rewrite, self.restart, self.sleep = send, rewrite, restart, sleep
        self.fails = 0
        self.ok_since = None
        self.last_mirror = None
        self.moving = False
        self.lock = threading.Lock()

    # ---------- vong canh ----------
    def tick(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        if self.moving:
            return
        prim, fb = queue_dirs.primary(), queue_dirs.fallback()
        if queue_dirs.active_name() == "primary":
            ok, why = queue_dirs.healthy(prim)
            if ok:
                if self.fails:
                    logger.info(f"O hang doi chinh {prim} ghi duoc lai sau {self.fails} lan loi")
                self.fails = 0
                if fb and (self.last_mirror is None or now - self.last_mirror >= MIRROR_SECONDS):
                    self.last_mirror = now
                    try:
                        n = queue_dirs.mirror_done(prim, fb)
                        if n:
                            logger.info(f"Chep {n} moc done\\ tu {prim} sang o du phong {fb}")
                    except OSError as e:
                        logger.warning(f"Khong chep duoc moc done\\ sang o du phong: {type(e).__name__}: {e}")
                return
            self.fails += 1
            logger.warning(f"O hang doi chinh {prim} loi ({why}) lan {self.fails}/{FAIL_CHECKS}")
            if self.fails < FAIL_CHECKS:
                return
            fok, fwhy = queue_dirs.healthy(fb)
            if not fok:
                self.down_alert(now, f"ổ chính <code>{prim}</code> lỗi ({why}) và ổ dự phòng "
                                     f"<code>{fb or '-'}</code> cũng lỗi ({fwhy})")
                return
            self.failover(why)
            return
        # dang chay o du phong
        fok, fwhy = queue_dirs.healthy(fb)
        ok, why = queue_dirs.healthy(prim)
        if not fok:
            self.fails += 1
            logger.warning(f"O hang doi du phong {fb} loi ({fwhy}) lan {self.fails}/{FAIL_CHECKS}")
            if self.fails >= FAIL_CHECKS:
                if ok:
                    queue_dirs.switch("primary", f"ổ dự phòng lỗi: {fwhy}")
                    self.send(f"⚠️ Ổ dự phòng <code>{fb}</code> lỗi {FAIL_CHECKS} lần liền ({fwhy}), ổ chính "
                              f"<code>{prim}</code> ghi được: bot quay về ổ chính. Video đang chờ trên ổ dự phòng tạm "
                              f"không đăng được. Bot + AutoPost khởi động lại ngay.", None)
                    self.sleep(3)
                    self.restart()
                else:
                    self.down_alert(now, f"đang chạy ổ dự phòng <code>{fb}</code> thì nó lỗi ({fwhy}), ổ chính "
                                         f"<code>{prim}</code> cũng lỗi ({why})")
            return
        self.fails = 0
        if not ok:
            self.ok_since = None
            return
        if self.ok_since is None:
            self.ok_since = now
        st = queue_dirs.load_state()
        last = st.get("back_notified_at")
        if now - self.ok_since >= BACK_STABLE and (last is None or now - float(last) >= BACK_NOTIFY_GAP):
            st["back_notified_at"] = now
            queue_dirs.save_state(st)
            n = len(queue_dirs.pending_videos(fb))
            self.send(f"✅ Ổ chính <code>{prim}</code> đã ghi được ổn định {BACK_STABLE // 60} phút. Hàng đợi vẫn đang "
                      f"ở ổ dự phòng <code>{fb}</code> ({n} video chờ đăng). Bấm <b>Quay về ổ chính</b>: bot tạm dừng "
                      f"AutoPost, chờ bài đang đăng xong, chuyển video + bộ đăng bài về ổ chính rồi khởi động lại. Ổ "
                      f"chính từng lỗi: nên sao lưu / thay ổ trước khi quay về.", [("↩️ Quay về ổ chính", DATA + "back")])

    def down_alert(self, now: float, what: str) -> None:
        st = queue_dirs.load_state()
        last = st.get("down_notified_at")
        if last is not None and now - float(last) < DOWN_NOTIFY_GAP:
            return
        st["down_notified_at"] = now
        queue_dirs.save_state(st)
        logger.error(f"Hang doi dang: {what}")
        self.send(f"🆘 Hàng đợi đăng: {what}. Bot và AutoPost không tải / đăng video được cho tới khi một ổ ghi được "
                  f"lại. Kiểm tra cáp / nguồn ổ USB.", None)

    def failover(self, why: str) -> None:
        prim, fb = queue_dirs.primary(), queue_dirs.fallback()
        queue_dirs.switch("fallback", why)
        logger.warning(f"Chuyen hang doi dang tu {prim} sang o du phong {fb} ({why})")
        self.send(f"⚠️ Ổ hàng đợi chính <code>{prim}</code> lỗi {FAIL_CHECKS} lần liền ({why}). Bot đã chuyển hàng đợi "
                  f"sang ổ dự phòng <code>{fb}</code>: video mới tải về và đăng từ đó. Video đang chờ trên ổ chính tạm "
                  f"không đăng được (vẫn còn đó, quay về thì đăng tiếp). Bot + AutoPost khởi động lại ngay; ổ chính ổn "
                  f"định lại bot sẽ nhắn kèm nút quay về.", None)
        self.sleep(3)  # cho tin nhan di truoc khi apps_monitor tat bot
        self.restart()

    # ---------- quay ve o chinh (nut) ----------
    def failback(self) -> str:
        """Chay trong luong rieng. Tra loi ngan cho nut bam."""
        with self.lock:
            if self.moving:
                return "Đang chuyển rồi."
            if queue_dirs.active_name() != "fallback":
                return "Hàng đợi đang ở ổ chính rồi."
            ok, why = queue_dirs.healthy(queue_dirs.primary())
            if not ok:
                return f"Ổ chính vẫn lỗi: {why}"
            self.moving = True
        start_thread(self._failback)
        return "Đang quay về ổ chính..."

    def _failback(self) -> None:
        prim, fb = queue_dirs.primary(), queue_dirs.fallback()
        saved = list(post_control.load_control().get("paused") or [])  # tam dung rieng tung profile: tra lai y nguyen

        def restore_pause():
            ctl = post_control.load_control()
            ctl["paused"] = saved
            post_control._write(post_control.CONTROL_FILE, ctl)
        try:
            post_control.set_paused(None, True)
            self.send("⏸ Đã tạm dừng AutoPost, chờ bài đang đăng (nếu có) xong rồi chuyển hàng đợi về ổ chính...", None)
            start = time.time()
            while post_control.autopost_status().get("current") and time.time() - start < POST_WAIT_MAX:
                self.sleep(15)
            moved, kept = 0, []
            for src, dst in ((fb, prim), (queue_dirs.hold_dir(fb), queue_dirs.hold_dir(prim))):
                k = []
                for _ in range(2):  # lan 2: file bot vua tai vao trong luc chuyen
                    m, k = queue_dirs.merge_into(src, dst)
                    moved += m
                kept += k
            self.rewrite(str(fb), str(prim))
            self.rewrite(str(queue_dirs.hold_dir(fb)), str(queue_dirs.hold_dir(prim)))
            queue_dirs.switch("primary", "chủ bấm quay về")
            note = (f"\n⚠️ {len(kept)} file trùng tên đã có ở ổ chính, để lại ở ổ dự phòng: "
                    + ", ".join(Path(k).name for k in kept[:10])) if kept else ""
            self.send(f"↩️ Đã quay về ổ chính <code>{prim}</code>: chuyển {moved} file từ <code>{fb}</code>.{note}\n"
                      f"Bot + AutoPost khởi động lại ngay.", None)
        except Exception as e:
            logger.exception("Quay ve o hang doi chinh loi")
            self.send(f"❌ Quay về ổ chính lỗi giữa chừng ({type(e).__name__}: {e}). Hàng đợi vẫn ở ổ dự phòng; file "
                      f"đã chuyển nằm ở ổ chính. Xem log bot.", None)
            restore_pause()
            self.moving = False
            return
        restore_pause()
        self.sleep(3)
        self.restart()

    def loop(self) -> None:
        while True:
            try:
                self.tick()
            except Exception:
                logger.exception("Canh o hang doi loi")
            self.sleep(CHECK_SECONDS)
