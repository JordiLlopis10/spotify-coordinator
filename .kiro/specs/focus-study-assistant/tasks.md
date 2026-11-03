# Implementation Plan: Focus Study Assistant (v2.0)

## Overview

Convierte Spotify Coordinator en un asistente de estudio: sesiones de estudio por asignatura y
tema, detección de plataformas educativas, bloqueo de distracciones (apps y webs), recordatorios
de bienestar, objetivos, rachas, logros, puntuación de enfoque y estadísticas de estudio.

Parte del código de la v1 tal como está en `main` (476 tests, 94 % de cobertura), no del que
describía el diseño original. Todo lo nuevo está **desactivado por defecto**: sin configurar,
la app se comporta exactamente igual que la v1 (requisito 16.5).

Lenguaje: Python 3.12 (el del proyecto). Tests: pytest + hypothesis (ya instalados).

## Decisiones de adaptación al código actual

El diseño de Kiro se escribió sobre una versión anterior. Estas decisiones lo ajustan al código
real; donde el diseño y este plan difieran, manda este plan.

1. **Configuración en `config.json`, no en `study_config.json`.** Cuatro secciones nuevas
   (`study`, `blocking`, `wellness`, `goals`) como dataclasses congeladas en `config.py`, con la
   misma validación permisiva de la v1. Así funcionan sin código nuevo la recarga en caliente,
   la recuperación de un config dañado, la validación de la ventana y la exportación (14.6, 14.7).
2. **`events.json` sigue siendo la única fuente de verdad.** Rachas, objetivos, logros y totales
   por asignatura se **recalculan** a partir de los eventos (como ya hace `stats.db`), en vez de
   guardarse en `achievements.json`, `streaks.json` y `goals.json`. Así no se pueden
   desincronizar y un borrado selectivo es trivial. Solo hay un fichero de estado nuevo:
   `study_state.json` (sesión activa, para recuperarla tras un cierre inesperado, y última
   asignatura y tema elegidos).
3. **La ventana de configuración es la web** (`settings.html` + `settings_window.py`). Las
   secciones nuevas (Estudio, Bloqueo, Bienestar, Objetivos) van ahí. La ventana Tk de respaldo
   (`config_gui.py`) conserva las opciones de la v1 y no gana pestañas nuevas.
4. **Detección de plataformas sin URL.** Windows (SMTC) solo da el app id («chrome.exe») y el
   título del vídeo. La plataforma se deduce del título del vídeo y de los títulos de las
   ventanas del navegador («… - Moodle», «Udemy», «Coursera», «Campus virtual»…), más los
   procesos de las apps de escritorio (Zoom, Teams). Los títulos se comparan en memoria y
   **nunca se guardan ni se escriben en el log** (17.3). Prioridad: campus Moodle o Canvas,
   Udemy y Coursera, que son las plataformas del usuario.
5. **Bloqueo de webs con una tarea programada.** Editar el fichero hosts exige permisos de
   administrador y la app no los tiene. Al activar el bloqueo de webs, Windows pide permiso
   **una sola vez** (UAC) y se crea una tarea programada con privilegios
   (`SpotifyCoordinator-Hosts`). Después la app la lanza sin avisos al empezar y al acabar cada
   sesión. El ayudante (`hosts_helper.py`) solo escribe o quita su propia sección marcada del
   hosts y solo con dominios validados (`[a-z0-9.-]`), así que la tarea no da más poder que ese
   (3.6, 3.8). Además, al arrancar la app se limpia una sección que hubiera quedado de una
   sesión mal cerrada. La «página de aviso» del 3.3 no se hace: exigiría un servidor web local
   en el puerto 80 y los sitios HTTPS darían error de certificado. En su lugar se muestra una
   notificación de la app.
6. **Bloqueo de apps con psutil** (dependencia nueva), comprobando cada 2 s en un hilo propio y
   con una lista de procesos del sistema que nunca se tocan (4.6).
7. **Los recordatorios de bienestar necesitan botones** («Hecho» y «Posponer»), y las
   notificaciones de la bandeja (pystray) no los tienen. Se muestran en un aviso propio de Tk,
   con el estilo de la app, en la esquina contraria a la del botón de Spotify.
8. **Ventanas de la sesión** (elegir asignatura y tema, resumen al terminar): Tk con el estilo
   de los diálogos de No molestar (`dnd_dialogs.prompt`).
9. **Iconos de la bandeja.** Con el estudio desactivado, igual que en la v1 (verde/amarillo/rojo).
   Con el estudio activado: gris = sin sesión, verde = estudiando, amarillo = recordatorio
   pendiente o No molestar, rojo = error (15.6).
10. **Idiomas al final** (fase 9): primero todo en español; después se sacan los textos a
    ficheros de idioma y se añade el inglés (requisito 20).
11. **Sin tablas nuevas en `stats.db`**: los datos de estudio se agregan en memoria desde
    `events.json` (90 días caben de sobra). El dashboard se genera en Python como hasta ahora.

## Tasks

### Fase 1 — Base: configuración, modelos y detección

- [x] 1. Configuración de la v2.0
  - [x] 1.1 Secciones nuevas en `config.py`
    - `StudySettings`: `enabled` (false), `subjects` {asignatura: [temas]}, `custom_platforms`
      (palabras clave), `auto_start` (true), `prompt_timeout_seconds` (30),
      `auto_end_minutes` (15: sin vídeo educativo durante ese tiempo, la sesión termina)
    - `BlockingSettings`: `enabled` (false), `apps` (nombres .exe), `websites` (dominios o
      patrones con `*`), `block_websites` (false), `check_seconds` (2)
    - `WellnessSettings`: `enabled` (true), intervalos de vista/postura/agua (20/45/60 min),
      cada uno activable, y posponer (5/10/15 min)
    - `GoalsSettings`: `daily_minutes` (0 = sin objetivo), `weekly_subject_minutes`
      {asignatura: minutos}, `streak_minimum_minutes` (30)
    - Validación permisiva como en la v1 (un valor malo usa el de por defecto y lo explica en
      el log), nombres de asignatura de una línea, dominios y .exe validados, sin duplicados
    - _Requisitos: 2.1, 2.2, 3.1, 4.1, 5.1, 6.1, 7.1, 8.1, 9.1, 14.6, 16.3_
  - [x] 1.2 Formulario: `form_from_config` / `config_from_form` con los campos nuevos (los usa
    la ventana web), sin romper la ventana Tk
    - _Requisitos: 14.5, 14.6_
  - [x]* 1.3 Tests: ida y vuelta (Property 1 de la v1 ampliada), validación de cada campo, un
    `config.json` de la v1 carga con todo lo nuevo desactivado
    - _Requisitos: 16.3, 16.5_
  - [x] 1.4 `requirements.txt`: añadir `psutil`
    - _Requisitos: 4.2_

- [x] 2. Detección de plataformas educativas (`platforms.py`)
  - [x] 2.1 `KNOWN_PLATFORMS` con palabras clave por plataforma (Moodle, Canvas, «campus
    virtual», Blackboard, Udemy, Coursera, edX, Khan Academy, Domestika, LinkedIn Learning,
    Google Meet, YouTube solo si se añade a mano) y procesos de escritorio (Zoom, Teams)
  - [x] 2.2 `classify(app_id, texts, processes, custom)`: plataforma o None, comparando sin
    distinguir mayúsculas ni acentos; las palabras personalizadas tienen prioridad
  - [x] 2.3 Lectura de los títulos de las ventanas del navegador de la sesión de vídeo
    (EnumWindows + GetWindowText, solo de ese proceso) y del título del vídeo (SMTC), en memoria
  - [x]* 2.4 **Property 1: detección coherente.** Para cualquier texto que contenga una palabra
    clave conocida o personalizada, `classify` devuelve esa plataforma; sin palabra clave, None
    - _Requisitos: 1.1, 1.2, 1.4_
  - [x]* 2.5 Test de privacidad: los títulos no llegan a ningún evento ni al log
    - _Requisitos: 17.3_

- [x] 3. Modelos de estudio (`study_session.py`)
  - [x] 3.1 `StudySession` (congelada): id, subject, topic, platform, started_at,
    distractions {"app": n, "website": n}, breaks {tipo: completados}, breaks_missed, manual
  - [x] 3.2 `SessionSummary`: duración, puntuación de enfoque, distracciones, descansos,
    progreso del objetivo diario, logros nuevos
  - [x] 3.3 `StudyState` persistido en `study_state.json` (escritura atómica): sesión activa,
    último guardado (`last_seen`), última asignatura y tema
    - _Requisitos: 2.5, 13.6, 19.4, 19.6_

- [x] 4. Punto de control 1
  - Todos los tests pasan (los 476 de la v1 y los nuevos); un `config.json` de la v1 carga igual.

### Fase 2 — Lógica pura: sesiones, bienestar, gamificación y estadísticas

- [x] 5. `StudySessionManager`
  - [x] 5.1 `start(platform, subject, topic, now, manual)` y `end(now)` → `SessionSummary`;
    una sola sesión activa; evento `study_session_started` / `study_session_ended`
  - [x] 5.2 `record_distraction(kind, now)` y `record_break(kind, completed, now)` con su evento
  - [x] 5.3 Final automático: si la sesión empezó sola y pasan `auto_end_minutes` sin vídeo
    educativo, termina con la hora del último momento de actividad (no la de la comprobación)
  - [x] 5.4 Guardado periódico de la sesión activa (cada 60 s) y recuperación al arrancar: si
    hay una sesión sin cerrar, se cierra con su `last_seen` (como mucho se pierde 1 min, 19.6)
    y se pregunta si continuar
  - [x] 5.5 Asignaturas: la última elegida se ofrece por defecto; sin respuesta en
    `prompt_timeout_seconds` → «Sin categoría»
  - [x]* 5.6 **Property 2: duración = fin − inicio.** **Property 3: sin respuesta → «Sin
    categoría».** **Property 4: la última elección se ofrece la próxima vez.** **Property 5:
    todo el tiempo se atribuye a la asignatura y tema de la sesión.**
    - _Requisitos: 1.3, 1.5, 2.3, 2.4, 2.5, 2.6, 13.3, 13.7, 19.4, 19.6_

- [x] 6. `WellnessMonitor` (`wellness.py`)
  - [x] 6.1 `start(now)`, `stop()`, `tick(now)` → recordatorio pendiente o None; un temporizador
    por tipo (vista, postura, agua), activable cada uno
  - [x] 6.2 `snooze(kind, now)`, `complete(kind, now)`, `dismiss(kind, now)`; un recordatorio sin
    respuesta en 2 min cuenta como no hecho
  - [x] 6.3 Mensajes y consejos (regla 20-20-20, estiramientos, beber agua)
  - [x] 6.4 Con No molestar activo no se muestra nada; al acabar, salen los que vencieron
    mientras tanto (uno a la vez, con 1 min entre ellos)
  - [x]* 6.5 **Property 11: tiempo ≥ intervalo → recordatorio.** **Property 12: posponer N min →
    vuelve exactamente a los N min.** **Property 13: con No molestar, ninguno.** **Property 14:
    cada recordatorio respondido o ignorado queda registrado.**
    - _Requisitos: 5.1–5.6, 6.1–6.5, 7.1–7.4_

- [x] 7. Gamificación (`gamification.py`, funciones puras sobre el historial)
  - [x] 7.1 `focus_score(minutes, distractions, breaks_done, breaks_expected)`: base 80, −5 por
    distracción, +10 si ≥ 45 min, +5 si se hicieron todos los descansos esperados, +5 sin
    distracciones; entre 0 y 100. «Todos los descansos» = no se ignoró ninguno de los
    recordatorios que aparecieron (si los recordatorios están apagados, no penaliza)
  - [x] 7.2 `streaks(minutes_by_day, minimum, today)` → (actual, más larga, ¿se rompió?)
  - [x] 7.3 Objetivos: progreso diario (se reinicia a medianoche), semanal por asignatura (se
    reinicia el lunes a las 00:00), tasa de días con el objetivo cumplido
  - [x] 7.4 Al menos 20 logros (horas totales, sesiones, rachas, enfoque, distracciones evitadas,
    descansos, madrugador o nocturno, asignaturas…), cada uno con fecha de desbloqueo deducida
    del historial
  - [x] 7.5 `new_achievements(before, after)` para avisar solo de los recién conseguidos
  - [x]* 7.6 **Properties 15–27:** rango 0–100, más distracciones nunca suben la puntuación,
    bonus por duración y por descansos, media = suma / número, progreso = acumulado / objetivo
    limitado a [0, 1], reinicios diario y semanal, solo cuenta la propia asignatura, racha =
    días seguidos que acaban hoy o ayer, nunca más que los días distintos, un logro conseguido
    no se pierde
    - _Requisitos: 8.1–8.5, 9.1–9.5, 10.1–10.4, 10.7, 11.1–11.5_

- [x] 8. Estadísticas de estudio (`study_stats.py`)
  - [x] 8.1 Tipos de evento nuevos en `EventType` (sesión iniciada o terminada, distracción
    bloqueada, recordatorio mostrado o respondido, logro, objetivo) y metadata permitida
    ampliada (asignatura, tema, plataforma, minutos, puntuación, tipo de distracción, nombre
    del .exe o dominio, tipo de descanso, id de logro u objetivo). Nada de URLs ni títulos
  - [x] 8.2 `aggregate_study(events)`: por día (minutos, sesiones, puntuación media,
    distracciones por tipo, descansos hechos y no hechos, minutos por asignatura y tema), por
    hora del día y por día de la semana
  - [x] 8.3 `export_study_csv(records, path)`: una fila por sesión con fecha, asignatura, tema,
    plataforma, minutos, puntuación, distracciones y descansos (nombres que empiezan
    por = + - @ se neutralizan: serían fórmulas en Excel)
  - [x]* 8.4 **Property 28: total = suma de las sesiones.** **Property 29: la suma por
    asignatura = el total.** **Property 9: cada distracción aparece en las estadísticas.**
    **Property 33: los eventos de la v1 siguen intactos.**
    - _Requisitos: 4.5, 12.1–12.5, 12.10, 16.4, 16.6_

- [x] 9. Punto de control 2
  - Toda la lógica nueva probada sin Tk ni Windows; cobertura ≥ 95 % en los módulos nuevos.

### Fase 3 — Bloqueo de distracciones

- [x] 10. Apps (`distraction_blocker.py`)
  - [x] 10.1 `PROTECTED` (svchost, explorer, dwm, csrss, winlogon, lsass, services, la propia
    app y su Python…) y `should_terminate(name, blocklist)`
  - [x] 10.2 Hilo de vigilancia con psutil cada `check_seconds` mientras haya sesión; cierra
    los procesos de la lista (terminate y, si no responde, kill), registra la distracción con
    el nombre del .exe y avisa
  - [x] 10.3 Sin permiso para cerrar un proceso: se registra como intento y se sigue
  - [x]* 10.4 **Property 10: un proceso protegido nunca se cierra, esté o no en la lista.**
    Tests con procesos falsos y uno real (un `python -c "sleep"` lanzado por el test)
    - _Requisitos: 4.1–4.6, 18.4, 19.2_

- [x] 11. Webs
  - [x] 11.1 Funciones puras: validar dominios y patrones, `matches(domain, pattern)`
    (subdominios y `*`), generar y quitar la sección marcada del hosts sin tocar el resto
  - [x] 11.2 `hosts_helper.ps1` (lo ejecuta la tarea con privilegios): lee la lista de
    `blocking_request.json`, vuelve a validar cada dominio, escribe el hosts con copia de
    seguridad y escritura atómica, y vacía la caché DNS (`ipconfig /flushdns`)
    - **PowerShell y no Python, por seguridad:** la tarea ejecuta el PowerShell de Windows
      con el script copiado a `C:\Program Files\SpotifyCoordinator\` (solo escriben los
      administradores). Un script o un Python de la carpeta de la app (escribible por el
      usuario) dejaría a cualquier programa ejecutar código con privilegios sin UAC.
      La app solo pasa datos (JSON), que el script revalida; no sigue enlaces simbólicos.
  - [x] 11.3 Instalar y desinstalar la tarea programada (`schtasks`, pidiendo permiso con UAC
    una sola vez) desde la ventana de configuración; comprobar si está instalada
  - [x] 11.4 `HostsBlocker.apply/remove` (al empezar y al acabar la sesión; la llamada desde
    la sesión y la limpieza al arrancar se conectan en la fase 4); al arrancar la app se limpia
    una sección que hubiera quedado. Si algo falla: aviso y la sesión sigue sin bloquear webs
  - [x]* 11.5 **Property 6: subdominios.** **Property 7: comodines.** **Property 8: aplicar y
    quitar deja el hosts exactamente como estaba.** Tests con un hosts temporal (nunca el real)
    - _Requisitos: 3.1–3.8, 19.3_

- [x] 12. Punto de control 3
  - Probado con un proceso real y un hosts falso; el hosts real no se toca en los tests.

### Fase 4 — Integración en la app

- [x] 13. Controlador y `main.py`
  - [x] 13.1 `MediaWatcher.video_details()` (app id, si suena, título y artista) en vez de un
    campo en `Snapshot`: el controlador de la v1 no cambia; main.py detecta cada 5 s
  - [x] 13.2 `StudyCoordinator` (en `study_session.py`, sin Tk) une sesión, bienestar,
    bloqueo y gamificación: decide cuándo pedir asignatura, cuándo empezar y acabar, y qué avisos
    mostrar. `main.py` solo lo conecta (tick del bucle principal)
  - [x] 13.3 El controlador de la v1 no cambia de comportamiento: sigue pausando Spotify y
    ofreciendo el botón durante las sesiones
  - [x] 13.4 Recarga en caliente de las secciones nuevas (activar o desactivar el estudio o el
    bloqueo con una sesión en marcha)
  - [x]* 13.5 **Property 30: el bloqueo se activa si y solo si está configurado.** **Property
    32: una plataforma detectada sin sesión activa la inicia (si `auto_start`).**
    - _Requisitos: 13.5, 13.7, 16.1, 16.2_

- [x] 14. Bandeja
  - [x] 14.1 Menú: «Empezar sesión de estudio» con submenú de asignaturas (y temas) y «Otra…»,
    «Terminar sesión» si hay una, progreso del día («Hoy: 45/120 min, 38 %»), racha
  - [x] 14.2 Colores gris/verde/amarillo/rojo con el estudio activado (decisión 9)
  - [x] 14.3 Tooltip: asignatura y tema, tiempo, enfoque, objetivo y racha (máx. 127 caracteres)
    - _Requisitos: 10.5, 13.1, 13.2, 13.4, 15.1–15.6_

- [x] 15. Ventanas de la sesión (`study_dialogs.py`, Tk con el estilo de la app)
  - [x] 15.1 Elegir asignatura y tema: lista de asignaturas con sus temas, «Nueva…», la última
    preseleccionada, cuenta atrás visible de 30 s → «Sin categoría»
  - [x] 15.2 Aviso de recordatorio («Hecho», «Posponer N min»), no modal y siempre encima
  - [x] 15.3 Resumen al terminar: duración, enfoque, distracciones, descansos, objetivo y logros
  - [x] 15.4 Avisos de logro, de objetivo cumplido y de racha rota (notificación de la bandeja)
  - [x]* 15.5 **Property 31: el resumen muestra la duración, la puntuación y las distracciones
    reales.** Tests con Tk real, como los de los diálogos de No molestar
    - _Requisitos: 2.3, 2.4, 5.4, 5.5, 8.3, 9.3, 10.3, 10.4, 13.6_

- [x] 16. Punto de control 4
  - Flujo completo en test de punta a punta (MockSMTC + títulos falsos + procesos falsos):
    detección → asignatura → bloqueo → recordatorio → fin → estadísticas.

### Fase 5 — Ventana de configuración y dashboard

- [x] 17. Secciones nuevas en `settings.html`
  - [x] 17.1 Estudio: activar, asignaturas y temas (añadir, renombrar, borrar), plataformas
    personalizadas, inicio y fin automáticos
  - [x] 17.2 Bloqueo: activar, apps (chips + selector de .exe), webs, instalar o quitar la
    tarea de permisos con su explicación, «Probar»
  - [x] 17.3 Bienestar: interruptor y deslizador por tipo, posponer
  - [x] 17.4 Objetivos y logros: objetivo diario, objetivos semanales por asignatura, racha
    mínima, logros conseguidos y racha actual (solo lectura)
  - [x] 17.5 Privacidad: qué se guarda y qué no; «Borrar datos de estudio» (con confirmación)
  - [x] 17.6 Exportar e importar perfil (`config.json` completo, validado al importar)
    - _Requisitos: 14.1–14.7, 17.4, 17.5_

- [x] 18. Dashboard de estudio (`dashboard_template.html`)
  - [x] 18.1 Pestañas «Estudio» y «Spotify» (la v1 intacta); en Estudio: cifra principal (horas
    del periodo), enfoque medio, racha actual y más larga, objetivo del día
  - [x] 18.2 Tiempo por asignatura (barras horizontales con desglose por tema), puntuación de
    enfoque en el tiempo (línea), calendario de rachas (mapa de calor), horas y días de la semana
    más productivos, distracciones por tipo, descansos hechos o no, objetivos (barras de
    progreso), logros (rejilla con fecha)
  - [x] 18.3 Filtro por asignatura además del periodo; mismo validador de paleta, tooltips,
    vista de tabla y comprobación en Chrome headless que en la v1
    - _Requisitos: 2.7, 8.5, 9.5, 10.6, 11.6, 11.7, 12.1–12.9, 18.6_

- [x] 19. Punto de control 5
  - Capturas revisadas de la ventana y del dashboard, en oscuro y en claro, y en móvil.
  - _Nota: Chrome headless no baja de 500 px de ancho en Windows; la captura de móvil se hace
    con la página dentro de un iframe de 390 px._

### Fase 6 — Datos, privacidad y errores

- [x] 20. Compatibilidad y migración
  - [x] 20.1 Un `config.json`, un `events.json` y un `stats.db` de la v1 funcionan sin cambios
    (sin migración destructiva: los eventos nuevos se añaden a los de siempre)
  - [x]* 20.2 **Property 33** sobre ficheros reales de la v1; los tests de la v1 siguen pasando
    - _Nota: `tests/fixtures/v1` lo generó el código de la v1 (commit b81662f); `test_v1_compat.py`._
    - _Requisitos: 16.1–16.6_

- [x] 21. Privacidad
  - [x] 21.1 `sanitize_target`: solo dominio (sin ruta ni consulta) o nombre del .exe (sin ruta)
  - [x] 21.2 Borrar datos de estudio: quita los eventos de estudio de `events.json` (con el
    mismo bloqueo entre procesos), `study_state.json` y la sección del hosts; conserva lo de
    Spotify
  - [x] 21.3 `test_privacy.py` ampliado: ningún módulo nuevo importa red; ni títulos ni URLs en
    eventos, log ni exportación
    - _Requisitos: 17.1–17.6_

- [x] 22. Errores y recuperación
  - [x] 22.1 Hosts o tarea fallan → aviso y se sigue sin bloquear webs
  - [x] 22.2 Sesión interrumpida → recuperada al arrancar (5.4)
  - [x] 22.3 Todo error al log con contexto; aviso en la bandeja si afecta al usuario
    - _Nota: un fallo inesperado del asistente en el bucle de main.py va al log con su traza
      (el mismo, como mucho cada 10 min) y avisa una vez; Spotify sigue funcionando._
    - _Requisitos: 19.1–19.6_

- [x] 23. Rendimiento
  - [x] 23.1 Medir con la app real: en reposo ≤ 0,1 %; con sesión y bloqueo ≤ 1 %; memoria
    ≤ 100 MB; cada comprobación de procesos ≤ 500 ms; dashboard de 90 días ≤ 2 s
    - _Requisitos: 18.1–18.6_
    - _Medido el 29/10/2026 (12 núcleos, 120 s): en reposo 0,01 % (58 MB); sesión con bloqueo
      0,05 % (0,56 % de un núcleo); pasada de procesos 11 ms (máx. 13); dashboard de 90 días con
      ≈17 000 eventos 0,41 s. La primera pasada con `psutil.process_iter` tardaba ~1 s: la lista
      de procesos sale ahora de una instantánea Toolhelp32 (~10 ms siempre)._

### Fase 7 — Pruebas de punta a punta

- [x] 24. Tests e2e (marca `e2e`, como en la v1)
  - [x] 24.1 Sesión automática completa con plataforma detectada y asignatura elegida
  - [x] 24.2 Sesión manual desde la bandeja con bloqueo de una app real de prueba
  - [x] 24.3 Recordatorio, posponer y No molestar
  - [x] 24.4 Logros, racha y objetivo (adelantando el reloj, como en la v1)
  - [x] 24.5 Recuperación tras cerrar la app con una sesión en marcha
    - _Requisitos: todos_
    - _Nota: en `test_e2e.py` (24.1 `test_study_session_end_to_end`; 24.2-24.5 al final). La
      bandeja usa el reloj real y el asistente el de main (adelantable): por eso el No
      molestar del test es «Hasta que termine el vídeo» y la racha se mira en la bandeja._

### Fase 8 — Documentación

- [x] 25. README y guía de uso en español: sesiones, asignaturas, bloqueo (con la tarea de
  permisos y cómo quitarla), bienestar, objetivos, logros, dashboard, privacidad, migración
  desde la v1
  - _Requisitos: 17.5, 20.6_
  - _Nota: README.md (resumen, instalación, `config.json` completo) y GUIA.md (uso paso a
    paso, permiso del hosts y cómo quitarlo a mano, logros, problemas frecuentes)._

### Fase 9 — Idiomas

- [x] 26. Español e inglés
  - [x] 26.1 `i18n.py` con los textos en `locales/es.json` y `locales/en.json`; idioma de
    Windows en el primer arranque; ajuste `language` en la configuración
  - [x] 26.2 Pasar a claves los textos de la bandeja, los diálogos, el botón, la ventana de
    configuración y el dashboard
  - [x] 26.3 Fechas y números con el formato del idioma; README en inglés
    - _Requisitos: 20.1–20.6_
    - _Nota (adaptación): como gettext, la clave es el propio texto en español, así que no hay
      `es.json` (sería idéntico) y un texto sin traducir sale en español. `locales/en.json` tiene
      los 600 textos; `tests/test_i18n.py` comprueba que no falte ni sobre ninguno y que los
      huecos `{...}` coincidan. `ui.language` = auto/es/en (auto = el idioma de Windows, se
      decide en cada arranque); se cambia en caliente. Documentación: README.en.md y GUIDE.md._

- [x] 27. Punto de control final
  - Todos los tests (v1 + v2) pasan, cobertura ≥ 94 %, rendimiento medido, privacidad
    comprobada, documentación al día.
  - _Hecho el 03/11/2026: 810 tests, cobertura 94 %, rendimiento de la tarea 23, privacidad de la
    tarea 21 (con los módulos nuevos), README/GUIA en español y en inglés._

## Notes

- Las tareas con `*` son tests (no opcionales en la práctica: se hacen con cada tarea).
- Cada fase termina con todos los tests pasando, un commit en su rama y la app reiniciada.
- Las propiedades numeradas son las del diseño (`design.md`).
- Nunca se toca el hosts real en los tests; las pruebas de bloqueo usan un hosts temporal y
  un proceso lanzado por el propio test.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.4", "2.1", "3.1"] },
    { "id": 1, "tasks": ["1.2", "1.3", "2.2", "2.3", "2.4", "2.5", "3.2", "3.3"] },
    { "id": 2, "tasks": ["4"] },
    { "id": 3, "tasks": ["5.1", "6.1", "7.1", "7.2", "8.1"] },
    { "id": 4, "tasks": ["5.2", "5.3", "5.4", "5.5", "6.2", "6.3", "6.4", "7.3", "7.4", "8.2", "8.3"] },
    { "id": 5, "tasks": ["5.6", "6.5", "7.5", "7.6", "8.4", "9"] },
    { "id": 6, "tasks": ["10.1", "10.2", "10.3", "11.1"] },
    { "id": 7, "tasks": ["10.4", "11.2", "11.3", "11.4", "11.5", "12"] },
    { "id": 8, "tasks": ["13.1", "13.2", "13.3", "13.4", "13.5"] },
    { "id": 9, "tasks": ["14.1", "14.2", "14.3", "15.1", "15.2", "15.3", "15.4", "15.5", "16"] },
    { "id": 10, "tasks": ["17.1", "17.2", "17.3", "17.4", "17.5", "17.6", "18.1", "18.2", "18.3", "19"] },
    { "id": 11, "tasks": ["20.1", "20.2", "21.1", "21.2", "21.3", "22.1", "22.2", "22.3", "23.1"] },
    { "id": 12, "tasks": ["24.1", "24.2", "24.3", "24.4", "24.5"] },
    { "id": 13, "tasks": ["25", "26.1", "26.2", "26.3", "27"] }
  ]
}
```
