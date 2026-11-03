"""Programas para elegir en Configuración → Bloqueo (v2.0): los del menú Inicio y los que tienen
una ventana abierta, con su nombre e icono. Así no hay que buscar el .exe por las carpetas.

Solo se usa para mostrar la lista en la ventana de configuración: no se guarda nada (lo que se
guarda al elegir es el nombre del .exe, como siempre).
"""
from __future__ import annotations

import base64
import ctypes
import json
import logging
import os
import re
import subprocess
from ctypes import wintypes
from dataclasses import asdict, dataclass
from pathlib import Path

from config import clean_exe
from distraction_blocker import CREATE_NO_WINDOW, PROTECTED

log = logging.getLogger("programs")

# Instaladores, desinstaladores y ayudantes: no son programas que uno quiera bloquear.
NOT_APPS = re.compile(r"unins|uninstall|setup|install|update|updater|helper|crash|report|"
                      r"elevat|repair|launcher_?stub|notification_helper|_proxy", re.I)
WINDOWS_DIR = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows")) + os.sep
SCAN_SECONDS = 60

# PowerShell: lee los accesos directos del menú Inicio (los del usuario y los de todos) y, para
# cada .exe (y los que llegan en FSA_PATHS, los abiertos), su nombre y su icono en PNG base64.
_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Drawing
$shell = New-Object -ComObject WScript.Shell
$found = [ordered]@{}
foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('CommonPrograms'))) {
    foreach ($lnk in Get-ChildItem -LiteralPath $dir -Recurse -Filter *.lnk) {
        $target = $shell.CreateShortcut($lnk.FullName).TargetPath
        if ($target -and $target.ToLower().EndsWith('.exe') -and -not $found.Contains($target.ToLower())) {
            $found[$target.ToLower()] = @{ path = $target; title = $lnk.BaseName }
        }
    }
}
foreach ($path in ($env:FSA_PATHS | ConvertFrom-Json)) {
    if ($path -and -not $found.Contains($path.ToLower())) { $found[$path.ToLower()] = @{ path = $path; title = '' } }
}
$out = foreach ($item in $found.Values) {
    if (-not (Test-Path -LiteralPath $item.path -PathType Leaf)) { continue }
    $title = $item.title
    if (-not $title) { $title = (Get-Item -LiteralPath $item.path).VersionInfo.FileDescription }
    $icon = ''
    try {
        $bmp = [System.Drawing.Icon]::ExtractAssociatedIcon($item.path).ToBitmap()
        $ms = New-Object IO.MemoryStream
        $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
        $icon = [Convert]::ToBase64String($ms.ToArray())
    } catch {}
    [pscustomobject]@{ path = $item.path; title = "$title"; icon = $icon }
}
[Console]::OutputEncoding = [Text.Encoding]::UTF8
@($out) | ConvertTo-Json -Compress -Depth 3
"""


@dataclass(frozen=True)
class Program:
    name: str      # discord.exe (lo que se guarda en la lista de bloqueo)
    title: str     # Discord
    icon: str      # data:image/png;base64,... o "" si no tiene
    running: bool  # tiene una ventana abierta ahora

    def to_dict(self) -> dict:
        return asdict(self)


def windowed_exe_paths() -> set[str]:
    """Rutas de los .exe que tienen una ventana visible con título (lo que «está abierto»)."""
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    pids: set[int] = set()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pids.add(pid.value)
        return True

    try:
        user32.EnumWindows(visit, 0)
    except OSError:
        return set()
    paths: set[str] = set()
    for pid in pids - {os.getpid()}:
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            continue
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                paths.add(buf.value)
        finally:
            kernel32.CloseHandle(handle)
    return paths


def _scan(paths: set[str]) -> list[dict]:
    env = dict(os.environ, FSA_PATHS=json.dumps(sorted(paths)))
    # -EncodedCommand y no la entrada estándar: con «-Command -» PowerShell lee línea a línea y
    # los bloques de varias líneas fallan sin decir nada
    encoded = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                             encoded], capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env=env, timeout=SCAN_SECONDS,
                            creationflags=CREATE_NO_WINDOW)
    data = json.loads(result.stdout or "[]")
    return data if isinstance(data, list) else [data]


def choices(items: list[dict], running: set[str]) -> list[Program]:
    """De lo que devuelve el script a la lista para elegir: un programa por .exe, sin los del
    sistema (ni nada de la carpeta de Windows) ni instaladores; los abiertos primero y luego por
    nombre."""
    running_names = {Path(p).name.lower() for p in running}
    seen: dict[str, Program] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path", ""))
        name = clean_exe(Path(path).name)
        if (name is None or name in PROTECTED or NOT_APPS.search(name)
                or os.path.normcase(path).startswith(WINDOWS_DIR)):
            continue
        title = " ".join(str(item.get("title") or "").split())[:80] or name[:-4]
        icon = str(item.get("icon") or "")
        if icon and not re.fullmatch(r"[A-Za-z0-9+/=]+", icon):
            icon = ""
        program = Program(name, title, f"data:image/png;base64,{icon}" if icon else "",
                          name in running_names)
        if name not in seen or (not seen[name].icon and program.icon):
            seen[name] = program
    return sorted(seen.values(), key=lambda p: (not p.running, p.title.lower()))


def list_programs() -> list[Program]:
    """Los programas para elegir. [] si algo falla (queda el «Buscar .exe…» de siempre)."""
    running = windowed_exe_paths()
    try:
        return choices(_scan(running), running)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        log.warning("No se pudo leer la lista de programas: %s", exc)
        return []
