import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import storage
from storage import atomic_write_text


def test_atomic_write_replaces_content(tmp_path):
    path = tmp_path / "f.json"
    atomic_write_text(path, "uno")
    atomic_write_text(path, "dos")
    assert path.read_text(encoding="utf-8") == "dos"
    assert not (tmp_path / "f.json.tmp").exists()


def test_retries_when_target_briefly_locked(tmp_path, monkeypatch):
    real, calls = storage.os.replace, []

    def flaky(src, dst):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("bloqueado por OneDrive")
        real(src, dst)

    monkeypatch.setattr(storage.os, "replace", flaky)
    atomic_write_text(tmp_path / "f.json", "ok")
    assert len(calls) == 3
    assert (tmp_path / "f.json").read_text(encoding="utf-8") == "ok"


def test_gives_up_and_keeps_old_content(tmp_path, monkeypatch):
    path = tmp_path / "f.json"
    path.write_text("viejo", encoding="utf-8")

    def locked(src, dst):
        raise PermissionError("bloqueado")

    monkeypatch.setattr(storage.os, "replace", locked)
    monkeypatch.setattr(storage.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        atomic_write_text(path, "nuevo")
    assert path.read_text(encoding="utf-8") == "viejo"
    assert not (tmp_path / "f.json.tmp").exists()
