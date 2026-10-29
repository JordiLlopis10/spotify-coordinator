import json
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


# ---- bloqueo entre procesos ------------------------------------------------------------------
def test_interprocess_lock_excludes_other_threads_and_is_reentrant(tmp_path):
    import threading

    from storage import InterProcessLock

    mine = InterProcessLock.for_file(tmp_path / "events.json")
    other = InterProcessLock.for_file(tmp_path / "events.json", timeout=0.2)
    unrelated = InterProcessLock.for_file(tmp_path / "otro.json", timeout=0.2)
    got = {}
    with mine, mine:  # el mismo hilo puede volver a entrar
        def try_other():
            try:
                with other:
                    got["other"] = True
            except TimeoutError:
                got["other"] = False
            with unrelated:
                got["unrelated"] = True
        t = threading.Thread(target=try_other)
        t.start()
        t.join()
    assert got == {"other": False, "unrelated": True}
    with other:  # ya libre
        pass


def test_events_survive_cleanup_from_another_process(tmp_path):
    """La ventana de configuración (otro proceso) limpia mientras la app escribe."""
    import subprocess
    import sys
    import textwrap

    from statistics_manager import EventType, StatisticsManager

    root = Path(__file__).resolve().parent.parent
    events, db = tmp_path / "events.json", tmp_path / "stats.db"
    app = StatisticsManager(events, db)
    for _ in range(50):  # eventos viejos que el otro proceso irá borrando
        app.log_event(EventType.BUTTON_SHOWN)
    app.flush()
    old = [json.loads(line) for line in events.read_text(encoding="utf-8").splitlines()]
    for e in old:
        e["timestamp"] -= 200 * 86400
    events.write_text("".join(json.dumps(e) + "\n" for e in old), encoding="utf-8")
    cleaner = subprocess.Popen([sys.executable, "-c", textwrap.dedent(f"""
        import sys, time
        sys.path.insert(0, {str(root)!r})
        from statistics_manager import StatisticsManager
        s = StatisticsManager({str(events)!r}, {str(db)!r})
        end = time.monotonic() + 1.5
        while time.monotonic() < end:
            s.clear_old_events(90)
    """)])
    for i in range(400):
        app.log_event(EventType.BUTTON_ACCEPTED, {"decision_time": i})
        if i % 10 == 0:
            app.flush()
    app.flush()
    assert cleaner.wait(30) == 0
    kept = sorted(e.metadata["decision_time"] for e in app.read_events()
                  if e.event_type is EventType.BUTTON_ACCEPTED)
    assert kept == list(range(400))
