"""El dashboard generado, abierto en Chrome headless: el JavaScript corre sin errores y dibuja.

Los tests de statistics_manager comprueban los datos incrustados; este comprueba la página.
Se salta si Chrome no está instalado.
"""
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from statistics_manager import EventType as E
from statistics_manager import StatisticsManager

pytestmark = pytest.mark.visual

T0 = datetime(2026, 6, 10, 18, 0).timestamp()
CANDIDATES = [Path(os.environ.get(var, "")) / "Google/Chrome/Application/chrome.exe"
              for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
CHROME = next((p for p in CANDIDATES if p.is_file()), None)


def render(tmp_path, html_path):
    """DOM final tras ejecutar los scripts, y los mensajes de consola de la página."""
    if CHROME is None:
        pytest.skip("Chrome no está instalado")
    result = subprocess.run(
        [str(CHROME), "--headless=new", "--disable-gpu", f"--user-data-dir={tmp_path / 'profile'}",
         "--enable-logging=stderr", "--v=0", "--virtual-time-budget=2000", "--window-size=1280,1400",
         "--dump-dom", html_path.as_uri()],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    console = [line for line in result.stderr.splitlines() if ":CONSOLE" in line]
    return result.stdout, console


def make_dashboard(tmp_path, with_data):
    clock = [T0]
    stats = StatisticsManager(tmp_path / "events.json", tmp_path / "stats.db", clock=lambda: clock[0])
    if with_data:
        for day, (kind, meta) in enumerate([(E.BUTTON_ACCEPTED, {"decision_time": 2.0}),
                                            (E.BUTTON_DISMISSED, {"decision_time": 1.0}),
                                            (E.BUTTON_TIMEOUT, {})]):
            clock[0] = T0 - day * 86400
            stats.log_event(E.VIDEO_STARTED, {"video_app": "chrome"})
            clock[0] += 600
            stats.log_event(E.VIDEO_PAUSED, {"video_app": "chrome"})
            stats.log_event(E.BUTTON_SHOWN, {"video_app": "chrome"})
            clock[0] += 3
            stats.log_event(kind, meta)
    clock[0] = T0 + 3600
    out = tmp_path / "estadisticas.html"
    stats.generate_html_dashboard(out)
    return out


def test_dashboard_with_data(tmp_path):
    dom, console = render(tmp_path, make_dashboard(tmp_path, with_data=True))
    assert console == []  # ni errores ni avisos de JavaScript
    assert re.search(r'id="hero-value">33 %<', dom)
    assert dom.count('class="col') >= 30 + 24  # columnas de los días y de las horas
    assert 'class="bar-row"' in dom            # barras de apps
    assert ">chrome<" in dom
    assert 'aria-pressed="true">30 días<' in dom


def test_dashboard_without_data(tmp_path):
    dom, console = render(tmp_path, make_dashboard(tmp_path, with_data=False))
    assert console == []
    assert 'id="hero-value">—<' in dom
    assert "Sin botones en este periodo" in dom
    assert "Sin vídeos en este periodo" in dom
