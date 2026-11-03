"""Bloqueo de distracciones durante las sesiones de estudio (v2.0, fase 3).

**Apps** (`AppBlocker`): un hilo mira la lista de procesos cada `check_seconds` y cierra los que
estén en la lista del usuario. Nunca toca los procesos del sistema (`PROTECTED`) ni esta app.

**Webs** (`HostsBlocker`): el fichero hosts de Windows solo lo puede cambiar un administrador.
Al activar el bloqueo de webs se instala, una sola vez y con el permiso de Windows (UAC), una
tarea programada con privilegios que ejecuta `hosts_helper.ps1` desde `C:\\Program Files\\...`
(carpeta en la que solo escriben los administradores). La app solo le pasa datos: la lista de
dominios en `blocking_request.json`; el script los vuelve a validar y solo toca su propia
sección del hosts. Así ningún programa puede usar la tarea para ejecutar código con privilegios.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import re
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from config import clean_domain
from platforms import normalize
from storage import atomic_write_text

log = logging.getLogger("blocker")

# Procesos que no se cierran nunca, estén o no en la lista (4.6).
PROTECTED = frozenset({
    "system", "registry", "idle", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
    "services.exe", "lsass.exe", "lsaiso.exe", "svchost.exe", "fontdrvhost.exe", "dwm.exe",
    "explorer.exe", "sihost.exe", "ctfmon.exe", "taskhostw.exe", "conhost.exe",
    "runtimebroker.exe", "searchhost.exe", "searchindexer.exe", "startmenuexperiencehost.exe",
    "shellexperiencehost.exe", "textinputhost.exe", "audiodg.exe", "spoolsv.exe",
    "msmpeng.exe", "securityhealthservice.exe", "smartscreen.exe", "taskmgr.exe", "logonui.exe",
    "lockapp.exe", "userinit.exe", "dllhost.exe", "wmiprvse.exe", "consent.exe",
    "python.exe", "pythonw.exe",  # esta app (y su lanzador)
    "powershell.exe", "schtasks.exe",  # los usa la app (bloqueo de webs, lista de programas)
    "applicationframehost.exe", "systemsettings.exe",
})
COUNT_EVERY = 60.0  # una app que se reabre sola cuenta como un intento por minuto


def should_terminate(name: str, blocklist: Iterable[str]) -> bool:
    name = name.lower()
    return name not in PROTECTED and name in {b.lower() for b in blocklist}


@dataclass(frozen=True)
class ProcInfo:
    pid: int
    name: str


class _ProcessEntry(ctypes.Structure):  # PROCESSENTRY32W
    _fields_ = [("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong),
                ("th32ProcessID", ctypes.c_ulong), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", ctypes.c_ulong), ("cntThreads", ctypes.c_ulong),
                ("th32ParentProcessID", ctypes.c_ulong), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_ulong), ("szExeFile", ctypes.c_wchar * 260)]


def _windows_processes() -> list[ProcInfo]:
    """PID y nombre del .exe de cada proceso, con una instantánea de Windows (Toolhelp32).

    ~10 ms siempre; `psutil.process_iter` tarda ~1 s la primera vez (crea un objeto por proceso).
    """
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snapshot in (None, wintypes.HANDLE(-1).value):
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot falló")
    out: list[ProcInfo] = []
    try:
        entry = _ProcessEntry()
        entry.dwSize = ctypes.sizeof(entry)
        ok = k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            if entry.szExeFile:
                out.append(ProcInfo(entry.th32ProcessID, entry.szExeFile))
            ok = k32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snapshot)
    return out


def _psutil_terminate(pid: int) -> bool:
    """Cierra el proceso (y lo mata si no responde en 1,5 s). False si no se pudo."""
    import psutil

    try:
        proc = psutil.Process(pid)
        proc.terminate()
        try:
            proc.wait(timeout=1.5)
        except psutil.TimeoutExpired:
            proc.kill()
        return True
    except psutil.NoSuchProcess:
        return True  # ya se había cerrado
    except (psutil.AccessDenied, OSError) as exc:
        log.warning("No se pudo cerrar el proceso %s (%s)", pid, exc)
        return False


class AppBlocker:
    """Cierra las apps de la lista mientras está activo. `on_blocked(nombre.exe)` se llama desde
    su hilo, como mucho una vez por minuto y app (para no contar 30 veces un programa que se
    reabre solo)."""

    def __init__(self, on_blocked: Callable[[str], None],
                 processes: Callable[[], Iterable[ProcInfo]] = _windows_processes,
                 terminate: Callable[[int], bool] = _psutil_terminate,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._on_blocked = on_blocked
        self._processes = processes
        self._terminate = terminate
        self._clock = clock
        self._apps: frozenset[str] = frozenset()
        self._interval = 2.0
        self._own = frozenset({os.getpid(), os.getppid()})
        self._last_counted: dict[str, float] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        return self._thread is not None

    def update(self, apps: Iterable[str], interval: float) -> None:
        with self._lock:
            self._apps = frozenset(a.lower() for a in apps)
            self._interval = interval

    def start(self, apps: Iterable[str], interval: float = 2.0) -> None:
        self.update(apps, interval)
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="app-blocker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(5)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.scan_once()
            except Exception:  # el hilo no debe morir por un proceso raro
                log.exception("Fallo al revisar los procesos")
            with self._lock:
                interval = self._interval
            self._stop.wait(interval)

    def scan_once(self) -> list[str]:
        """Una pasada: cierra lo que esté en la lista. Devuelve los nombres cerrados."""
        with self._lock:
            apps = self._apps
        if not apps:
            return []
        closed: list[str] = []
        for proc in self._processes():
            if proc.pid in self._own or not should_terminate(proc.name, apps):
                continue
            name = proc.name.lower()
            self._terminate(proc.pid)  # aunque no se pueda cerrar, cuenta como intento (19.2)
            closed.append(name)
            now = self._clock()
            if now - self._last_counted.get(name, -COUNT_EVERY) >= COUNT_EVERY:
                self._last_counted[name] = now
                log.info("App bloqueada durante la sesión: %s", name)
                self._on_blocked(name)
        return closed


# ---- webs: funciones puras --------------------------------------------------------------------
MARKER_START = "# Focus Study Assistant - Start"
MARKER_END = "# Focus Study Assistant - End"
SUBDOMAINS = ("", "www.", "m.", "mobile.")  # el hosts no admite comodines: estos se añaden


def hosts_names(pattern: str) -> list[str]:
    """Nombres que van al hosts para un dominio o patrón ("*.reddit.com" = "reddit.com")."""
    domain = clean_domain(pattern)
    if domain is None:
        return []
    base = domain[2:] if domain.startswith("*.") else domain
    return [prefix + base for prefix in SUBDOMAINS]


def matches(host: str, pattern: str) -> bool:
    """¿`host` está bloqueado por `pattern`? Un dominio bloquea también todos sus subdominios
    ("reddit.com" bloquea "old.reddit.com"); "*.dominio" es lo mismo (Properties 6 y 7)."""
    domain = clean_domain(pattern)
    host = (host or "").strip().lower().rstrip(".")
    if domain is None or not host:
        return False
    base = domain[2:] if domain.startswith("*.") else domain
    return host == base or host.endswith("." + base)


def blocked_domain_in_title(title: str, patterns: Iterable[str]) -> str | None:
    """El dominio bloqueado que aparece en un título de ventana, o None.

    Cuando el hosts impide abrir una web, Chrome y Edge muestran su página de error con el
    dominio como título ("reddit.com - Google Chrome"): así se cuentan los intentos de webs.
    """
    words = normalize(title).split()
    for pattern in patterns:
        domain = clean_domain(pattern)
        if domain is None:
            continue
        base = domain[2:] if domain.startswith("*.") else domain
        target = normalize(base).split()
        n = len(target)
        if any(words[i:i + n] == target for i in range(len(words) - n + 1)):
            return base
    return None


# ---- webs: la tarea con permisos -------------------------------------------------------------------
TASK_NAME = "SpotifyCoordinator-Hosts"
HELPER_SOURCE = Path(__file__).with_name("hosts_helper.ps1")
INSTALLER_SOURCE = Path(__file__).with_name("hosts_task.ps1")
REQUEST_FILE = Path(__file__).with_name("blocking_request.json")
RESULT_FILE = Path(__file__).with_name("blocking_result.json")
HOSTS_FILE = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "drivers" / "etc" / "hosts"
RESULT_TIMEOUT = 15.0
CREATE_NO_WINDOW = 0x08000000


@dataclass(frozen=True)
class HostsResult:
    ok: bool
    message: str = ""
    count: int = 0  # dominios escritos en el hosts


def hosts_has_section(path: Path = HOSTS_FILE) -> bool:
    """¿Quedó nuestra sección en el hosts (p. ej. tras un cierre inesperado)? Leer el hosts no
    necesita permisos."""
    try:
        return MARKER_START in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


class HostsBlocker:
    """Pide a la tarea con permisos que aplique o quite el bloqueo de webs."""

    def __init__(self, request_file: Path = REQUEST_FILE, result_file: Path = RESULT_FILE,
                 run_task: Callable[[], bool] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._request = Path(request_file)
        self._result = Path(result_file)
        self._run_task = run_task or run_scheduled_task
        self._clock, self._sleep = clock, sleep

    def apply(self, patterns: Iterable[str]) -> HostsResult:
        domains = sorted({d for p in patterns if (d := clean_domain(p))})
        return self._ask("apply", domains)

    def remove(self) -> HostsResult:
        return self._ask("remove", [])

    def _ask(self, action: str, domains: list[str]) -> HostsResult:
        request_id = uuid.uuid4().hex
        try:
            self._result.unlink(missing_ok=True)
            atomic_write_text(self._request, json.dumps(
                {"id": request_id, "action": action, "domains": domains}) + "\n")
        except OSError as exc:
            return HostsResult(False, f"No se pudo preparar el bloqueo de webs ({exc})")
        if not self._run_task():
            return HostsResult(False, "La tarea de permisos para bloquear webs no está "
                                      "instalada o no se pudo lanzar")
        deadline = self._clock() + RESULT_TIMEOUT
        while self._clock() < deadline:
            result = self._read_result(request_id)
            if result is not None:
                return result
            self._sleep(0.2)
        return HostsResult(False, "La tarea de permisos no respondió a tiempo")

    def _read_result(self, request_id: str) -> HostsResult | None:
        try:
            data = json.loads(self._result.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or data.get("id") != request_id:
            return None
        return HostsResult(bool(data.get("ok")), str(data.get("message", ""))[:300],
                           int(data.get("count", 0)) if str(data.get("count", 0)).isdigit() else 0)


def _schtasks(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["schtasks", *args], capture_output=True, text=True,
                          creationflags=CREATE_NO_WINDOW, timeout=20)


def task_installed() -> bool:
    try:
        return _schtasks("/Query", "/TN", TASK_NAME).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def run_scheduled_task() -> bool:
    try:
        return _schtasks("/Run", "/TN", TASK_NAME).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def change_task(install: bool) -> bool:
    """Instala o quita la tarea pidiendo permiso a Windows (UAC). True si se lanzó el instalador
    (el usuario puede decir que no: se comprueba después con `task_installed`)."""
    args = (f'-NoProfile -ExecutionPolicy Bypass -File "{INSTALLER_SOURCE}" '
            f'-Action {"Install" if install else "Uninstall"} '
            f'-Helper "{HELPER_SOURCE}" -Request "{REQUEST_FILE}" -Result "{RESULT_FILE}"')
    shell32 = ctypes.windll.shell32
    shell32.ShellExecuteW.restype = ctypes.c_void_p
    code = shell32.ShellExecuteW(None, "runas", "powershell.exe", args, None, 0)  # SW_HIDE
    return (code or 0) > 32
