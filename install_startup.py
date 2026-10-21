"""Crea (o elimina con --remove) un acceso directo en la carpeta Startup de Windows
que lanza main.py con pythonw (sin ventana de consola)."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STARTUP = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"
LINK = STARTUP / "SpotifyVideoCoordinator.lnk"


def pythonw() -> Path:
    venv = HERE / ".venv/Scripts/pythonw.exe"
    if venv.exists():
        return venv
    return Path(sys.executable).with_name("pythonw.exe")


def create() -> None:
    target = pythonw()
    script = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SC_LINK);"
        "$s.TargetPath=$env:SC_TARGET;$s.Arguments='\"'+$env:SC_MAIN+'\"';"
        "$s.WorkingDirectory=$env:SC_DIR;$s.WindowStyle=7;$s.Save()"
    )
    env = dict(os.environ, SC_LINK=str(LINK), SC_TARGET=str(target),
               SC_MAIN=str(HERE / "main.py"), SC_DIR=str(HERE))
    subprocess.run(["powershell", "-NoProfile", "-Command", script], env=env, check=True)
    print(f"Acceso directo creado: {LINK}\n  -> {target} {HERE / 'main.py'}")


def remove() -> None:
    if LINK.exists():
        LINK.unlink()
        print(f"Eliminado: {LINK}")
    else:
        print("No había acceso directo de inicio.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--remove", action="store_true", help="quitar el arranque con Windows")
    args = ap.parse_args()
    remove() if args.remove else create()
