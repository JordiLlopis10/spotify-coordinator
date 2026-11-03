"""Perfiles de hypothesis: HYPOTHESIS_PROFILE=thorough para buscar casos raros más a fondo."""
import os

from hypothesis import HealthCheck, settings

# Sin deadline: en Windows con OneDrive una escritura puntual puede tardar cientos de ms y
# hypothesis lo tomaría por un fallo intermitente.
settings.register_profile("default", deadline=None)
settings.register_profile("thorough", deadline=None, max_examples=1000,
                          suppress_health_check=[HealthCheck.too_slow])
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))


# ---- Tk: reintento si no puede leer sus propios ficheros ----------------------------------------
# Con la máquina cargada (p. ej. --cov), el antivirus a veces tiene bloqueado un instante algún
# .tcl de la instalación de Python y tk.Tk() falla con «Can't find a usable tk.tcl» aunque el
# fichero exista. No es un fallo de la app: se reintenta en los tests.
import time as _time
import tkinter as _tk

_real_tk_init = _tk.Tk.__init__


def _tk_init_with_retry(self, *args, **kwargs):
    for attempt in range(3):
        try:
            return _real_tk_init(self, *args, **kwargs)
        except _tk.TclError as exc:
            if "usable" not in str(exc) or attempt == 2:
                raise
            _time.sleep(0.3)


_tk.Tk.__init__ = _tk_init_with_retry


# ---- nunca la tarea real del hosts -------------------------------------------------------------
# La tarea SpotifyCoordinator-Hosts (si la instalaste) cambia el hosts del sistema con privilegios
# y lee el blocking_request.json de la app de verdad. Un test que la lanzara tocaría tu bloqueo
# real: aquí falla en vez de hacerlo. Los tests de la tarea usan una tarea propia, con otro nombre.
import distraction_blocker as _db

_real_schtasks = _db._schtasks
_REAL_TASK = _db.TASK_NAME  # el de verdad (algún test cambia TASK_NAME por uno que no existe)


def _schtasks_without_the_real_task(*args):
    if "/Run" in args and _REAL_TASK in args:
        raise AssertionError("un test intentó lanzar la tarea real del hosts")
    return _real_schtasks(*args)


_db._schtasks = _schtasks_without_the_real_task


# ---- idioma: los tests esperan los textos en español -----------------------------------------------
# «Automático» sería el idioma de Windows del PC que pasa los tests: aquí es siempre español, y
# tras cada test se vuelve al español (un test que cambia a inglés no afecta a los siguientes).
import i18n as _i18n
import pytest as _pytest


@_pytest.fixture(autouse=True)
def _spanish_by_default(monkeypatch):
    monkeypatch.setattr(_i18n, "system_language", lambda: "es")
    yield
    _i18n.set_language("es")
