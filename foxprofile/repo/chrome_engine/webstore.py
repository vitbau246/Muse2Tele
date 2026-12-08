"""Install Chrome Web Store extensions into a Chrome-engine profile.

fingerprint-chromium is ungoogled-chromium underneath: the Web Store sees no
webstorePrivate API, shows "Switch to Chrome" and greys out "Add to Chrome".
Chromium's own CRX install prompt never shows either, because Playwright
takes every download (accept_downloads) before Chromium can open it.

So FoxProfile installs the extension itself:

1. on a Web Store detail page it adds an "Add to FoxProfile" button
   ("Cài vào FoxProfile" when the browser language is Vietnamese);
2. the click downloads the CRX from Google's update server (through the
   profile's proxy), checks it is a CRX3 signed for that extension id, and
   unpacks it into <profile>/FoxExtensions/<id>;
3. the manifest gets the CRX's public key as "key", so the unpacked copy keeps
   the Web Store id (sites such as muse.ai talk to their extension by id);
4. the engine loads it with CDP Extensions.loadUnpacked. Chromium remembers it
   in the profile, so it is there again on the next launch.

Unpacked extensions do not auto-update: clicking the button again on the
detail page installs the current version over the old one.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import struct
import urllib.parse
import zipfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

EXT_ID = re.compile(r"^[a-p]{32}$")
INSTALL_DIR = "FoxExtensions"
_HOSTS = ("chromewebstore.google.com", "chrome.google.com")
_MAX_CRX = 200 * 1024 * 1024


class WebStoreError(Exception):
    pass


def detail_id(url: str) -> str | None:
    """The extension id of a Web Store detail page, else None."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https" or parts.hostname not in _HOSTS:
        return None
    segments = [s for s in parts.path.split("/") if s]
    if "detail" not in segments:
        return None
    tail = segments[segments.index("detail") + 1 :]
    if parts.hostname == "chrome.google.com" and segments[:1] != ["webstore"]:
        return None
    for seg in reversed(tail):
        if EXT_ID.match(seg):
            return seg
    return None


def crx_url(ext_id: str, chrome_version: str) -> str:
    query = urllib.parse.urlencode(
        {
            "response": "redirect",
            "prodversion": chrome_version,
            "acceptformat": "crx2,crx3",
            "x": f"id={ext_id}&uc",
        }
    )
    return f"https://clients2.google.com/service/update2/crx?{query}"


def ext_id_from_key(public_key: bytes) -> str:
    digest = hashlib.sha256(public_key).hexdigest()[:32]
    return "".join(chr(ord("a") + int(c, 16)) for c in digest)


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        if i >= len(buf):
            raise WebStoreError("truncated CRX header")
        byte = buf[i]
        i += 1
        result |= (byte & 0x7F) << shift
        shift += 7
        if byte < 0x80:
            return result, i


def _fields(buf: bytes):
    """(field number, bytes) of the length-delimited fields of a protobuf message."""
    i = 0
    while i < len(buf):
        tag, i = _varint(buf, i)
        kind = tag & 7
        if kind == 2:
            n, i = _varint(buf, i)
            yield tag >> 3, buf[i : i + n]
            i += n
        elif kind == 0:
            _, i = _varint(buf, i)
        else:
            raise WebStoreError(f"unexpected field type {kind} in CRX header")


def split_crx(data: bytes) -> tuple[list[bytes], bytes]:
    """The public keys of a CRX3 file's RSA proofs, and its zip payload."""
    if len(data) < 12 or data[:4] != b"Cr24":
        raise WebStoreError("not a CRX file")
    version, header_len = struct.unpack("<II", data[4:12])
    if version != 3:
        raise WebStoreError(f"unsupported CRX version {version}")
    header = data[12 : 12 + header_len]
    if len(header) != header_len:
        raise WebStoreError("truncated CRX header")
    keys = []
    for number, proof in _fields(header):
        if number in (2, 3):  # sha256_with_rsa, sha256_with_ecdsa
            key = dict(_fields(proof)).get(1)
            if key:
                keys.append(key)
    return keys, data[12 + header_len :]


def _message(root: Path, manifest: dict[str, Any], value: str) -> str:
    """Resolve a "__MSG_name__" manifest string from the default locale."""
    m = re.fullmatch(r"__MSG_(\w+)__", value or "")
    if not m:
        return value
    locale = manifest.get("default_locale") or "en"
    try:
        messages = json.loads((root / "_locales" / locale / "messages.json").read_text("utf-8-sig"))
    except (OSError, ValueError):
        return value
    for key, entry in messages.items():
        if key.lower() == m.group(1).lower() and isinstance(entry, dict):
            return str(entry.get("message") or value)
    return value


def unpack(data: bytes, ext_id: str, install_root: str | Path) -> tuple[Path, dict[str, str]]:
    """Unpack a CRX for `ext_id` into install_root/<ext_id>, keyed to keep that id.

    Returns the folder and {"id", "name", "version"}. The previous copy is
    replaced only once the new one is complete.
    """
    if not EXT_ID.match(ext_id):
        raise WebStoreError(f"invalid extension id: {ext_id!r}")
    if len(data) > _MAX_CRX:
        raise WebStoreError("CRX is too large")
    keys, payload = split_crx(data)
    key = next((k for k in keys if ext_id_from_key(k) == ext_id), None)
    if key is None:
        raise WebStoreError(f"the downloaded CRX is not signed for {ext_id}")

    root = Path(install_root)
    root.mkdir(parents=True, exist_ok=True)
    final = root / ext_id
    staging = root / f".{ext_id}.new"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as zf:
            base = staging.resolve()
            for info in zf.infolist():
                target = (staging / info.filename).resolve()
                if target != base and base not in target.parents:
                    raise WebStoreError(f"unsafe path in CRX: {info.filename}")
            zf.extractall(staging)
        # Chromium refuses unpacked folders with names starting with "_" except
        # _locales; _metadata only holds the Web Store's content hashes.
        shutil.rmtree(staging / "_metadata", ignore_errors=True)
        manifest_path = staging / "manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text("utf-8-sig"))
        except (OSError, ValueError) as e:
            raise WebStoreError(f"CRX has no readable manifest.json: {e}") from e
        manifest["key"] = base64.b64encode(key).decode("ascii")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
        info = {
            "id": ext_id,
            "name": _message(staging, manifest, str(manifest.get("name", ext_id))),
            "version": str(manifest.get("version", "")),
        }
        if final.exists():
            old = root / f".{ext_id}.old"
            shutil.rmtree(old, ignore_errors=True)
            os.replace(final, old)
            os.replace(staging, final)
            shutil.rmtree(old, ignore_errors=True)
        else:
            os.replace(staging, final)
    except zipfile.BadZipFile as e:
        raise WebStoreError(f"CRX payload is not a zip: {e}") from e
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return final, info


# --- the button on Web Store pages -------------------------------------------

# Labels follow the browser's language (the runner has no UI language of its own).
_LABELS_JS = r"""
const __fpL = (navigator.language || "").toLowerCase().startsWith("vi")
  ? {add: "Cài vào FoxProfile", busy: "Đang cài…", done: "Đã cài", failed: "Cài thất bại, xem log FoxProfile"}
  : {add: "Add to FoxProfile", busy: "Installing…", done: "Installed", failed: "Install failed, see the FoxProfile log"};
"""

# Pages cannot call back into Python without a binding every site would see,
# and the Web Store swallows console messages, so a click only marks the
# button and attach() polls it while the tab shows the Web Store.
#
# Rendered for one id; calling it again with another id (the store is a
# single-page app) or with null removes the old button.
BUTTON_JS = (
    r"""
(id) => {
"""
    + _LABELS_JS
    + r"""
  const old = document.getElementById("__foxprofile_install");
  if (old && old.dataset.extId === id) return;
  if (old) old.remove();
  if (!id) return;
  const b = document.createElement("button");
  b.id = "__foxprofile_install";
  b.dataset.extId = id;
  b.textContent = __fpL.add;
  b.style.cssText = "position:fixed;right:24px;bottom:24px;z-index:2147483647;" +
    "padding:12px 20px;border:0;border-radius:20px;background:#0b57d0;color:#fff;" +
    "font:500 15px system-ui,sans-serif;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.3)";
  b.onclick = () => {
    if (b.disabled) return;
    b.disabled = true;
    b.textContent = __fpL.busy;
    b.dataset.requested = "1";  // picked up by attach()'s poll
  };
  (document.body || document.documentElement).appendChild(b);
}
"""
)

# The id whose button was clicked since the last poll, else null.
TAKE_REQUEST_JS = r"""
() => {
  const b = document.getElementById("__foxprofile_install");
  if (!b || b.dataset.requested !== "1") return null;
  delete b.dataset.requested;
  return b.dataset.extId;
}
"""

RESULT_JS = (
    r"""
([id, ok, detail]) => {
"""
    + _LABELS_JS
    + r"""
  const b = document.getElementById("__foxprofile_install");
  if (!b || b.dataset.extId !== id) return;
  b.textContent = ok ? `${__fpL.done} ${detail}`.trim() : __fpL.failed;
  b.style.background = ok ? "#146c2e" : "#b3261e";
  b.disabled = false;
}
"""
)

Installer = Callable[[str], Awaitable[dict[str, str]]]


def _on_web_store(url: str) -> bool:
    return url.startswith("https://") and urllib.parse.urlsplit(url).hostname in _HOSTS


def attach(context: Any, install: Installer, say: Callable[[str], None]) -> None:
    """Show the install button on Web Store detail pages of every tab."""
    busy: set[str] = set()
    polling: set[Any] = set()

    async def run(page: Any, ext_id: str) -> None:
        busy.add(ext_id)
        try:
            info = await install(ext_id)
            text, ok = f"{info['name']} {info['version']}".strip(), True
            say(f"Installed extension {info['name']} {info['version']} ({ext_id})")
        except Exception as e:
            reason = " ".join(str(e).split())[:200]
            text, ok = "", False
            say(f"Warning: could not install extension {ext_id}: {type(e).__name__}: {reason}")
        finally:
            busy.discard(ext_id)
        with contextlib.suppress(Exception):
            await page.evaluate(RESULT_JS, [ext_id, ok, text])

    async def poll(page: Any) -> None:
        """Render the button and watch for clicks while the tab is on the Web Store."""
        try:
            while not page.is_closed() and _on_web_store(page.url):
                # The page may navigate away or close between the check and the call.
                with contextlib.suppress(Exception):
                    await page.evaluate(BUTTON_JS, detail_id(page.url))
                    ext_id = await page.evaluate(TAKE_REQUEST_JS)
                    # Only the Web Store page of that very extension may ask.
                    if ext_id and ext_id == detail_id(page.url) and ext_id not in busy:
                        spawn(run(page, ext_id))
                await asyncio.sleep(1)
        finally:
            polling.discard(page)

    def start(page: Any) -> None:
        if page not in polling and _on_web_store(page.url):
            polling.add(page)
            spawn(poll(page))

    def watch(page: Any) -> None:
        page.on("framenavigated", lambda frame: start(page) if frame == page.main_frame else None)
        start(page)

    for page in context.pages:
        watch(page)
    context.on("page", watch)


_tasks: set[Any] = set()


def spawn(coro: Awaitable[Any]) -> None:
    task = asyncio.ensure_future(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
