"""Detección de plataformas educativas (tarea 2)."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from hypothesis import given
from hypothesis import strategies as st

import platforms
from platforms import KNOWN_PLATFORMS, classify, classify_meeting, detect, exe_for_app_id, normalize


@pytest.mark.parametrize("title, platform", [
    ("Máster en Desarrollo con IA – Campus The Big School - Google Chrome", "thebigschool"),
    ("Lección 12 | TheBigSchool", "thebigschool"),
    ("Curso: Redes neuronales | Campus Virtual - Google Chrome", "campus"),
    ("Tema 3: Regresión — AULA VIRTUAL", "campus"),
    ("Machine Learning Specialization | Coursera - Google Chrome", "coursera"),
    ("Aprende Python desde cero | Udemy", "udemy"),
    ("Moodle UCM: Inicio", "moodle"),
    ("Mi curso - Instructure", "canvas"),
    ("Introducción a la IA | edX", "edx"),
    ("Google Meet - clase de los martes", "meet"),
])
def test_known_platforms(title, platform):
    assert classify([title]).id == platform


@pytest.mark.parametrize("title", [
    "Lo-fi beats to study to - YouTube",           # YouTube no cuenta salvo que se añada
    "Canvas API tutorial: dibujar en HTML5",       # «canvas» suelto no es Canvas LMS
    "Visita udemyx.com",                           # palabras completas: «udemyx» no es Udemy
    "",
])
def test_not_educational(title):
    assert classify([title]) is None


def test_case_accents_and_punctuation_do_not_matter():
    assert normalize("Reunión-de  ZOOM!") == "reunion de zoom"
    assert classify(["CAMPÚS-VIRTUAL"]).id == "campus"


def test_custom_keywords_win():
    found = classify(["Campus UCM · Campus virtual"], custom=["Campus UCM"])
    assert found.id == "custom:campus ucm" and found.name == "Campus UCM"
    assert classify(["Clase en directo - Studium"], custom=["studium"]).id == "custom:studium"


@pytest.mark.parametrize("windows, platform", [
    ([("ms-teams.exe", "Chat | Microsoft Teams")], None),
    ([("ms-teams.exe", "Reunión con Ana | Microsoft Teams")], "teams"),
    ([("Teams.exe", "Meeting in General | Microsoft Teams")], "teams"),
    ([("zoom.exe", "Zoom Workplace")], None),
    ([("zoom.exe", "Reunión de Zoom")], "zoom"),
    ([("chrome.exe", "Reunión de Zoom")], None),  # solo cuentan las ventanas de la app
])
def test_meetings(windows, platform):
    found = classify_meeting(windows)
    assert (found.id if found else None) == platform


@pytest.mark.parametrize("app_id, exe", [("chrome.exe", "chrome.exe"), ("Chrome", "chrome.exe"),
                                         ("MSEdge", "msedge.exe"),
                                         ("Mozilla.Firefox_n80bbvh6b1yt2!App", "")])
def test_exe_for_app_id(app_id, exe):
    assert exe_for_app_id(app_id) == exe


def test_detect_combines_video_and_windows(monkeypatch):
    windows = [("chrome.exe", "Tema 2 | Campus Virtual - Google Chrome"),
               ("msedge.exe", "Udemy"), ("ms-teams.exe", "Reunión | Microsoft Teams")]
    monkeypatch.setattr(platforms, "window_titles", lambda exes: [w for w in windows if w[0] in exes])
    assert detect("chrome.exe", ["Lección 4"]).id == "campus"           # ventana del navegador
    assert detect("chrome.exe", ["Curso en Coursera"]).id == "coursera"  # datos del vídeo antes
    assert detect("", []).id == "teams"                                 # sin vídeo: reunión
    monkeypatch.setattr(platforms, "window_titles", lambda exes: [])
    assert detect("chrome.exe", ["Vlog de viajes"]) is None


# Feature: focus-study-assistant, Property 1: Learning Platform Detection Consistency
noise = st.text(alphabet="0123456789 -|·:,()[]", max_size=30)


@given(platform=st.sampled_from(KNOWN_PLATFORMS), before=noise, after=noise, data=st.data())
def test_any_text_with_a_keyword_is_detected(platform, before, after, data):
    keyword = data.draw(st.sampled_from(platform.keywords))
    assert classify([f"{before} {keyword.upper()} {after}"]).id == platform.id


@given(keyword=st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=12),
       before=noise, after=noise)
def test_any_custom_keyword_is_detected(keyword, before, after):
    found = classify([f"{before} {keyword} {after}"], custom=[keyword])
    assert found is not None and found.id == f"custom:{keyword}"


@given(text=noise)
def test_text_without_keywords_is_not_detected(text):
    assert classify([text]) is None


# ---- Windows de verdad --------------------------------------------------------------------
def test_real_window_titles():
    """Una ventana Tk de este proceso aparece con su título (y el ejecutable del proceso)."""
    import tkinter as tk

    import psutil

    root = tk.Tk()
    root.title("Tema 7 | Campus Virtual de prueba")
    root.geometry("200x80+-3000+-3000")  # fuera de la pantalla
    root.update()
    try:
        me = psutil.Process().name().lower()
        titles = platforms.window_titles({me})
        assert (me, "Tema 7 | Campus Virtual de prueba") in titles
        assert platforms.window_titles(set()) == []
    finally:
        root.destroy()


def test_titles_never_reach_the_log(monkeypatch, caplog):
    secret = "Clase privada de Ana | Campus Virtual"
    monkeypatch.setattr(platforms, "window_titles", lambda exes: [("chrome.exe", secret)])
    with caplog.at_level(logging.DEBUG):
        assert detect("chrome.exe", ["Vídeo secreto"]).id == "campus"
    assert "Ana" not in caplog.text and "secreto" not in caplog.text


def test_window_reading_failures_are_harmless(monkeypatch):
    """Un proceso que desaparece o EnumWindows que falla: sin títulos, sin excepción."""
    import psutil

    class Gone:
        def __init__(self, pid):
            raise psutil.NoSuchProcess(pid)

    monkeypatch.setattr(psutil, "Process", Gone)
    assert platforms.window_titles({"chrome.exe"}) == []

    class Broken:
        def __getattr__(self, name):
            if name == "EnumWindows":
                def fail(*args):
                    raise OSError("sin acceso al escritorio")
                return fail
            return getattr(real_user32, name)

    real_user32 = platforms.ctypes.windll.user32
    monkeypatch.setattr(platforms.ctypes.windll, "user32", Broken(), raising=False)
    assert platforms.window_titles({"chrome.exe"}) == []
