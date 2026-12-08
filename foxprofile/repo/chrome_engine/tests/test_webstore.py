"""Web Store installs: CRX parsing and unpacking (no browser, no network)."""

import base64
import io
import json
import struct
import zipfile

import pytest

from chrome_engine import webstore
from chrome_engine.engine import build_args
from chrome_engine.persona import Persona

DEV_KEY = b"developer-public-key-bytes"
STORE_KEY = b"web-store-public-key-bytes"
EXT_ID = webstore.ext_id_from_key(DEV_KEY)


def _ld(field: int, payload: bytes) -> bytes:
    """One length-delimited protobuf field (lengths here stay under 128)."""
    assert len(payload) < 128
    return bytes([field << 3 | 2, len(payload)]) + payload


def _crx(files: dict[str, str], keys=(DEV_KEY, STORE_KEY)) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    header = b"".join(_ld(2, _ld(1, k) + _ld(2, b"sig")) for k in keys)
    return b"Cr24" + struct.pack("<II", 3, len(header)) + header + buf.getvalue()


MANIFEST = {"name": "__MSG_extName__", "version": "2.1.30", "default_locale": "en"}
FILES = {
    "manifest.json": json.dumps(MANIFEST),
    "_locales/en/messages.json": json.dumps({"extName": {"message": "Sample Extension"}}),
    "_metadata/verified_contents.json": "[]",
    "background.js": "// v1",
}


def test_ext_id_is_a_to_p():
    assert webstore.EXT_ID.match(EXT_ID)


@pytest.mark.parametrize(
    "url, expected",
    [
        (f"https://chromewebstore.google.com/detail/sample/{EXT_ID}", EXT_ID),
        (f"https://chromewebstore.google.com/detail/{EXT_ID}?hl=vi", EXT_ID),
        (f"https://chrome.google.com/webstore/detail/sample/{EXT_ID}", EXT_ID),
        ("https://chromewebstore.google.com/category/extensions", None),
        (f"http://chromewebstore.google.com/detail/sample/{EXT_ID}", None),
        (f"https://example.com/detail/sample/{EXT_ID}", None),
        (f"https://chrome.google.com/other/detail/{EXT_ID}", None),
    ],
)
def test_detail_id(url, expected):
    assert webstore.detail_id(url) == expected


def test_crx_url_names_the_extension():
    url = webstore.crx_url(EXT_ID, "148.0.7778.215")
    assert url.startswith("https://clients2.google.com/service/update2/crx?")
    assert f"id%3D{EXT_ID}%26uc" in url and "prodversion=148.0.7778.215" in url


def test_split_crx_returns_every_key():
    keys, payload = webstore.split_crx(_crx(FILES))
    assert keys == [DEV_KEY, STORE_KEY]
    assert zipfile.ZipFile(io.BytesIO(payload)).namelist()


@pytest.mark.parametrize("data", [b"PK\x03\x04", b"Cr24" + struct.pack("<II", 2, 0)])
def test_split_crx_rejects_other_files(data):
    with pytest.raises(webstore.WebStoreError):
        webstore.split_crx(data)


def test_unpack_keeps_the_web_store_id(tmp_path):
    folder, info = webstore.unpack(_crx(FILES), EXT_ID, tmp_path)
    assert folder == tmp_path / EXT_ID
    assert info == {"id": EXT_ID, "name": "Sample Extension", "version": "2.1.30"}
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    assert webstore.ext_id_from_key(base64.b64decode(manifest["key"])) == EXT_ID
    assert not (folder / "_metadata").exists()
    assert (folder / "_locales" / "en" / "messages.json").exists()


def test_unpack_replaces_an_older_copy(tmp_path):
    webstore.unpack(_crx(FILES), EXT_ID, tmp_path)
    (tmp_path / EXT_ID / "stale.js").write_text("old")
    webstore.unpack(_crx({**FILES, "background.js": "// v2"}), EXT_ID, tmp_path)
    assert (tmp_path / EXT_ID / "background.js").read_text() == "// v2"
    assert not (tmp_path / EXT_ID / "stale.js").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == [EXT_ID]


def test_unpack_refuses_a_crx_signed_for_another_id(tmp_path):
    with pytest.raises(webstore.WebStoreError, match="not signed"):
        webstore.unpack(_crx(FILES, keys=(STORE_KEY,)), EXT_ID, tmp_path)
    assert not (tmp_path / EXT_ID).exists()


def test_unpack_refuses_paths_outside_the_folder(tmp_path):
    with pytest.raises(webstore.WebStoreError, match="unsafe path"):
        webstore.unpack(_crx({**FILES, "../evil.js": "x"}), EXT_ID, tmp_path / "ext")
    assert not (tmp_path / "evil.js").exists()
    assert not (tmp_path / "ext" / EXT_ID).exists()


def test_unpack_needs_a_manifest(tmp_path):
    with pytest.raises(webstore.WebStoreError, match="manifest"):
        webstore.unpack(_crx({"background.js": ""}), EXT_ID, tmp_path)


def test_launch_allows_cdp_extension_loading():
    persona = Persona(seed=5, platform="windows", platform_version="15.0.0", hardware_concurrency=8)
    assert "--enable-unsafe-extension-debugging" in build_args(persona)
