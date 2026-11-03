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

from config import Config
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


def make_dashboard(tmp_path, with_data, study=False):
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
    if study and with_data:
        for day, (subject, minutes) in enumerate([("IA", 50), ("Mates", 30), ("IA", 20)]):
            end = T0 - day * 86400 - 600
            clock[0] = end - 60
            stats.log_event(E.DISTRACTION_BLOCKED, {"kind": "website", "target": "reddit.com"})
            clock[0] = end
            stats.log_event(E.STUDY_ENDED, {
                "session_id": str(day), "subject": subject, "topic": "Redes", "minutes": minutes,
                "started_at": end - minutes * 60, "ended_at": end, "focus_score": 85,
                "website_distractions": 1})
    clock[0] = T0 + 3600
    out = tmp_path / "estadisticas.html"
    stats.generate_html_dashboard(out, study=Config() if study else None)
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


def test_study_tab_is_the_default_with_study(tmp_path):
    dom, console = render(tmp_path, make_dashboard(tmp_path, with_data=True, study=True))
    assert console == []
    assert re.search(r'<div id="view-study">', dom) and re.search(r'<div id="view-spotify" hidden', dom)
    assert 'aria-pressed="true">Estudio<' in dom
    assert 'id="s-hero-value">1 h 40 min<' in dom
    assert "3 sesiones" in dom
    assert dom.count('class="cell"') == 91      # calendario de 13 semanas
    assert 'class="line"' in dom                # enfoque por día
    assert ">reddit.com<" in dom and ">Redes 1 h 10 min<" in dom
    assert dom.count('class="badge ') == 27     # logros, conseguidos y pendientes
    assert 'class="badge unlocked"' in dom


def test_study_tab_without_sessions(tmp_path):
    dom, console = render(tmp_path, make_dashboard(tmp_path, with_data=False, study=True))
    assert console == []
    assert 'id="s-hero-value">—<' in dom
    assert "Todavía no hay sesiones de estudio en este periodo" in dom
    assert 'class="badge unlocked"' not in dom


def test_no_tabs_without_study(tmp_path):
    dom, _ = render(tmp_path, make_dashboard(tmp_path, with_data=True))
    assert '<div class="seg" id="views" role="group" aria-label="Vista" hidden' in dom
    assert '<div id="view-study" hidden' in dom


def test_subject_filter(tmp_path):
    page = make_dashboard(tmp_path, with_data=True, study=True)
    html = page.read_text(encoding="utf-8")
    assert '<option value="Mates">Mates</option>' not in html  # las opciones las pone el script
    pick = ('<script>const p = document.getElementById("subject"); p.value = "Mates";'
            ' p.dispatchEvent(new Event("change"));</script></body>')
    page.write_text(html.replace("</body>", pick), encoding="utf-8")
    dom, console = render(tmp_path, page)
    assert console == []
    assert '<option value="IA">IA</option><option value="Mates">Mates</option>' in dom
    assert 'id="s-hero-label">Tiempo de Mates<' in dom
    assert 'id="s-hero-value">30 min<' in dom
    assert "1 sesión" in dom
