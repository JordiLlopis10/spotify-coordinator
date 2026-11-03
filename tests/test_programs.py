"""Lista de programas para elegir qué bloquear, nombre e icono de la app ante Windows."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import app_identity
import programs
from programs import Program, choices

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAcCBlCwAAAABJRU5ErkJggg=="


def item(path, title="", icon=PNG):
    return {"path": path, "title": title, "icon": icon}


def test_choices_from_start_menu_and_open_windows():
    items = [item(r"C:\Program Files\Steam\steam.exe", "Steam"),
             item(r"C:\Users\yo\AppData\Local\Discord\app\Discord.exe", "Discord"),
             item(r"C:\Program Files\Steam\uninstall.exe", "Desinstalar Steam"),  # instalador
             item(r"C:\Windows\System32\notepad.exe", "Bloc de notas"),  # de Windows
             item(r"C:\Program Files\Google\Chrome\chrome_proxy.exe", "Claude"),  # app web
             item(r"C:\Program Files\x\explorer.exe", "Explorador"),  # protegido
             item(r"C:\Program Files\Steam\steam.exe", "Steam (otra vez)"),
             item(r"C:\Juegos\juego.exe", "", ""),
             "basura", item("", "Sin ruta")]
    got = choices(items, running={r"C:\Users\yo\AppData\Local\Discord\app\Discord.exe"})
    assert [p.name for p in got] == ["discord.exe", "juego.exe", "steam.exe"]  # abiertos primero
    discord, juego, steam = got
    assert discord.running and discord.title == "Discord" and discord.icon.startswith("data:image/png;base64,")
    assert juego.title == "juego" and juego.icon == ""  # sin nombre: el del .exe; sin icono
    assert steam.title == "Steam" and not steam.running  # el primero de los repetidos


def test_choices_never_carry_odd_icons_or_long_titles():
    got = choices([item(r"C:\a\b.exe", "x" * 200, icon='"><script>')], running=set())
    assert got[0].icon == "" and len(got[0].title) == 80


def test_list_programs_survives_a_broken_scan(monkeypatch):
    def broken(paths):
        raise ValueError("JSON roto")

    monkeypatch.setattr(programs, "_scan", broken)
    assert programs.list_programs() == []


def test_real_list_has_this_pcs_programs():
    """Con el menú Inicio de verdad: tarda unos segundos la primera vez."""
    got = programs.list_programs()
    assert got and all(isinstance(p, Program) and p.name.endswith(".exe") for p in got)
    assert not {p.name for p in got} & programs.PROTECTED


# ---- nombre e icono de la app ---------------------------------------------------------------------
def test_app_icon_files_are_created(tmp_path, monkeypatch):
    monkeypatch.setattr(app_identity, "ICON_ICO", tmp_path / "app.ico")
    monkeypatch.setattr(app_identity, "ICON_PNG", tmp_path / "app.png")
    assert app_identity.app_icon() == tmp_path / "app.ico"
    assert (tmp_path / "app.ico").stat().st_size > 1000 and (tmp_path / "app.png").exists()


@pytest.mark.parametrize("title, message", [("App bloqueada", "discord.exe <b>& más</b>"),
                                            ("x", "línea\nnueva"), ("<toast>", "]]>")])
def test_toast_text_is_escaped_and_shown(monkeypatch, title, message):
    """El texto va dentro de un XML: un < o un & no pueden romperlo ni inyectar nada."""
    from winrt.windows.data.xml.dom import XmlDocument

    xml = app_identity.toast_xml(title, message)
    doc = XmlDocument()
    doc.load_xml(xml)  # el XML de verdad de Windows lo acepta
    texts = [n.inner_text for n in doc.get_elements_by_tag_name("text")]
    assert texts == [title, message] and xml.count("<text>") == 2
    shown = []
    monkeypatch.setattr(app_identity, "_notifier", lambda: SimpleNamespace(show=shown.append))
    assert app_identity.show_toast(title, message) is True and len(shown) == 1


def test_toast_failure_returns_false(monkeypatch):
    def broken():
        raise OSError("no hay notificaciones")

    monkeypatch.setattr(app_identity, "_notifier", broken)
    assert app_identity.show_toast("a", "b") is False
