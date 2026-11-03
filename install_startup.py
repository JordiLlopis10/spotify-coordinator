"""Accesos directos que lanzan main.py con pythonw (sin ventana de consola):

    python install_startup.py                     arrancar con Windows (carpeta Startup)
    python install_startup.py --remove            quitar el arranque con Windows
    python install_startup.py --desktop           acceso directo en el escritorio
    python install_startup.py --desktop --remove  quitarlo del escritorio

Los dos llevan el icono de la app (app.ico, se genera aquí al crearlos).
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STARTUP = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"
LINK = STARTUP / "SpotifyVideoCoordinator.lnk"
DESKTOP_NAME = "Spotify Coordinator.lnk"
ICON = HERE / "app.ico"
ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def pythonw() -> Path:
    venv = HERE / ".venv/Scripts/pythonw.exe"
    if venv.exists():
        return venv
    return Path(sys.executable).with_name("pythonw.exe")


def desktop_dir() -> Path:
    """El escritorio de verdad (puede estar en OneDrive y con otro nombre, p. ej. Escriptori)."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "[Environment]::GetFolderPath('Desktop')"],
                         capture_output=True, text=True, check=True)
    return Path(out.stdout.strip())


def write_icon(path: Path = ICON) -> Path:
    from system_tray import make_app_icon

    make_app_icon(256).save(path, format="ICO", sizes=ICON_SIZES)
    return path


def create(link: Path, shortcut_flag: bool = False) -> None:
    """`shortcut_flag`: main.py --shortcut avisa si la app ya está en marcha (si no, al hacer
    doble clic no pasaría nada visible)."""
    target = pythonw()
    icon = write_icon()
    script = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SC_LINK);"
        "$s.TargetPath=$env:SC_TARGET;$s.Arguments=$env:SC_ARGS;"
        "$s.WorkingDirectory=$env:SC_DIR;$s.IconLocation=$env:SC_ICON+',0';"
        "$s.Description='Spotify Coordinator';$s.WindowStyle=7;$s.Save()"
    )
    args = f'"{HERE / "main.py"}"' + (" --shortcut" if shortcut_flag else "")
    env = dict(os.environ, SC_LINK=str(link), SC_TARGET=str(target), SC_ARGS=args,
               SC_DIR=str(HERE), SC_ICON=str(icon))
    subprocess.run(["powershell", "-NoProfile", "-Command", script], env=env, check=True)
    print(f"Acceso directo creado: {link}\n  -> {target} {args}")


def remove(link: Path, what: str) -> None:
    if link.exists():
        link.unlink()
        print(f"Eliminado: {link}")
    else:
        print(f"No había acceso directo {what}.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--desktop", action="store_true", help="en el escritorio (no en el arranque)")
    ap.add_argument("--remove", action="store_true", help="quitar el acceso directo")
    args = ap.parse_args()
    if args.desktop:
        link = desktop_dir() / DESKTOP_NAME
        remove(link, "en el escritorio") if args.remove else create(link, shortcut_flag=True)
    else:
        remove(LINK, "de inicio") if args.remove else create(LINK)
