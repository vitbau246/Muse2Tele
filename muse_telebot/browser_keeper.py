# -*- coding: utf-8 -*-
"""
Quan ly trinh duyet Muse (2026-11-27): giam RAM / bo nho cam ket (commit) va treo trinh duyet ma khong lo viec.

Moi profile Camoufox mo chat Muse chiem ~1.6-2.4 GB commit; 8 profile ~14 GB. 2026-11-17 ~90 tien trinh camoufox giu
21 GB commit -> bot MemoryError. Bot (muse_telebot.py, scan_browsers) moi phut:
  1. MO lai profile dang co viec ma dang tat (video ke hoach cho nop, cho Muse de xuat, dang reset / rebrand, chu vua
     nhan cho Muse) -- vd sau khi FoxProfile khoi dong lai. Viec gui tin cua bot (muse_sync.chat_browser) cung tu mo
     profile da tat.
  2. TAT profile ranh lau (khong viec, khong ban, AutoPost / script social_post khong dung trinh duyet do) qua
     idle_close_minutes; RAM / commit con it thi tat som (pressure_idle_minutes), profile ranh lau nhat truoc.
  3. KHOI DONG LAI profile chay lien tuc qua max_uptime_hours luc no ranh (bo nho ro ri tich dan).
Profile trong never_close khong bao gio bi tat (van duoc khoi dong lai dinh ky khi ranh).
Phan quyet dinh (plan) thuan, test duoc; bot lo phan doc trang thai va thuc hien.

File cau hinh (chu / Claude sua, doc lai moi vong): muse_telebot/browser_keeper.json
"""

import ctypes
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG_FILE = HERE / "browser_keeper.json"
FOX_DIR = HERE.parent / "foxprofile"  # runner.py cua FoxProfile Muse2Tele (khong lan voi FoxProfile dung chung)

DEFAULTS = {
    "on": True,
    "idle_close_minutes": 35,     # ranh lien tuc chung nay phut -> tat
    "pressure_idle_minutes": 5,   # RAM / commit thap: ranh chung nay phut da tat
    "min_free_ram_gb": 3.0,
    "min_free_commit_gb": 6.0,
    "max_uptime_hours": 8,        # chay lien tuc qua chung nay gio -> khoi dong lai luc ranh
    "restart_idle_minutes": 10,   # ... va ranh it nhat chung nay phut
    "max_opens_per_pass": 2,
    "never_close": ["Muse10"],
}
EVENTS_KEEP = 40


def load_config(path: Path = CONFIG_FILE) -> dict:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    cfg = dict(DEFAULTS)
    for k, v in (raw.items() if isinstance(raw, dict) else []):
        if k not in DEFAULTS:
            continue
        if isinstance(DEFAULTS[k], bool):
            cfg[k] = bool(v)
        elif isinstance(DEFAULTS[k], list):
            cfg[k] = [str(x).strip() for x in v or [] if str(x).strip()] if isinstance(v, list) else DEFAULTS[k]
        else:
            try:
                cfg[k] = max(0, type(DEFAULTS[k])(v))
            except (TypeError, ValueError):
                pass
    return cfg


def save_config(cfg: dict, path: Path = CONFIG_FILE) -> None:
    Path(path).write_text(json.dumps({k: cfg.get(k, v) for k, v in DEFAULTS.items()}, ensure_ascii=False, indent=1)
                          + "\n", encoding="utf-8")


# ---------------- do bo nho ----------------

class _MemStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def memory_status() -> dict | None:
    """{"ram_free_gb", "ram_total_gb", "commit_free_gb", "commit_limit_gb"} (Windows); None neu khong doc duoc."""
    gb = 2 ** 30
    try:
        m = _MemStatus()
        m.dwLength = ctypes.sizeof(_MemStatus)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None
        return {"ram_free_gb": m.ullAvailPhys / gb, "ram_total_gb": m.ullTotalPhys / gb,
                "commit_free_gb": m.ullAvailPageFile / gb, "commit_limit_gb": m.ullTotalPageFile / gb}
    except (AttributeError, OSError):
        try:
            import psutil
            vm = psutil.virtual_memory()
            return {"ram_free_gb": vm.available / gb, "ram_total_gb": vm.total / gb,
                    "commit_free_gb": vm.available / gb, "commit_limit_gb": vm.total / gb}
        except Exception:
            return None


def profile_memory() -> dict[str, float]:
    """profile -> GB bo nho rieng (private / commit) cua runner.py FoxProfile Muse2Tele + moi tien trinh con."""
    try:
        import psutil
    except ImportError:
        return {}
    out = {}
    root = str(FOX_DIR).casefold()
    for p in psutil.process_iter(["cmdline"]):
        try:
            cmd = p.info["cmdline"] or []
            if len(cmd) < 3 or not cmd[1].casefold().endswith("runner.py") or root not in cmd[1].casefold():
                continue
            total = 0
            for x in [p, *p.children(recursive=True)]:
                try:
                    mi = x.memory_info()
                    total += getattr(mi, "private", 0) or mi.rss
                except (psutil.Error, OSError):
                    pass
            out[cmd[2]] = out.get(cmd[2], 0.0) + total / 2 ** 30
        except (psutil.Error, OSError):
            continue
    return out


def pressure(cfg: dict, mem: dict | None) -> str:
    """Ly do thieu bo nho ("" neu du)."""
    if not mem:
        return ""
    if mem["commit_free_gb"] < cfg["min_free_commit_gb"]:
        return f"bộ nhớ cam kết còn {mem['commit_free_gb']:.1f} GB"
    if mem["ram_free_gb"] < cfg["min_free_ram_gb"]:
        return f"RAM trống còn {mem['ram_free_gb']:.1f} GB"
    return ""


# ---------------- quyet dinh ----------------

def plan(now: float, profiles: dict, cfg: dict, mem: dict | None = None) -> list[tuple[str, str, str]]:
    """profiles: {ten: {"running", "wanted": [ly do can mo], "busy": [ly do khong duoc dong], "last_active",
    "up_since"}}. Tra ve [(hanh dong "open" / "close" / "restart", profile, ly do)]: mo moi profile can mo (toi da
    max_opens_per_pass), roi toi da 1 lan tat HOAC khoi dong lai."""
    if not cfg.get("on"):
        return []
    out = []
    for name, p in sorted(profiles.items()):
        if not p["running"] and p["wanted"] and len(out) < cfg["max_opens_per_pass"]:
            out.append(("open", name, "; ".join(p["wanted"])))
    tight = pressure(cfg, mem)
    limit = cfg["pressure_idle_minutes"] if tight else cfg["idle_close_minutes"]
    never = {x.casefold() for x in cfg["never_close"]}

    def idle_min(p):
        return (now - (p.get("last_active") or now)) / 60

    closable = [(idle_min(p), name) for name, p in profiles.items()
                if p["running"] and not p["wanted"] and not p["busy"] and name.casefold() not in never
                and idle_min(p) >= limit]
    if closable:
        mins, name = max(closable)
        why = f"rảnh {int(mins)} phút" + (f" ({tight})" if tight else "")
        return out + [("close", name, why)]
    old = [((now - p["up_since"]) / 3600, name) for name, p in profiles.items()
           if p["running"] and p.get("up_since") and not p["busy"] and not p["wanted"]
           and now - p["up_since"] >= cfg["max_uptime_hours"] * 3600 and idle_min(p) >= cfg["restart_idle_minutes"]]
    if old:
        hours, name = max(old)
        out.append(("restart", name, f"chạy liên tục {hours:.1f} giờ"))
    return out


def status_lines(profiles: dict, cfg: dict, mem: dict | None, ram: dict, now: float) -> list[str]:
    """Dong tinh trang cho /trinhduyet (chu thuong, khong HTML)."""
    lines = []
    if mem:
        lines.append(f"RAM trống {mem['ram_free_gb']:.1f}/{mem['ram_total_gb']:.0f} GB · bộ nhớ cam kết trống "
                     f"{mem['commit_free_gb']:.1f}/{mem['commit_limit_gb']:.0f} GB"
                     + (f" — THIẾU ({pressure(cfg, mem)})" if pressure(cfg, mem) else ""))
    total = sum(ram.get(n, 0) for n in profiles)
    lines.append(f"Trình duyệt Muse đang dùng {total:.1f} GB · tắt khi rảnh {cfg['idle_close_minutes']} phút · khởi "
                 f"động lại sau {cfg['max_uptime_hours']} giờ · không tắt: {', '.join(cfg['never_close']) or '—'}"
                 + ("" if cfg["on"] else " · ĐANG TẮT quản lý"))
    for name, p in sorted(profiles.items()):
        if p["running"]:
            up = (now - p["up_since"]) / 3600 if p.get("up_since") else None
            idle = int((now - (p.get("last_active") or now)) / 60)
            parts = [f"mở{f' {up:.1f}h' if up is not None else ''}", f"{ram.get(name, 0):.1f} GB", f"rảnh {idle}p"]
        else:
            parts = ["tắt"]
        if p["wanted"]:
            parts.append("cần mở: " + "; ".join(p["wanted"]))
        if p["busy"]:
            parts.append("đang dùng: " + "; ".join(p["busy"]))
        lines.append(f"• {name}: " + " · ".join(parts))
    return lines
