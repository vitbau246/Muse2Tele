# -*- coding: utf-8 -*-
"""Kenh mang dung chung (2026-11-25): moi luc chi 1 viec nang ve mang chay tren cac trinh duyet Muse.

Ly do: 2026-11-25 sang moi lan dang deu loi (TikTok "Nut Dang van khoa sau 600s", Facebook "Tai len chua xong sau
1500s") vi nhieu viec tai len / doc so lieu / tai video chay cung luc tren cac trinh duyet. AutoPost giu kenh trong
luc chay 1 script dang bai; stats.py va drive_fetch.py xin kenh truoc khi chay va cho AutoPost dang xong.

File data/net_slot.json {"token", "who", "pid", "child", "at"}: con hieu luc khi pid hoac child (script con dang bai,
van chay tiep neu AutoPost bi khoi dong lai giua chung) con song va chua qua MAX_HOLD_SECONDS.
data/net_slot_last.json {"at", "who"}: lan nha kenh cuoi (AutoPost dung de cach deu cac lan tai len).
"""

import json
import os
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
SLOT_FILE = DATA_DIR / "net_slot.json"
LAST_FILE = DATA_DIR / "net_slot_last.json"
MAX_HOLD_SECONDS = 75 * 60  # 1 lan dang bai toi da 1 gio (auto_post.RUN_TIMEOUT) + du phong
POLL_SECONDS = 5


def pid_alive(pid) -> bool:
    try:
        pid = int(pid or 0)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if sys.platform.startswith("win"):  # os.kill(pid, 0) tren Windows la TerminateProcess: khong dung
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def holder() -> dict:
    """Viec dang giu kenh ({} = kenh trong). Ban ghi cu (tien trinh da chet / giu qua lau) coi nhu trong."""
    data = _read(SLOT_FILE)
    if not data:
        return {}
    try:
        age = time.time() - float(data.get("at") or 0)
    except (TypeError, ValueError):
        age = MAX_HOLD_SECONDS + 1
    if age > MAX_HOLD_SECONDS or not (pid_alive(data.get("pid")) or pid_alive(data.get("child"))):
        return {}
    return data


def _try_take(who: str, token: str) -> bool:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if SLOT_FILE.exists() and not holder():  # ban ghi cu: bo
        try:
            SLOT_FILE.unlink()
        except OSError:
            pass
    try:
        fd = os.open(SLOT_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    except OSError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"token": token, "who": who, "pid": os.getpid(), "child": 0, "at": time.time()}, f,
                  ensure_ascii=False)
    return True


def acquire(who: str, wait: float = 0, on_wait=None) -> str:
    """Xin kenh, cho toi da `wait` giay. Tra ma (token) de nha kenh; "" = khong xin duoc.
    on_wait(holder) duoc goi 1 lan khi phai cho."""
    token = uuid.uuid4().hex
    deadline = time.time() + max(0.0, wait)
    told = False
    while True:
        if _try_take(who, token):
            return token
        if time.time() >= deadline:
            return ""
        if not told and on_wait:
            told = True
            try:
                on_wait(holder())
            except Exception:
                pass
        time.sleep(POLL_SECONDS)


def set_child(token: str, child_pid: int) -> None:
    """Ghi pid script con dang chay: AutoPost bi khoi dong lai giua chung thi kenh van giu toi khi script con xong."""
    data = _read(SLOT_FILE)
    if data.get("token") != token:
        return
    data["child"] = int(child_pid or 0)
    tmp = SLOT_FILE.with_name(SLOT_FILE.name + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, SLOT_FILE)
    except OSError:
        pass


def release(token: str) -> None:
    if not token:
        return
    data = _read(SLOT_FILE)
    if data.get("token") != token:
        return
    try:
        SLOT_FILE.unlink()
    except OSError:
        pass
    try:
        tmp = LAST_FILE.with_name(LAST_FILE.name + ".tmp")
        tmp.write_text(json.dumps({"at": time.time(), "who": data.get("who") or ""}, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, LAST_FILE)
    except OSError:
        pass


def last_release() -> float:
    try:
        return float(_read(LAST_FILE).get("at") or 0)
    except (TypeError, ValueError):
        return 0.0


@contextmanager
def slot(who: str, wait: float = 0, on_wait=None):
    """with slot("stats Muse3", wait=1200) as ok: ... (ok False = het thoi gian cho, nguoi goi tu quyet chay hay bo)."""
    token = acquire(who, wait, on_wait)
    try:
        yield bool(token)
    finally:
        release(token)
