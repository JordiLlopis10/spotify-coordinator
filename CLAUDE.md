# spotify-coordinator

Utilidad Windows 10/11 en Python que coordina Spotify (app de escritorio) con el vídeo
de clase del navegador, usando Windows System Media Transport Controls (SMTC) vía `winrt`.
Uso real: ver clases de un máster en Chrome sin pelearse con la música.

## Comportamiento (ya implementado)
- Vídeo (chrome/msedge/firefox) pausado/detenido/terminado `wait_seconds` (ahora **1 s**) → botón flotante
  "Reanudar Spotify" **abajo a la IZQUIERDA**, topmost, sin bordes, con **bordes mejorados** (suaves y limpios).
- Clic en el botón → play en Spotify y se cierra. **✕** del botón → se descarta sin reproducir
  (vuelve a ofrecerse en la siguiente pausa).
- Vídeo vuelve a Playing → se cierra el botón y, si Spotify suena, se pausa.
- Autocierre a 60 s sin interacción (mover el ratón por el botón reinicia el contador).
- No hay sesión de Spotify, o Spotify ya suena → no se muestra el botón.
- Al arrancar con vídeo y Spotify sonando a la vez → se pausa Spotify.
- Sin sesión de vídeo → aviso en consola/log con instrucciones.

## Mejoras Visuales Recientes (Diciembre 2024)
### Rendering Mejorado del Botón
- **Super-sampling aumentado**: De 4x a 8x para bordes perfectamente suaves sin pixelación
- **Antialiasing mejorado**: Uso de formato RGBA con proceso de rendering en dos pasos
- **Calidad visual**: Bordes redondeados limpios y nítidos usando filtro LANCZOS
- **Posición actualizada**: Botón ahora aparece en la esquina inferior **IZQUIERDA** (antes: derecha)

### Cambios Técnicos en `ui.py`
- Línea 1: Comentario actualizado reflejando nueva posición
- Línea 48: `SS = 8` (antes: `SS = 4`) - super-sampling duplicado
- Línea 50: Formato `RGBA` para mejor manejo de transparencia
- Líneas 66-70: Proceso de rendering mejorado con conversión RGB final
- Línea 193: Posición cambiada a `left + MARGIN` (antes: `right - w - MARGIN`)

## Arquitectura
- `controller.py` — lógica pura (debounce, esperas, autocierre). Sin winrt ni tkinter; el reloj
  se inyecta (`now`), por eso es testeable. **Aquí van los cambios de comportamiento.**
- `media.py` — `MediaWatcher`: eventos SMTC (`sessions_changed`, `current_session_changed`,
  `playback_info_changed`) → `Snapshot(video, spotify)`; polling de respaldo cada `poll_seconds`;
  `pause_spotify()/play_spotify()` con `try_pause_async/try_play_async`.
- `ui.py` — píldora en Canvas de tkinter en un hilo propio (cola de comandos, `-transparentcolor`
  para las esquinas redondeadas, escala DPI). **MEJORADO**: Super-sampling 8x y antialiasing avanzado.
  Callbacks: `on_click`, `on_close`, `on_interaction`.
- `main.py` — asyncio: cablea todo; tick de 0.25 s al controlador; logging (a fichero
  `spotify_coordinator.log` si no hay consola, es decir con `pythonw`); mutex de instancia única.
- `config.py` / `config.json` — configuración `frozen` con secciones `ui` (posición, `animation`),
  `statistics`, más `system_tray`, `show_notifications`, `log_level`. `Config.from_dict()` valida
  campo a campo: lo que falte o sea inválido toma el valor por defecto (config antiguo sigue valiendo).
  `to_dict()` para escribir JSON. `log_level` se aplica en `main.py` salvo con `--debug`.
- `dnd_state.py` — modelo "No molestar": `DoNotDisturbMode`, `DoNotDisturbState` (`start()`,
  `is_expired()`, `to_dict/from_dict`). Usa `time.time()` (se persiste), no `monotonic`.
- Pendientes (solo esqueleto): `dnd_manager.py`, `animation_manager.py`, `statistics_manager.py`,
  `system_tray.py`, `config_gui.py` — plan en `.kiro/specs/enhanced-features-pack/tasks.md`.
- `install_startup.py` — acceso directo en Startup (`--remove` para quitarlo).
- `run.bat` (con consola, acepta `--debug`) / `run_silent.bat` (pythonw).
- `tests/` — `test_controller.py` (lógica), `test_ui_improvements.py` (render), `test_config.py` y
  `test_dnd_manager.py` (con hypothesis). `pytest.ini` limita a `tests/`: `test_button_visual.py`
  de la raíz es una prueba manual que abre el botón real (si pytest la recoge, Tk revienta al salir).

Flujo: eventos WinRT (otros hilos) → `call_soon_threadsafe` → `MediaWatcher.refresh()` →
`Controller.update(snapshot, now)` → `Actions` (ui.show/hide, pause/play Spotify).

## Comandos
```powershell
.\.venv\Scripts\python -m pytest -q          # tests (deben pasar todos: 63 a 28/10/2026)
.\run.bat --debug                            # ejecutar con logs detallados
.\run_silent.bat                             # ejecutar sin consola
.\.venv\Scripts\python install_startup.py    # arrancar con Windows (--remove para quitar)
```
Entorno: Python 3.12 (instalado con winget, nivel usuario) y `.venv` en esta carpeta.
Si hay que parar la copia en marcha: `Get-Process pythonw | Stop-Process` (o `python` si se lanzó con consola).

## Decisiones y trampas
- Estado de Spotify/vídeo = solo `Playing` cuenta como sonando; Paused/Stopped/Closed/sin sesión = no suena.
- `wait_seconds` cuenta desde que cambió el estado real; el debounce (1 s) solo filtra parpadeos.
  Con wait=1 y debounce=1 una pausa de ~1 s ya muestra el botón; ajustar en `config.json` si molesta.
- El botón solo se ofrece si Spotify está en **pausa** (no si ya suena).
- El app id de Firefox es un hash que no contiene "firefox": copiar el id del log a `video_apps`.
- `Config()` tiene `wait_seconds=5` por defecto en código; `config.json` lo fija a 1. Los tests usan el
  valor por defecto del código (5).
- El shell de PowerShell es DPI-unaware: para capturas/clics por coordenadas llamar antes a
  `SetProcessDPIAware`.
- `cmd /c run_silent.bat` falla desde PowerShell; usar `cmd /c .\run_silent.bat`.

## Estado de verificación
Comprobado en el equipo real (Chrome + Spotify de escritorio): detección de sesiones, aparición del
botón, clic → Spotify reproduce, vídeo vuelve → Spotify se pausa, ✕ descarta, ejecución con pythonw,
instancia única, creación/borrado del acceso directo de inicio, 15 tests.

**Verificado (Diciembre 2024)**: Mejoras visuales aplicadas - bordes suaves sin pixelación, posición 
inferior izquierda, rendering con super-sampling 8x.

No comprobado: arranque real tras reiniciar Windows, autocierre a 60 s en pantalla (solo en tests),
Firefox/Edge, aviso de "sin sesión de vídeo", varias pestañas reproduciendo a la vez.

## Ideas pendientes
- Modo "no molestar" (que la ✕ silencie hasta cerrar el vídeo o durante N minutos).
- Icono en la bandeja del sistema (pausar/activar la utilidad, salir).
- Comprobar el comportamiento con varias pestañas y con Edge/Firefox.