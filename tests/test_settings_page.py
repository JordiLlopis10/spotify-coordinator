"""settings.html en Chrome headless con un API de pywebview simulado (los datos de load() son
los de verdad). Comprueba lo que hace el JavaScript de la página, sin abrir la ventana.
Se salta si Chrome no está instalado.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import settings_window as sw
from config import BlockingSettings, Config, save_config
from test_dashboard_render import render

pytestmark = pytest.mark.visual

STUB = """<script>
const LOAD = %s;
const CALLS = {
  load: async () => LOAD,
  validate: async () => ({}),
  task_status: async () => ({installed: true}),
  list_programs: async () => ({ok: true, programs: PROGRAMS}),
};
const PROGRAMS = [
  {name: "discord.exe", title: "Discord", icon: "data:image/png;base64,iVBORw0KGgo=", running: true},
  {name: "steam.exe", title: "Steam", icon: "", running: false},
];
window.pywebview = {api: new Proxy({}, {get: (_, name) => CALLS[name] || (async () => ({}))})};
</script>"""


def run_page(tmp_path, cfg, steps):
    """Abre la página con `cfg`, ejecuta `steps` (JS, tras cargar) y devuelve lo que deja en
    #out (JSON), el DOM y la consola."""
    save_config(cfg, tmp_path / "config.json")
    api = sw.SettingsApi(tmp_path / "config.json", tmp_path / "events.json", tmp_path / "stats.db",
                         tmp_path / "dash.html", tmp_path / "state.json")
    html = sw.page_html("dark").replace("<head>", "<head>" + STUB % json.dumps(api.load()), 1)
    script = ("<script>setTimeout(async () => {" + steps +
              "\n}, 300);</script></body>")
    page = tmp_path / "settings.html"
    page.write_text(html.replace("</body>", script, 1), encoding="utf-8")
    dom, console = render(tmp_path, page)
    match = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)
    assert match, "la prueba no terminó"
    return json.loads(match.group(1).replace("&quot;", '"').replace("&amp;", "&")), dom, console


OUT = """
  const pre = document.createElement("pre"); pre.id = "out";
  pre.textContent = JSON.stringify(%s); document.body.append(pre);"""


def test_adding_a_website_turns_blocking_on(tmp_path):
    """Una web añadida con el bloqueo apagado no bloquearía nada: se encienden los dos
    interruptores y se avisa."""
    cfg = Config(blocking=BlockingSettings(enabled=False, block_websites=False))
    steps = """
  document.querySelectorAll("#nav button")[2].click();  // Bloqueo
  const offBefore = document.querySelectorAll(".card.off").length;
  const input = document.querySelector("#f-blocked_websites input");
  input.value = "FutbolFantasy.com";
  input.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true}));
  await new Promise(r => setTimeout(r, 50));
""" + OUT % """{offBefore, off: document.querySelectorAll(".card.off").length,
     enabled: S.form.blocking_enabled, websites: S.form.block_websites,
     list: S.form.blocked_websites, toast: document.querySelector(".toast").textContent}"""
    out, _dom, console = run_page(tmp_path, cfg, steps)
    assert console == []
    assert out["offBefore"] == 2 and out["off"] == 0  # Programas y Webs, atenuadas y luego no
    assert out["enabled"] is True and out["websites"] is True
    assert out["list"] == ["futbolfantasy.com"]
    assert "«Bloquear distracciones» y «Bloquear webs»" in out["toast"]


def test_switching_a_reminder_on_turns_wellness_on(tmp_path):
    from config import WellnessSettings

    cfg = Config(wellness=WellnessSettings(enabled=False, eye_enabled=False))
    steps = """
  document.querySelectorAll("#nav button")[3].click();  // Bienestar
  const notes = [...document.querySelectorAll(".requires")].map(p => p.textContent);
  const eye = document.getElementById("f-eye_enabled");
  eye.checked = true; eye.dispatchEvent(new Event("change"));
""" + OUT % "{notes, enabled: S.form.wellness_enabled, eye: S.form.eye_enabled}"
    out, _dom, console = run_page(tmp_path, cfg, steps)
    assert console == []
    assert len(out["notes"]) == 3 and all(n.startswith("Apagado") for n in out["notes"])
    assert out["enabled"] is True and out["eye"] is True


def test_turning_something_off_never_touches_the_main_switch(tmp_path):
    cfg = Config(blocking=BlockingSettings(enabled=False, websites=("reddit.com",),
                                           block_websites=True))
    steps = """
  document.querySelectorAll("#nav button")[2].click();
  const sw = document.getElementById("f-block_websites");
  sw.checked = false; sw.dispatchEvent(new Event("change"));
""" + OUT % "{enabled: S.form.blocking_enabled, websites: S.form.block_websites}"
    out, _dom, console = run_page(tmp_path, cfg, steps)
    assert console == [] and out == {"enabled": False, "websites": False}


def test_programs_are_chosen_from_a_list(tmp_path):
    """«Elegir programa…» abre la lista (con icono y si está abierto); marcar uno lo añade, con
    su icono en la lista de bloqueados, y Escape cierra la lista sin cerrar la ventana."""
    cfg = Config(blocking=BlockingSettings(enabled=True))
    steps = """
  document.querySelectorAll("#nav button")[2].click();
  document.querySelector(".add-btn").click();
  await new Promise(r => setTimeout(r, 50));
  const rows = [...document.querySelectorAll("#picker-list .prog")];
  const texts = rows.map(r => r.textContent);
  rows[1].querySelector("input").click();  // Steam
  const s = document.getElementById("picker-search");
  s.value = "disc"; s.dispatchEvent(new Event("input"));
  const filtered = document.querySelectorAll("#picker-list .prog").length;
  document.querySelector("#picker-list .prog input").click();  // Discord
  document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape"}));
""" + OUT % """{texts, filtered, apps: S.form.blocked_apps, closed: document.getElementById("picker").hidden,
     chipIcons: [...document.querySelectorAll("#f-blocked_apps .chip img")].length}"""
    out, _dom, console = run_page(tmp_path, cfg, steps)
    assert console == []
    # sin icono, su inicial
    assert out["texts"] == ["DiscordAbierto ahora · discord.exe", "SSteamsteam.exe"]
    assert out["filtered"] == 1 and out["apps"] == ["steam.exe", "discord.exe"]
    assert out["closed"] is True and out["chipIcons"] == 1  # Steam no tiene icono
