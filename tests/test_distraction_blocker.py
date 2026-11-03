"""Bloqueo de distracciones (fase 3): apps, webs y el ayudante del hosts.

Nunca se toca el hosts real: el ayudante se ejecuta contra un hosts temporal (-HostsPath) y
sin vaciar la caché DNS. El bloqueo de apps real cierra una copia de ping.exe con un nombre
único lanzada por el propio test.
"""
import json
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import distraction_blocker as db
from distraction_blocker import (MARKER_START, PROTECTED, AppBlocker, HostsBlocker, ProcInfo,
                                 blocked_domain_in_title, hosts_has_section, hosts_names, matches,
                                 should_terminate)


# ---- apps ----------------------------------------------------------------------------------
class FakeSystem:
    def __init__(self, *names):
        self.procs = [ProcInfo(1000 + i, n) for i, n in enumerate(names)]
        self.killed = []
        self.now = 0.0

    def processes(self):
        return list(self.procs)

    def terminate(self, pid):
        self.killed.append(pid)
        return True


def blocker(system, blocked):
    return AppBlocker(blocked.append, system.processes, system.terminate, lambda: system.now)


def test_only_listed_apps_are_closed():
    system, blocked = FakeSystem("Discord.exe", "chrome.exe", "steam.exe"), []
    b = blocker(system, blocked)
    b.update(["discord.exe", "steam.exe"], 2)
    assert sorted(b.scan_once()) == ["discord.exe", "steam.exe"]
    assert system.killed == [1000, 1002] and sorted(blocked) == ["discord.exe", "steam.exe"]


def test_an_app_that_reopens_counts_once_a_minute():
    system, blocked = FakeSystem("discord.exe"), []
    b = blocker(system, blocked)
    b.update(["discord.exe"], 2)
    for second in (0, 2, 4, 30):
        system.now = second
        b.scan_once()
    assert len(system.killed) == 4 and blocked == ["discord.exe"]  # se cierra siempre
    system.now = 61
    b.scan_once()
    assert blocked == ["discord.exe", "discord.exe"]


def test_this_app_is_never_closed():
    import os

    system, blocked = FakeSystem(), []
    system.procs = [ProcInfo(os.getpid(), "spotify.exe")]
    b = blocker(system, blocked)
    b.update(["spotify.exe"], 2)
    assert b.scan_once() == [] and system.killed == []


def test_empty_list_does_nothing():
    system, blocked = FakeSystem("discord.exe"), []
    assert blocker(system, blocked).scan_once() == []


def test_access_denied_still_counts():
    system, blocked = FakeSystem("game.exe"), []
    b = AppBlocker(blocked.append, system.processes, lambda pid: False, lambda: 0.0)
    b.update(["game.exe"], 2)
    assert b.scan_once() == ["game.exe"] and blocked == ["game.exe"]


# Feature: focus-study-assistant, Property 10: System Process Protection
@given(st.sampled_from(sorted(PROTECTED)), st.lists(st.text(max_size=10), max_size=5))
def test_protected_processes_are_never_closed(name, extra):
    assert not should_terminate(name, [name, name.upper(), *extra])
    system, blocked = FakeSystem(name, name.upper()), []
    b = blocker(system, blocked)
    b.update([name, *extra], 2)
    assert b.scan_once() == [] and system.killed == []


def test_real_process_is_closed_within_two_seconds(tmp_path):
    exe = tmp_path / f"fsa_test_{uuid.uuid4().hex[:8]}.exe"
    shutil.copy(Path(r"C:\Windows\System32\PING.EXE"), exe)
    proc = subprocess.Popen([str(exe), "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL,
                            creationflags=db.CREATE_NO_WINDOW)
    blocked = []
    b = AppBlocker(blocked.append)
    try:
        b.start([exe.name], interval=0.5)
        start = time.monotonic()
        while proc.poll() is None and time.monotonic() - start < 5:
            time.sleep(0.05)
        assert proc.poll() is not None, "no se cerró"
        assert time.monotonic() - start < 2.5
        assert blocked == [exe.name]
    finally:
        b.stop()
        if proc.poll() is None:
            proc.kill()
    assert not b.active


# ---- webs: funciones puras ---------------------------------------------------------------------
def test_hosts_names():
    assert hosts_names("reddit.com") == ["reddit.com", "www.reddit.com", "m.reddit.com",
                                         "mobile.reddit.com"]
    assert hosts_names("*.tiktok.com")[0] == "tiktok.com"
    assert hosts_names("no válido") == []


labels = st.from_regex(r"\A[a-z0-9]{1,8}\Z")


# Feature: focus-study-assistant, Property 6: Domain Blocking Pattern Matching
@given(st.lists(labels, min_size=2, max_size=3), st.lists(labels, max_size=3))
def test_subdomains_match(domain_labels, sub_labels):
    domain = ".".join(domain_labels)
    host = ".".join([*sub_labels, domain])
    assert matches(host, domain)
    assert matches(host.upper() + ".", domain)
    assert not matches("x" + domain, domain)  # otra etiqueta, no un subdominio


# Feature: focus-study-assistant, Property 7: Wildcard URL Pattern Matching
@given(st.lists(labels, min_size=2, max_size=3), st.lists(labels, min_size=1, max_size=3))
def test_wildcards_match_every_subdomain(domain_labels, sub_labels):
    domain = ".".join(domain_labels)
    assert matches(".".join([*sub_labels, domain]), "*." + domain)
    assert matches(domain, "*." + domain)


def test_matching_is_by_labels():
    assert not matches("notreddit.com", "reddit.com")
    assert not matches("reddit.com.evil.net", "reddit.com")
    assert not matches("", "reddit.com") and not matches("reddit.com", "no válido")


@pytest.mark.parametrize("title, found", [
    ("reddit.com - Google Chrome", "reddit.com"),
    ("www.reddit.com — Microsoft Edge", "reddit.com"),
    ("No se puede acceder a este sitio: tiktok.com", "tiktok.com"),
    ("Hilo de Reddit sobre redes - Google Chrome", None),
    ("Tema 3 | Campus Virtual", None),
])
def test_blocked_domain_in_title(title, found):
    assert blocked_domain_in_title(title, ["reddit.com", "*.tiktok.com"]) == found


def test_hosts_has_section(tmp_path):
    hosts = tmp_path / "hosts"
    assert not hosts_has_section(hosts)
    hosts.write_text(f"127.0.0.1 localhost\n{MARKER_START}\n", encoding="utf-8")
    assert hosts_has_section(hosts)


# ---- el ayudante con privilegios, contra un hosts temporal ------------------------------------------
HELPER = ROOT / "hosts_helper.ps1"


def run_helper(tmp, hosts, request):
    req, res = tmp / "req.json", tmp / "res.json"
    req.write_text(json.dumps(request), encoding="utf-8")
    code = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(HELPER), "-Request", str(req), "-Result", str(res),
                           "-HostsPath", str(hosts), "-NoFlush"],
                          capture_output=True, timeout=60).returncode
    return code, json.loads(res.read_text(encoding="utf-8-sig")) if res.exists() else None


def request(action, domains=(), rid=None):
    return {"id": rid or uuid.uuid4().hex, "action": action, "domains": list(domains)}


ORIGINALS = [
    b"",
    b"127.0.0.1 localhost\r\n",
    b"# Copyright\r\n127.0.0.1 localhost",          # sin salto de línea al final
    b"# unix\n127.0.0.1 localhost\n",
    b"# caf\xe9 en latin-1\r\n::1 localhost\r\n",
]


@pytest.mark.parametrize("original", ORIGINALS)
def test_apply_and_remove_restores_the_hosts_exactly(tmp_path, original):
    # Feature: focus-study-assistant, Property 8: Blocking State Round-Trip
    hosts = tmp_path / "hosts"
    hosts.write_bytes(original)
    code, res = run_helper(tmp_path, hosts, request("apply", ["reddit.com", "*.tiktok.com"]))
    assert code == 0 and res["ok"] and res["count"] == 2
    text = hosts.read_bytes().decode("latin-1")
    assert "127.0.0.1 www.reddit.com" in text and "::1 tiktok.com" in text
    assert text.startswith(original.decode("latin-1").rstrip("\r\n"))
    code, res = run_helper(tmp_path, hosts, request("apply", ["youtube.com"]))  # reemplaza
    text = hosts.read_bytes().decode("latin-1")
    assert "youtube.com" in text and "reddit.com" not in text and text.count(MARKER_START) == 1
    code, res = run_helper(tmp_path, hosts, request("remove"))
    assert code == 0 and res["ok"]
    assert hosts.read_bytes() == original


@pytest.mark.parametrize("bad", [
    request("apply", ["evil.com\r\n1.2.3.4 bank.com"]),
    request("apply", ["reddit.com", "no válido"]),
    request("apply", ["a" * 300 + ".com"]),
    request("apply", [f"d{i}.com" for i in range(501)]),
    request("borrar"),
    {"id": "../../etc", "action": "apply", "domains": ["reddit.com"]},
])
def test_bad_requests_leave_the_hosts_alone(tmp_path, bad):
    hosts = tmp_path / "hosts"
    hosts.write_bytes(b"127.0.0.1 localhost\r\n")
    code, res = run_helper(tmp_path, hosts, bad)
    assert code == 1 and res["ok"] is False and res["message"]
    assert hosts.read_bytes() == b"127.0.0.1 localhost\r\n"


def test_missing_hosts_file_is_created(tmp_path):
    hosts = tmp_path / "hosts"
    code, res = run_helper(tmp_path, hosts, request("apply", ["reddit.com"]))
    assert code == 0 and hosts_has_section(hosts)


@settings(max_examples=8, deadline=None)
@given(st.lists(st.from_regex(r"\A[a-z0-9]{1,6}\.(com|net|org)\Z"), max_size=5))
def test_round_trip_with_any_domain_list(domains):
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        hosts = tmp / "hosts"
        hosts.write_bytes(b"127.0.0.1 localhost\r\n")
        run_helper(tmp, hosts, request("apply", domains))
        run_helper(tmp, hosts, request("remove"))
        assert hosts.read_bytes() == b"127.0.0.1 localhost\r\n"


# ---- HostsBlocker: la app hablando con el ayudante ---------------------------------------------------
def test_hosts_blocker_end_to_end_without_admin(tmp_path):
    """La «tarea» aquí es lanzar el ayudante directamente contra un hosts temporal."""
    hosts = tmp_path / "hosts"
    hosts.write_bytes(b"127.0.0.1 localhost\r\n")
    req, res = tmp_path / "blocking_request.json", tmp_path / "blocking_result.json"

    def run_task():
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                          str(HELPER), "-Request", str(req), "-Result", str(res),
                          "-HostsPath", str(hosts), "-NoFlush"], creationflags=db.CREATE_NO_WINDOW)
        return True

    b = HostsBlocker(req, res, run_task)
    result = b.apply(["https://www.Reddit.com/r/x", "reddit.com", "mal dominio"])
    assert result.ok and result.count == 1 and hosts_has_section(hosts)
    assert json.loads(req.read_text())["domains"] == ["reddit.com"]  # validados en la app también
    assert b.remove().ok and hosts.read_bytes() == b"127.0.0.1 localhost\r\n"


def test_hosts_blocker_reports_problems(tmp_path):
    req, res = tmp_path / "req.json", tmp_path / "res.json"
    assert "no está instalada" in HostsBlocker(req, res, lambda: False).apply(["x.com"]).message
    clock = [0.0]
    slow = HostsBlocker(req, res, lambda: True, clock=lambda: clock[0],
                        sleep=lambda s: clock.__setitem__(0, clock[0] + s))
    assert "no respondió" in slow.apply(["x.com"]).message
    assert not HostsBlocker(tmp_path / "no" / "req.json", res, lambda: True).apply(["x.com"]).ok


def test_task_commands_without_the_task(monkeypatch):
    """Sin la tarea instalada (o sin schtasks), las comprobaciones dicen que no."""
    monkeypatch.setattr(db, "TASK_NAME", "SpotifyCoordinator-NoExiste-" + uuid.uuid4().hex[:6])
    assert not db.task_installed()
    assert not db.run_scheduled_task()


@pytest.mark.e2e
def test_installer_registers_a_task_that_runs_the_helper(tmp_path):
    """El instalador de verdad registra una tarea de verdad (de prueba: sin privilegios, en una
    carpeta temporal y contra un hosts temporal), `schtasks /Run` la lanza y responde. Lo único
    que no se prueba aquí es la elevación (UAC), que necesita al usuario."""
    name = f"SpotifyCoordinator-Test-{uuid.uuid4().hex[:8]}"
    hosts = tmp_path / "hosts"
    hosts.write_bytes(b"127.0.0.1 localhost\r\n")
    target = tmp_path / "Program Files" / "SpotifyCoordinator"  # con espacios, como la real
    req, res = tmp_path / "blocking request.json", tmp_path / "blocking result.json"
    base = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
            str(ROOT / "hosts_task.ps1"), "-Helper", str(HELPER), "-Request", str(req),
            "-Result", str(res), "-TaskName", name, "-TargetDir", str(target),
            "-RunLevel", "Limited", "-HostsPath", str(hosts), "-NoFlush"]
    install = subprocess.run(base + ["-Action", "Install"], capture_output=True, text=True,
                             timeout=60)
    try:
        assert install.returncode == 0, install.stderr
        assert (target / "hosts_helper.ps1").exists()
        run = lambda: db._schtasks("/Run", "/TN", name).returncode == 0  # noqa: E731
        b = HostsBlocker(req, res, run)
        assert b.apply(["reddit.com"]).ok and hosts_has_section(hosts)
        assert b.remove().ok and not hosts_has_section(hosts)
        assert b.apply(["youtube.com"]).ok  # se queda puesto: el desinstalador debe quitarlo
    finally:
        subprocess.run(base + ["-Action", "Uninstall"], capture_output=True, timeout=60)
    assert db._schtasks("/Query", "/TN", name).returncode != 0  # tarea borrada
    assert not target.exists()
    assert hosts.read_bytes() == b"127.0.0.1 localhost\r\n"   # y el hosts limpio


def test_terminate_edge_cases():
    import psutil

    gone = max(p.pid for p in psutil.process_iter()) + 10_000
    assert db._psutil_terminate(gone) is True           # ya no existe: nada que hacer
    assert db._psutil_terminate(4) is False             # «System»: acceso denegado


def test_a_failing_scan_does_not_kill_the_thread(caplog):
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("lista de procesos rota")
        return []

    b = AppBlocker(lambda name: None, flaky, lambda pid: True)
    b.start(["x.exe"], interval=0.05)
    deadline = time.monotonic() + 3
    while len(calls) < 3 and time.monotonic() < deadline:
        time.sleep(0.02)
    b.stop()
    assert len(calls) >= 3 and "Fallo al revisar los procesos" in caplog.text


def test_change_task_asks_windows_for_permission(monkeypatch):
    """Sin abrir el aviso de verdad: se comprueba qué se le pide a Windows."""
    calls = []

    class Shell32:
        class ShellExecuteW:
            restype = None

            def __new__(cls, *args):
                calls.append(args)
                return 42  # > 32 = lanzado

    monkeypatch.setattr(db.ctypes.windll, "shell32", Shell32, raising=False)
    assert db.change_task(install=True)
    hwnd, verb, exe, args, cwd, show = calls[0]
    assert (verb, exe, show) == ("runas", "powershell.exe", 0)
    assert "-Action Install" in args and f'"{db.INSTALLER_SOURCE}"' in args
    assert f'-Request "{db.REQUEST_FILE}"' in args
    assert db.change_task(install=False) and "-Action Uninstall" in calls[1][3]


def test_a_real_scan_takes_less_than_half_a_second():
    """18.4: cada comprobación de procesos ≤ 500 ms (con todos los procesos reales del PC)."""
    import time

    blocker = AppBlocker(lambda name: None)
    blocker.update(["zz-no-existe.exe"], 2)
    slowest = 0.0
    for _ in range(5):
        start = time.perf_counter()
        assert blocker.scan_once() == []
        slowest = max(slowest, time.perf_counter() - start)
    assert slowest < 0.5
