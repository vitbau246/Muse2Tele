"""Test khong duoc dung du lieu that cua khach: nhat ky (khach_logs) va bo dem dich (khach_i18n.json) -> thu muc tam."""
import pytest

import khach
import studio


@pytest.fixture(autouse=True)
def _studio_tmp_file(tmp_path, monkeypatch):
    """Cai dat xuong phim that (studio.json) khong lot vao test."""
    monkeypatch.setattr(studio, "FILE", tmp_path / "studio.json")


@pytest.fixture(autouse=True)
def _khach_tmp_files(tmp_path, monkeypatch):
    monkeypatch.setattr(khach, "LOG_DIR", tmp_path / "khach_logs")
    monkeypatch.setattr(khach, "I18N_FILE", tmp_path / "khach_i18n.json")
    monkeypatch.setattr(khach, "_i18n_cache", {"data": None})
