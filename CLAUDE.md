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
- **No molestar** (clic derecho en el botón, menú de la bandeja o atajo opcional): el botón no se
  ofrece mientras dure; si se activa con el botón visible, se cierra; si caduca durante la misma
  pausa, el botón aparece. La pausa automática de Spotify al reproducir vídeo sigue funcionando.
- El botón aparece/desaparece animado y en la esquina de `ui.button_position` (config.json).
- Se registran estadísticas de uso en `events.json`/`stats.db` (si `statistics.enabled`).
- Icono en la bandeja (verde/amarillo/rojo) con menú: estado, reanudar, No molestar, configuración,
  estadísticas (resumen), dashboard (`estadisticas.html` en el navegador), salir.
- Atajos globales: **Ctrl+Alt+S** abre la configuración (`hotkeys.config`); `hotkeys.dnd` (vacío
  por defecto) activa/desactiva No molestar con el modo `hotkeys.dnd_mode`. Si otro programa ya
  usa el atajo, se avisa (log + notificación) y se sigue sin él.
- Recarga en caliente: Guardar/Aplicar en la ventana, o editar `config.json` a mano (se mira cada
  2 s; un JSON a medio editar se ignora y se mantiene la configuración actual).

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
  Recibe `is_dnd_active()`; `Actions.log_event` (estadísticas) y `Actions.video_ended` (la sesión
  de vídeo desaparece durante `debounce_seconds` → fin del modo SESSION). Los eventos de vídeo
  salen de las transiciones ya filtradas por el debounce.
- `media.py` — `MediaWatcher`: eventos SMTC (`sessions_changed`, `current_session_changed`,
  `playback_info_changed`) → `Snapshot(video, spotify, video_app)`; polling de respaldo cada
  `poll_seconds`; `video_app` es la entrada de `video_apps` que coincide ("chrome").
  Emparejado por nombre completo con `app_names(app_id)` ("chrome.exe" → chrome; apps de la
  Store "Familia_editor!Entrada" → partes de la familia y la entrada), nunca por subcadena
  (msedgewebview2 ≠ msedge). `firefox_aliases()` lee los hash de Firefox de
  HKCU/HKLM `Software\Mozilla\Firefox\TaskBarIDs`;
  `pause_spotify()/play_spotify()` con `try_pause_async/try_play_async`.
- `ui.py` — píldora en Canvas de tkinter en un hilo propio (cola de comandos, `-transparentcolor`
  para las esquinas redondeadas, escala DPI). **MEJORADO**: Super-sampling 8x y antialiasing avanzado.
  Callbacks: `on_click`, `on_close`, `on_interaction`, `on_dnd(modo)` (menú del clic derecho).
  `call(fn)` ejecuta `fn(root)` en el hilo de Tk (diálogos); `configure(position=, animation=)`.
  Al acabar `mainloop()` suelta referencias y hace `gc.collect()` en su hilo: si no, al salir el
  proceso Tcl abortaba con "Tcl_AsyncDelete: async handler deleted by the wrong thread" (exit 3,
  fallo que ya existía antes).
- `main.py` — asyncio: cablea todo; tick de 0.25 s al controlador; logging (a fichero
  `spotify_coordinator.log` si no hay consola, es decir con `pythonw`); mutex de instancia única.
  `reconfigure()` aplica una Config nueva a todos los componentes. Lo que llega de otros hilos
  (bandeja, atajos) pasa al hilo de Tk con `ui.call()` o al de asyncio con `call_soon_threadsafe`.
  `amain(files: AppFiles)`: rutas de datos (por defecto junto al código; `AppFiles.in_folder()`
  para los tests de punta a punta, que así no tocan los ficheros reales).
  "Salir" de la bandeja → `stopping` → `finally` para atajos, bandeja, watcher, Tk y estadísticas.
  `install_excepthooks()`: errores no capturados (principal y otros hilos) al log; Tk también
  (`report_callback_exception`). Con pythonw no hay stderr y se perderían.
  Si SMTC no responde al arrancar: icono rojo y reintento cada 10 s (la app no se cae).
- `config.py` / `config.json` — configuración `frozen` con secciones `ui` (posición, `animation`),
  `hotkeys`,
  `statistics`, más `system_tray`, `show_notifications`, `log_level`. `Config.from_dict()` valida
  campo a campo: lo que falte o sea inválido toma el valor por defecto (config antiguo sigue valiendo).
  `to_dict()` para escribir JSON. `log_level` se aplica en `main.py` salvo con `--debug`.
  Al arrancar, `load_config_or_recover()`: si config.json no es JSON (o no es un objeto) lo copia a
  `config.json.bak`, escribe uno nuevo por defecto y avisa con línea/columna. Se lee con
  `utf-8-sig`: un BOM (Bloc de notas) **no** cuenta como dañado. `read_config()` (recarga en
  caliente) devuelve None si está roto y no repara nada (puede estar a medio editar).
- `dnd_state.py` — modelo "No molestar": `DoNotDisturbMode`, `DoNotDisturbState` (`start()`,
  `is_expired()`, `to_dict/from_dict`). Usa `time.time()` (se persiste), no `monotonic`.
- `dnd_manager.py` — `DoNotDisturbManager`: enable/disable/is_active (caduca de forma perezosa),
  `on_video_stopped()` para SESSION, `add_listener()` (se avisa sin el lock tomado).
  Persistencia en `dnd_state.json` (sin fichero = apagado). Modos: session, 15/30/60 min,
  `timed_custom` (minutos a elegir, 1-1440) y `until_time` ("HH:MM").
  **Decisión (28/10/2026)**: SESSION termina cuando la sesión de vídeo *desaparece* (pestaña
  cerrada), no al pausar; si no, se apagaría justo cuando aparece el botón.
- `animation_manager.py` — `AnimationManager`: show/hide con fade/slide/fade_slide, ease-out,
  `after()` cada 16 ms, reloj inyectable. Cancelar deja la ventana en el estado final.
  Durante la animación pide `timeBeginPeriod(1)` (y lo devuelve siempre al acabar/cancelar/
  cerrarse): con el temporizador de serie (15,6 ms) after(16) esperaba 31 ms → ~50 FPS a tirones;
  así 62 FPS medidos.
  Verificado con Tk real: `-alpha` convive con `-transparentcolor` y `geometry("+-100+50")` vale.
- `statistics_manager.py` — `StatisticsManager`: `events.json` (JSON Lines) es la fuente de verdad;
  `stats.db` se recalcula entero (idempotente; corrupta → `.corrupt` y se recrea). Solo metadata
  `video_app`/`decision_time`/`mode`. `start()/stop()` del hilo de lotes; CSV y dashboard HTML
  (no se regenera si events.json, el día, el periodo y la plantilla no cambiaron).
- `dashboard_template.html` — la página del dashboard (rediseño 29/10/2026, oscuro por defecto +
  claro). Python solo sustituye `/*__DATA__*/null` por `{generated, default, ranges: {"7","30",
  "90": dashboard_range()}}`; los cálculos se hacen en Python (`dashboard_range`), el JS solo
  pinta: gráficos SVG propios (sin Chart.js ni nada externo), tooltips con ratón y flechas,
  vista de tabla, periodo y tema recordados en localStorage. Paleta validada con el validador de
  dataviz: aceptados verde #19a34a/#138a3d, descartados violeta #9085e9/#6250d6, sin respuesta
  gris (verde+naranja fallaba con deuteranopia). "Se cerraron solos" = mostrados − decididos
  (el vídeo siguió, No molestar, app cerrada): no hay evento propio, se deriva.
  v2.0: con estudio activado (o si hay eventos de estudio) `DATA.study = {ranges, subjects:
  {asignatura: ranges}, achievements}` (`study_stats.dashboard_study`) y aparecen las pestañas
  Estudio (por defecto) / Spotify y el filtro por asignatura; sin estudio `DATA.study` es null
  y la página es la de la v1. Capturas de móvil: Chrome headless no baja de 500 px, usar un
  iframe de 390 px.
- `storage.py` — `atomic_write_text()` (temporal + `os.replace`), para todo fichero que se reescribe.
- `system_tray.py` — `SystemTrayIcon` (pystray en hilo propio + hilo de refresco cada 15 s):
  icono verde/amarillo/rojo, tooltip con minutos restantes, menú (estado, reanudar, No molestar,
  configuración, estadísticas, salir). Escucha al DND con `add_listener`. `set_error()` = rojo.
  Los callbacks llegan en el hilo de pystray: lo que abra Tk debe pasar al hilo de Tk.
  Icono/tooltip/menú/notificaciones se aplican SIEMPRE en el hilo de pystray: se encolan y se le
  avisa con `WM_APPLY` (WM_USER+50, registrado en `icon._message_handlers`, API interna de
  pystray 0.19.5). Con el menú abierto (`menu_open()`, GetGUIThreadInfo) no se reconstruye
  (pystray destruiría el visible) y el hilo de refresco reintenta en 1 s.
- `settings_window.py` + `settings.html` — la ventana de configuración (29/10/2026): pywebview
  (Edge WebView2) en **otro proceso** (pywebview quiere el hilo principal, que en la app es de
  asyncio). `main.open_config()` lanza `pythonw settings_window.py --config --events --db
  --dashboard`; si pywebview no está o el proceso muere con error en 5 s, abre `ConfigGUI`.
  Guarda en config.json y la recarga en caliente (cada 1 s) lo aplica. `SettingsApi` = lo que
  llama la página (load/validate/save/describe_hotkey/summary/open_dashboard/export_csv/
  clear_old_events/close/minimize), con las mismas `form_from_config`/`config_from_form`.
  Ventana sin marco (la barra nativa salía con el color de acento de Windows) con barra propia
  (`pywebview-drag-region`). Una por config.json (mutex con nombre); la segunda trae la primera
  al frente (`find_windows`: título + clase WindowsForms, porque la de Tk se titula igual).
  El `python.exe` del venv es un lanzador: la ventana es de un proceso hijo.
- `config_gui.py` — `ConfigGUI` (Toplevel ttk), ahora solo respaldo de la anterior. `form_from_config`/
  `config_from_form` son puras y las comparten las dos. `python config_gui.py` la abre sola.
- `storage.InterProcessLock` — mutex con nombre (por ruta) para events.json: la ventana de
  configuración (otro proceso) puede limpiar eventos mientras la app añade. `read_text_retrying`:
  leer justo durante un os.replace() de otro proceso da PermissionError en Windows (antes la
  recarga en caliente podía dar un cambio por visto sin leerlo).
- `ui.theme` (dark/light) en config: ventana de configuración, diálogos de No molestar
  (`dnd_dialogs.prompt`, Tk sin marco con los colores de la web) y tema inicial del dashboard.
- El botón flotante (`ui._render`) va a juego: cristal oscuro #13151c con borde de 1 px, icono
  con degradado verde→violeta; las referencias de `tests/visual/` se regeneraron.
- **v2.0 (Focus Study Assistant)**: plan en `.kiro/specs/focus-study-assistant/tasks.md` (manda
  sobre design.md; ver «Decisiones de adaptación»). Todo desactivado por defecto.
  - `config.py`: secciones `study`, `blocking`, `wellness`, `goals` (congeladas, validación
    permisiva; `clean_name`/`clean_domain`/`clean_exe`; `LIMITS` compartidos con la ventana).
  - `study_form.py`: formulario <-> esas secciones (lo llama `config_gui.form_from_config/
    config_from_form`); la ventana Tk parte de lo guardado para no borrar lo que no muestra.
  - `platforms.py`: `classify(textos)` por palabras clave (sin acentos/mayúsculas, palabras
    completas, las del usuario primero), `detect()` con títulos de ventanas del navegador y
    reuniones de Zoom/Teams. Los títulos nunca salen del módulo ni van al log.
  - `study_session.py`: `StudySession` inmutable, `SessionSummary`, `study_state.json`;
    `StudySessionManager` (start/end/touch/auto_end/recover, distracciones y descansos). El
    evento `study_session_ended` lleva sus totales y su `started_at`/`ended_at` reales (se
    registra más tarde al recuperar o cerrarse sola). Sin asignatura -> «Sin categoría», que no
    sustituye a la última elección.
  - `study_stats.py`: sesiones y agregados (día, hora, día de la semana, asignatura, tema)
    desde events.json; reparte con instantes reales (medianoche y cambio de hora); CSV.
  - `gamification.py`: enfoque (80 −5/distracción +10 si ≥45 min +5 sin recordatorios
    ignorados +5 sin distracciones), rachas (vivas si se estudió hoy o ayer), objetivos, 27
    logros con fecha deducida recorriendo el historial (nunca se pierden).
  - `wellness.py`: temporizadores de vista/postura/agua, uno a la vez, 2 min para responder.
  - `study_coordinator.py`: `StudyCoordinator` une todo (sin Tk ni Windows; interfaz `StudyUI`,
    reloj y bloqueadores inyectados). Solo en el hilo principal: lo de otros hilos entra por
    `post` (call_soon_threadsafe). main.py llama a `detected(plataforma, suena)` cada 5 s y a
    `tick()` en cada vuelta; `status` (StudyStatus inmutable) lo lee la bandeja. «Ahora no»
    vale hasta que la clase desaparezca 5 min. El hosts se aplica/quita en un hilo (tarda); al
    salir, `shutdown()` lo quita esperando. Asignaturas nuevas del diálogo -> config.json.
  - settings.html: encender algo de Bloqueo o Bienestar (una web, un programa, «Bloquear
    webs», un recordatorio) con su interruptor general apagado lo enciende también y lo
    avisa (`MASTER_OF`); con el general apagado, sus tarjetas salen atenuadas con una nota.
  - `study_dialogs.py`: elegir asignatura (cuenta atrás), recordatorio (esquina contraria al
    botón, sin robar el foco), resumen y continuar sesión; todo sobre `dnd_dialogs.Card`.
  - Bandeja con estudio: gris sin sesión, verde estudiando, amarillo recordatorio o DND;
    menú Empezar (submenú dinámico de asignaturas)/Terminar, «Hoy» y «Racha».
  - `distraction_blocker.py`: `AppBlocker` (hilo cada `check_seconds`; la lista de procesos
    sale de una instantánea Toolhelp32, ~10 ms, porque `psutil.process_iter` tarda ~1 s la
    primera vez; psutil solo para cerrar. `PROTECTED` nunca, ni esta app; una app que se reabre
    cuenta una vez por minuto). De una distracción solo se guarda el dominio o el .exe
    (`study_session.sanitize_target`). Un fallo inesperado del asistente en el bucle de main.py
    va al log con su traza y un aviso, y Spotify sigue (`study_failed`). Webs: `HostsBlocker`
    escribe `blocking_request.json` y lanza la tarea `SpotifyCoordinator-Hosts`
    (`schtasks /Run`), que ejecuta `hosts_helper.ps1` **desde Program Files** con privilegios
    (instalada una vez con UAC por `hosts_task.ps1`; nunca un .py de la carpeta de la app:
    sería una escalada de privilegios). El ayudante revalida dominios, solo toca su sección
    (marcadores), es byte a byte reversible y no sigue enlaces simbólicos. Los .ps1 llevan BOM
    (PowerShell 5.1 lee los .ps1 sin BOM como ANSI). Tests: hosts temporal (-HostsPath) y una
    tarea de prueba sin privilegios; nunca el hosts real. `blocked_domain_in_title`: el intento
    de abrir una web bloqueada se ve en el título de la página de error del navegador.
- `hotkeys.py` — `HotkeyManager` (RegisterHotKey en un hilo con su bucle de mensajes);
  `normalize_hotkey("Alt+Ctrl+S")` → `"ctrl+alt+s"`, `format_hotkey()` para mostrarlo.
- `dnd_dialogs.py` — diálogos de "Otra duración…" (minutos) y "Hasta las…" (acepta 18:30, 9.05, 18h).
- Plan y estado por tareas en `.kiro/specs/enhanced-features-pack/tasks.md` (fases 1-9 y tarea 25 hechas).
- Relojes: `Controller` usa `time.monotonic()`; DND y estadísticas usan `time.time()` (se persisten).
- `programs.py` — programas para elegir en Bloqueo: accesos del menú Inicio + procesos con
  ventana, con nombre e icono (PowerShell con -EncodedCommand: con «-Command -» los bloques
  de varias líneas fallan en silencio). Sin los de `PROTECTED`, la carpeta de Windows ni
  instaladores. Solo se muestra; se guarda el nombre del .exe.
- `app_identity.py` — la app ante Windows con su nombre e icono, no los de Python:
  AppUserModelID propio registrado en HKCU, `app.ico`/`app.png` (generados), icono en las
  ventanas Tk y en la de pywebview (`window.native.Icon`), y `show_toast()` (notificación
  WinRT): los avisos clásicos de Shell_NotifyIcon salen siempre como «Python».
- `fullscreen.py` — `fullscreen_app(ignore)`: juego o programa a pantalla completa delante
  (`SHQueryUserNotificationState`; detecta también «sin bordes»), sin contar los navegadores de
  `video_apps`. main.py lo suma a `is_dnd_active` del controlador y lo pasa como `is_busy` al
  coordinador: ninguna ventana sale encima de un juego. Los avisos con `focus=False` llevan
  `WS_EX_NOACTIVATE` (`dnd_dialogs.never_activate`): sin eso, pulsar uno sacaba del juego (se
  reprodujo con un clic real; Rocket League, en pantalla completa sin bordes).
- `i18n.py` — español e inglés al estilo gettext: `_("texto en español")` devuelve la
  traducción de `locales/en.json` (o el mismo texto); `N_()` marca constantes que se traducen
  al mostrarlas; `plural(n, "{n} día", "{n} días")`; huecos con nombre y `.format()`, nunca
  f-strings en textos de interfaz. `ui.language` = auto/es/en. Las páginas reciben el catálogo
  (`page_strings()`: settings `load()` y `DATA.i18n` del dashboard) y usan una `_()` igual en
  JS; lo fijo de settings.html lleva `data-i18n`, el dashboard traduce sus textos fijos solo.
  El menú de la bandeja son funciones (`tr()`): cambia de idioma sin reiniciar. Los datos
  («Sin categoría», el texto del botón por defecto) se guardan en español y se traducen al
  mostrarlos. Al añadir un texto de interfaz: márcalo y añade su traducción a en.json
  (`tests/test_i18n.py` falla si falta). El log no se traduce. En los tests «auto» es español.
- `README.md`/`README.en.md` (resumen, instalación, referencia de `config.json`) y
  `GUIA.md`/`GUIDE.md` (guía de uso
  en español: sesiones, bloqueo y su permiso, logros, problemas frecuentes). Mantenerlas
  al día con lo que cambie la app.
- `install_startup.py` — acceso directo en Startup, o en el escritorio con `--desktop`
  (`--remove` para quitarlo). Genera `app.ico` (`system_tray.make_app_icon`, ignorado por git).
  El del escritorio lanza `main.py --shortcut`: si ya hay otra copia, un MessageBox lo dice.
- `run.bat` (con consola, acepta `--debug`) / `run_silent.bat` (pythonw).
- `tests/` — `test_controller.py` (lógica), `test_ui_improvements.py` (render), y con hypothesis:
  `test_config.py`, `test_dnd_manager.py`, `test_animation_manager.py` (ventana y reloj falsos),
  `test_statistics_manager.py`, `test_system_tray.py`, `test_config_gui.py` (Tk real en el hilo
  principal), `test_integration.py` (controlador + DND + estadísticas reales, sin Tk ni winrt).
  `test_error_handling.py`, `test_hotkeys.py` (registra atajos reales poco usados, Ctrl+Alt+Shift+F24, y los pulsa con
  keybd_event). `strategies.py` = estrategias compartidas. `pytest.ini` limita a `tests/`: `test_button_visual.py`
  de la raíz es una prueba manual que abre el botón real (si pytest la recoge, Tk revienta al salir).
  `mock_smtc.py` (SMTC falso, eventos en otro hilo como en Windows) + `test_media_watcher.py`.
  `ui_harness.py` (`UITestHarness`: ejecuta en el hilo de Tk, hover/clic con event_generate,
  capturas con ImageGrab) + `test_visual.py`: `_render` a 96/120/144 dpi y el botón real al DPI
  del equipo (marca `visual`: abre el botón arriba a la derecha un momento). Referencias en
  `tests/visual/` (sin referencia se guarda y el test se salta; `UPDATE_VISUAL=1` las regenera;
  si falla, la captura queda en `tests/visual/failed/`). `conftest.py`: perfiles de hypothesis
  (`HYPOTHESIS_PROFILE=thorough` = 1000 ejemplos). `test_thread_safety.py` (pystray real, menú
  emergente real, Property 9), `test_privacy.py`, `test_backward_compat.py` (config.json de main).
  `test_e2e.py` (marca `e2e`): `amain()` entero en un hilo con MockSMTC, carpeta temporal, diálogos
  sustituidos, reloj de main adelantable y atajos Ctrl+Alt+Shift+F22/F23 (no chocan con la copia
  real de la app, que tiene Ctrl+Alt+S). `test_dashboard_render.py` (marca `visual`): abre el
  dashboard en Chrome headless y falla con cualquier mensaje de consola. `test_v1_compat.py`:
  `test_settings_page.py` (marca `visual`): settings.html en Chrome headless con un API de
  pywebview simulado (datos reales de `load()`). `conftest.py` impide lanzar la tarea real
  `SpotifyCoordinator-Hosts` (tocaría el bloqueo de verdad); las apps de `test_e2e.py` ven
  la tarea como no instalada.
  `tests/fixtures/v1` (config.json, events.json y stats.db escritos por el código de la v1,
  commit b81662f) siguen funcionando sin cambios (por eso el .gitignore ancla `/events.json`).

Flujo: eventos WinRT (otros hilos) → `call_soon_threadsafe` → `MediaWatcher.refresh()` →
`Controller.update(snapshot, now)` → `Actions` (ui.show/hide, pause/play Spotify).

## Comandos
```powershell
.\.venv\Scripts\python -m pytest -q          # tests (deben pasar todos: 829 a 04/11/2026, cobertura 94 %)
.\.venv\Scripts\python -m pytest -q -m "not visual and not e2e"   # rápido
.\.venv\Scripts\python -m pytest -q --cov    # cobertura (.coveragerc)
.\run.bat --debug                            # ejecutar con logs detallados
.\run_silent.bat                             # ejecutar sin consola
.\.venv\Scripts\python install_startup.py    # arrancar con Windows (--remove para quitar)
```
Entorno: Python 3.12 (instalado con winget, nivel usuario) y `.venv` en esta carpeta.
Para parar la copia en marcha: bandeja → Salir. Si no hay bandeja: `Get-Process pythonw | Stop-Process`
(o `python` si se lanzó con consola).

## Decisiones y trampas
- Estado de Spotify/vídeo = solo `Playing` cuenta como sonando; Paused/Stopped/Closed/sin sesión = no suena.
- `wait_seconds` cuenta desde que cambió el estado real; el debounce (1 s) solo filtra parpadeos.
  Con wait=1 y debounce=1 una pausa de ~1 s ya muestra el botón; ajustar en `config.json` si molesta.
- El botón solo se ofrece si Spotify está en **pausa** (no si ya suena).
- El app id de Firefox (instalador normal) es un hash; se reconoce con su alias del registro.
- `config.py`: `clean_app_id()` / `clean_button_text()` = una línea (isprintable), sin vacíos,
  máx. 256 / 60 caracteres; config.json y la ventana usan las mismas reglas.
- Consumo en reposo medido (28/10/2026): 0,54 % de un núcleo (0,045 % del total, 12 núcleos),
  ~31 MB privados. El 70 % es el sondeo de la cola de Tk cada 100 ms; hacerlo por eventos exigiría
  llamar a Tk desde otros hilos, así que se deja.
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

28/10/2026, con la app real del usuario: bandeja, Ctrl+Alt+S, autocierre a 60 s y el aviso de
"sin sesión de vídeo" (vistos en el log), consumo en reposo, 62 FPS de la animación. Cobertura
94 % (main.py 83 %).

No comprobado en real: arranque tras reiniciar Windows, Firefox/Edge (solo con SMTC simulado),
varias pestañas reproduciendo a la vez (ídem).

## Ideas pendientes
- Comprobar el comportamiento con varias pestañas y con Edge/Firefox.