"""Hang doi dang: o chinh + o du phong.

SOCIAL_QUEUE_DIR       o chinh (2026-11: E:\\Videos\\social_queue, o USB ngoai hay rot)
SOCIAL_QUEUE_FALLBACK  o du phong (D:\\Videos\\social_queue); trong = khong co du phong

O dang dung luu o data/queue_active.json {"active": "primary" | "fallback", "since", "reason"}. Bot, AutoPost,
drive_fetch, post_control, delete_post doc LUC KHOI DONG (active()); doi o = ghi file nay roi khoi dong lai bot +
AutoPost (bot lam: muse_telebot/queue_watch.py). social_hold nam canh hang doi (cung thu muc cha).
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = Path(__file__).resolve().parent / "data" / "queue_active.json"
PROBE_TIMEOUT = 20  # o hong co the treo I/O vai chuc giay (WinError 121 semaphore timeout): khong cho qua muc nay
DONE_DIRS = ("done",)


def _abs(value) -> Path:
    # abspath, khong resolve(): o rot ket noi thi resolve() nem OSError (2026-11-23)
    return Path(os.path.abspath(value))


def primary() -> Path:
    return _abs(os.environ.get("SOCIAL_QUEUE_DIR") or ROOT_DIR / "Videos" / "downloads" / "social_queue")


def fallback() -> Path | None:
    value = (os.environ.get("SOCIAL_QUEUE_FALLBACK") or "").strip()
    return _abs(value) if value else None


def load_state() -> dict:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(data: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_name(STATE_FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, STATE_FILE)


def active_name() -> str:
    return "fallback" if load_state().get("active") == "fallback" and fallback() else "primary"


def active() -> Path:
    """Thu muc hang doi dang dung (doc moi lan goi; cac app goi 1 lan luc khoi dong)."""
    return fallback() if active_name() == "fallback" else primary()


def hold_dir(queue: Path) -> Path:
    return queue.parent / "social_hold"


def kho_dir(queue: Path) -> Path:
    """Video AutoPost da dang (sap xoa) de lai cho bot gui vao nhom Telegram Kho phim (muse_telebot/kho_phim.py).
    Bot tao thu muc nay khi gan nhom Kho phim; chua co thu muc = Kho phim chua bat, AutoPost khong giu gi."""
    return queue.parent / "kho_phim_cho"


def keep_for_kho(item: Path) -> bool:
    """AutoPost sap xoa video da dang <hang doi>/<profile>/<ten>: giu 1 ban (hard link cung o, khac o thi chep) + bo
    dang bai vao kho_phim_cho/<profile>/ cho bot gui vao Kho phim (bot gui xong thi xoa). Kho chua bat / loi -> False."""
    root = kho_dir(item.parent.parent)
    if not root.is_dir() or not item.is_file():
        return False
    folder = root / item.parent.name
    dest = folder / item.name
    try:
        folder.mkdir(exist_ok=True)
        if dest.exists():
            dest = folder / f"{item.stem}_{time.strftime('%Y%m%d-%H%M%S')}{item.suffix}"
        try:
            os.link(item, dest)
        except OSError:
            shutil.copy2(item, dest)
        kit = item.with_name(item.stem + ".post.json")
        if kit.is_file():
            shutil.copy2(kit, dest.with_name(dest.stem + ".post.json"))
        return True
    except OSError:
        return False


def _probe(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    probe = path / f".probe_{os.getpid()}_{threading.get_ident()}"
    probe.write_bytes(b"ok")
    if probe.read_bytes() != b"ok":
        raise OSError("doc lai file thu khong dung noi dung")
    probe.unlink()
    next(iter(path.iterdir()), None)  # liet ke duoc thu muc (WinError 433 hay roi vao day)


def healthy(path: Path | None, timeout: float = PROBE_TIMEOUT) -> tuple[bool, str]:
    """(True, "") neu ghi / doc / xoa / liet ke duoc trong path; (False, ly do) neu khong (ke ca treo qua timeout)."""
    if path is None:
        return False, "chưa đặt ổ dự phòng (SOCIAL_QUEUE_FALLBACK)"
    out: list[str] = []

    def run():
        try:
            _probe(path)
            out.append("")
        except OSError as e:
            out.append(f"{type(e).__name__}: {e}")
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        return False, f"treo quá {int(timeout)} giây khi ghi thử"
    return (not out[0], out[0]) if out else (False, "không rõ lỗi")


def mirror_done(src: Path, dst: Path) -> int:
    """Chep moc da dang (done\\: video 0 byte + .post.json, file nho) tu src sang dst, bo file da co. Chong dang trung khi
    phai chay tren o kia (video_names.check xem done\\). Tra so file da chep."""
    n = 0
    if not src.is_dir():
        return 0
    for prof in src.iterdir():
        for sub in DONE_DIRS:
            folder = prof / sub
            if not prof.is_dir() or not folder.is_dir():
                continue
            for f in folder.iterdir():
                if not f.is_file() or f.stat().st_size > 1024 * 1024:  # moc that chi vai KB; file lon: khong chep
                    continue
                target = dst / prof.name / sub / f.name
                if target.exists():
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, target)
                n += 1
    return n


def merge_into(src: Path, dst: Path) -> tuple[int, list[str]]:
    """Chuyen moi file trong src sang dst (giu cau truc thu muc), file trung ten da co o dst thi giu ban dst va xoa ban
    src neu la moc done\\ giong het, khong thi de lai. Tra (so file da chuyen, [file de lai])."""
    moved, kept = 0, []
    if not src.is_dir():
        return 0, []
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        # 1 file loi (o dia hong / AutoPost vua chuyen file di) khong lam dung ca lan chuyen (2026-11-25: cover T63 mat
        # giua chung -> FileNotFoundError, hang doi nua o D nua o C, state chua sua duong dan)
        try:
            if f.name.startswith(".probe_") or f.suffix == ".part":
                f.unlink(missing_ok=True)
                continue
            target = dst / f.relative_to(src)
            if target.exists():
                if f.stat().st_size == target.stat().st_size and f.parent.name in DONE_DIRS:
                    f.unlink(missing_ok=True)
                else:
                    kept.append(str(f))
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".part")
            shutil.copy2(f, tmp)
            os.replace(tmp, target)
            f.unlink(missing_ok=True)
            moved += 1
        except FileNotFoundError:
            continue  # file da bi chuyen / xoa trong luc chuyen
        except OSError:
            kept.append(str(f))
    return moved, kept


def pending_videos(queue: Path) -> list[Path]:
    """Video dang cho dang (thu muc profile, khong tinh done / failed / ...)."""
    if not queue.is_dir():
        return []
    exts = {".mp4", ".mov", ".webm", ".m4v", ".mkv"}
    return [f for prof in queue.iterdir() if prof.is_dir() for f in prof.iterdir()
            if f.is_file() and f.suffix.lower() in exts and f.stat().st_size > 0]


def switch(to: str, reason: str) -> dict:
    data = load_state()
    data.update(active=to, since=time.time(), reason=reason)
    save_state(data)
    return data
