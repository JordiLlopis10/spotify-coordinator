# Guía de uso

Esta guía explica cómo usar Spotify Coordinator en el día a día: el botón de Spotify, el
asistente de estudio y todo lo que lleva (asignaturas, bloqueo, descansos, objetivos, logros y
estadísticas). Para instalarla y para la referencia de `config.json`, mira el
[README](README.md).

- [Lo básico: Spotify y el vídeo](#lo-básico-spotify-y-el-vídeo)
- [El icono de la bandeja](#el-icono-de-la-bandeja)
- [Sesiones de estudio](#sesiones-de-estudio)
- [Asignaturas y temas](#asignaturas-y-temas)
- [Bloqueo de distracciones](#bloqueo-de-distracciones)
- [Recordatorios de descanso](#recordatorios-de-descanso)
- [Objetivos, rachas y logros](#objetivos-rachas-y-logros)
- [El dashboard](#el-dashboard)
- [Privacidad y tus datos](#privacidad-y-tus-datos)
- [Si vienes de la v1](#si-vienes-de-la-v1)
- [Juegos y pantalla completa](#juegos-y-pantalla-completa)
- [Idioma](#idioma)
- [Problemas frecuentes](#problemas-frecuentes)

---

## Lo básico: Spotify y el vídeo

Pon música en Spotify y abre un vídeo en el navegador (Chrome, Edge o Firefox):

1. **El vídeo empieza** → Spotify se pausa solo.
2. **Pausas el vídeo** → al segundo aparece el botón **▶ Reanudar Spotify**, con la canción
   debajo.
3. **Pulsas el botón** → vuelve la música. Con la **✕** lo descartas sin reproducir. Si el vídeo
   vuelve a sonar, el botón se va solo.

Para que no aparezca el botón durante un rato, usa **No molestar** (bandeja, clic derecho en el
botón o el atajo que elijas): hasta que termine el vídeo, 15 min, 30 min, 1 hora, otra
duración o hasta una hora concreta. Spotify se sigue pausando igual.

---

## El icono de la bandeja

Está junto al reloj (si no lo ves, pulsa la flecha **^**). Su color dice el estado:

| Color | Sin el asistente de estudio | Con el asistente de estudio |
|---|---|---|
| 🟢 Verde | Vigilando | Estudiando (hay una sesión en marcha) |
| ⚪ Gris | — | Activado, sin sesión |
| 🟡 Amarillo | No molestar | No molestar, o un recordatorio de descanso esperando respuesta |
| 🔴 Rojo | Error (p. ej. los controles multimedia de Windows no responden) | Igual |

El menú tiene: estado, **Reanudar ahora** (quita No molestar), **No molestar**, y con el
asistente activado **Empezar sesión de estudio** / **Terminar sesión (…)**, **Hoy: …** y
**Racha: …**. Después, **Configuración…** (o Ctrl+Alt+S), **Estadísticas…** (abre el dashboard)
y **Salir**.

---

## Sesiones de estudio

El asistente es opcional: se enciende en **Configuración → Estudio → Asistente de estudio**.

### Empezar

- **Sola, al detectar una clase.** Cuando suena un vídeo en una plataforma educativa, sale un
  cuadro: *«Clase detectada en …: ¿Qué vas a estudiar?»*. Eliges asignatura y, si quieres, tema
  y pulsas **Empezar**. Si no contestas en 30 s (ajustable), la sesión empieza igual como
  «Sin categoría». **Ahora no** deja de preguntar mientras sigas en esa clase (vuelve a
  preguntar si la clase desaparece 5 minutos).
- **A mano, desde la bandeja.** **Empezar sesión de estudio** → asignatura → tema. Sirve para
  estudiar sin vídeo (leer, hacer ejercicios). Las sesiones manuales no terminan solas.

Si prefieres empezarlas siempre a mano, apaga **Empezar al detectar una clase**.

### Qué cuenta como clase

Se reconocen solas: **The Big School, Udemy, Coursera, edX, Khan Academy, Domestika, Platzi,
LinkedIn Learning, Moodle, Canvas, Blackboard, campus o aulas virtuales y Google Meet**, y las
reuniones de **Zoom** y **Teams** de escritorio (solo la ventana de la reunión, no Teams
abierto sin más).

La app mira el título de la pestaña visible de cada ventana del navegador y el título del vídeo
que suena. Si tu campus no se detecta, añade una palabra de su título en **Estudio → Palabras
clave de tu campus** y compruébalo con **Probar la detección** (con la clase abierta). Las
mayúsculas y los acentos dan igual.

### Durante la sesión

- El icono se pone verde y el menú muestra **Terminar sesión (asignatura · minutos)**.
- Si tienes el bloqueo activado, los programas y webs de tu lista no se abren (ver
  [Bloqueo](#bloqueo-de-distracciones)).
- Salen los recordatorios de descanso que tengas activados.

### Terminar

- **Desde la bandeja**: **Terminar sesión (…)**.
- **Sola**: una sesión automática termina tras **15 minutos sin clase** (ajustable en
  **Terminar sola tras**). Cuenta hasta el último momento en que se vio la clase sonando, no
  hasta que se cierra. Ojo: si pausas el vídeo para tomar apuntes más de 15 minutos, o pasas a
  otra pestaña, la sesión automática termina. Para sesiones largas sin vídeo, empiézala a mano.

Al terminar sale un resumen: tiempo, puntuación de enfoque, distracciones evitadas, descansos,
cómo vas con el objetivo de hoy, y los logros nuevos. **Ver estadísticas** abre el dashboard.

### Puntuación de enfoque (0-100)

Cada sesión empieza con **80** y:

- **−5** por cada distracción evitada (programa o web bloqueados que intentaste abrir);
- **+10** si dura 45 minutos o más;
- **+5** si no dejaste ningún recordatorio sin contestar;
- **+5** si no hubo ninguna distracción.

### Si la app se cierra de golpe

La sesión en marcha se guarda cada minuto en `study_state.json`. Al volver a abrir la app se
guarda lo estudiado hasta la última actividad (sin contar el tiempo que estuvo cerrada) y te
pregunta si quieres **continuar** con la misma asignatura (sin respuesta en 60 s, no).

---

## Asignaturas y temas

En **Configuración → Estudio → Asignaturas y temas**: añadir, renombrar y quitar asignaturas,
y dentro de cada una sus temas (escribe y pulsa Intro). Si en el cuadro de «¿Qué vas a
estudiar?» escribes una asignatura o un tema nuevos, se añaden solos a la lista.

El cuadro propone la última asignatura y tema que usaste.

---

## Bloqueo de distracciones

En **Configuración → Bloqueo**. **Solo funciona durante las sesiones de estudio**: fuera de
ellas no se toca nada.

> El interruptor general **Bloquear distracciones** tiene que estar encendido. Si añades un
> programa o una web con él apagado, se enciende solo y te lo dice; con él apagado, las
> secciones de abajo salen atenuadas.

### Programas

Pulsa **Elegir programa…**: sale la lista de los programas del PC (los del menú Inicio y los que
tienes abiertos, que salen primero), cada uno con su icono y un buscador. Marca los que quieras
bloquear. Si alguno no está, escribe su nombre (`juego.exe`) o usa **Buscar un .exe…**.

Si abres uno durante una sesión, se cierra en un par de segundos (**Comprobar cada**) y sale un
aviso.
Los programas del sistema (explorador, servicios de Windows…) y la propia app nunca se cierran,
aunque estén en la lista.

### Webs

1. Enciende **Bloquear webs** y añade los dominios (`youtube.com`, `reddit.com`). Se bloquean
   también `www.`, `m.` y `mobile.`.
2. Pulsa **Activar el permiso** (abajo). Windows pregunta una vez si das permiso.

Durante la sesión, esas webs no cargan en ningún navegador. Al terminar la sesión (o al cerrar
la app) se desbloquean.

**Una pestaña que ya estaba abierta** puede seguir cargando un par de minutos aunque recargues:
el navegador reutiliza la conexión que ya tenía. Ciérrala y vuelve a abrirla.

### El permiso para bloquear webs

Las webs se bloquean con el fichero **hosts** de Windows, que solo puede cambiar un
administrador. Por eso, al pulsar **Activar el permiso**:

- se copia un pequeño script (`hosts_helper.ps1`) a `C:\Program Files\SpotifyCoordinator\`,
  carpeta en la que solo escriben los administradores;
- se crea la tarea programada **SpotifyCoordinator-Hosts**, que ejecuta ese script con permisos.

La app solo le pasa la lista de webs. El script la vuelve a comprobar (solo nombres de dominio)
y solo escribe entre sus marcas `# Focus Study Assistant - Start` y `- End`. El resto del hosts
queda igual, byte a byte.

**Quitar el permiso:** **Configuración → Bloqueo → Quitar el permiso** (Windows vuelve a
preguntar). Quita las webs bloqueadas del hosts, borra la tarea y la carpeta de Program Files.

Si alguna vez desinstalas la app sin hacerlo, puedes quitarlo a mano desde PowerShell como
administrador:

```powershell
schtasks /Delete /TN SpotifyCoordinator-Hosts /F
Remove-Item -Recurse "C:\Program Files\SpotifyCoordinator"
```

y borrar del fichero `C:\Windows\System32\drivers\etc\hosts` las líneas entre
`# Focus Study Assistant - Start` y `# Focus Study Assistant - End`, si quedaran.

---

## Recordatorios de descanso

En **Configuración → Bienestar**. Durante las sesiones, en la esquina contraria al botón y sin
quitarte el foco:

| Recordatorio | Por defecto | Qué dice |
|---|---|---|
| 👁️ Vista | cada 20 min | Regla 20-20-20: mira algo a unos 6 metros durante 20 segundos |
| 🧍 Postura | cada 45 min | Levántate, estira cuello y hombros y camina un par de minutos |
| 💧 Agua | cada 60 min | Bebe un vaso de agua |

- **Hecho**: cuenta como descanso hecho y el siguiente sale tras el intervalo.
- **Posponer N min**: vuelve a salir en esos minutos (5, 10 o 15 por defecto).
- Sin respuesta en 2 minutos, se va solo y cuenta como no hecho.
- Con **No molestar** activo no salen: esperan a que lo quites.
- Con un **juego u otro programa a pantalla completa** tampoco: esperan a que termines o salgas
  de él (ver [Juegos](#juegos-y-pantalla-completa)).

Cada tipo se enciende y se ajusta por separado; **Recordatorios de descanso** los apaga todos.

---

## Objetivos, rachas y logros

En **Configuración → Objetivos**:

- **Objetivo diario**: minutos al día (0 = sin objetivo). Al cumplirlo sale un aviso, y la
  bandeja muestra *Hoy: 45/60 min (75 %)*.
- **Objetivos semanales por asignatura**: minutos de una asignatura de lunes a domingo.
- **Mínimo para la racha**: lo que hay que estudiar para que un día cuente (30 min por
  defecto). La racha son los días seguidos que lo cumples. Sigue viva si estudiaste hoy o ayer;
  si se rompe, al día siguiente te lo dice una vez.

### Logros

Hay 27. Se calculan con tu historial, así que nunca se pierden, y cada uno guarda la fecha en
que lo conseguiste. Se ven en **Objetivos → Tus logros** y en el dashboard.

| | Logro | Cómo |
|---|---|---|
| 🎓 | Primer paso | Termina tu primera sesión |
| 📘 | Buen ritmo | Termina 10 sesiones |
| 📚 | Habitual | Termina 50 sesiones |
| ⏱️ | Primera hora | Estudia 1 hora en total |
| 📖 | Aprendiz dedicado | 10 horas en total |
| 🎯 | Buscador de conocimiento | 50 horas en total |
| 🏆 | Maestro | 100 horas en total |
| 🔥 | En marcha | 3 días seguidos |
| ⭐ | Semana completa | 7 días seguidos |
| 🌠 | Imparable | 14 días seguidos |
| 💎 | Mes de hierro | 30 días seguidos |
| ✨ | Enfoque láser | Una sesión con 100 de enfoque |
| 🧠 | En la zona | 5 sesiones seguidas con 90 o más |
| 🌟 | Campeón del enfoque | 7 días seguidos con una media de 90 o más |
| 🛡️ | Escudo | Evita 10 distracciones |
| 🧱 | Sin distracciones | Evita 50 distracciones |
| 💪 | Voluntad de hierro | Evita 200 distracciones |
| 🧘 | Cuerpo y mente | Haz 10 descansos |
| 💧 | Hábitos sanos | Haz 100 descansos |
| ⛰️ | Concentración profunda | Una sesión de 2 horas o más |
| 🏃 | Maratón | 4 horas en un mismo día |
| 🌅 | Madrugador | Empieza una sesión antes de las 8:00 |
| 🦉 | Búho nocturno | Termina una sesión a partir de las 23:00 |
| 🧭 | Explorador | Estudia 3 asignaturas distintas |
| 🎖️ | Especialista | 20 horas de una misma asignatura |
| ✅ | Objetivo cumplido | Cumple tu objetivo diario por primera vez |
| 📅 | Semana de objetivos | Cumple tu objetivo diario 7 días seguidos |

---

## El dashboard

Bandeja → **Estadísticas…** (o **Ver estadísticas** en el resumen de una sesión). Es una página
que se abre en el navegador, sin internet, con tu tema (claro u oscuro; el botón de arriba a la
derecha lo cambia).

Arriba eliges **7, 30 o 90 días**. Con el asistente activado hay dos pestañas:

- **Estudio** (la de por defecto), con un filtro por asignatura:
  - tiempo estudiado, número de sesiones y enfoque medio; la barra del objetivo de hoy y tu
    racha (y récord);
  - sesiones, enfoque, racha, % de días con el objetivo cumplido, distracciones y descansos;
  - minutos por día (también como tabla) y enfoque por día;
  - tiempo por asignatura con sus temas, y cómo vas con los objetivos de la semana;
  - **Constancia**: un calendario de las últimas 13 semanas (más verde = más estudio);
  - estudio por hora del día y por día de la semana;
  - qué programas y webs se bloquearon más, y descansos hechos y sin hacer;
  - todos los logros, con su fecha.
- **Spotify**: la de siempre (botones mostrados, aceptados, por hora y por app).

Pasa el ratón (o usa las flechas del teclado) por los gráficos para ver los valores exactos.

---

## Privacidad y tus datos

- **Todo se queda en tu PC**, en la carpeta de la app. La app no se conecta a internet y el
  dashboard tampoco.
- De cada sesión se guarda: asignatura, tema, plataforma (p. ej. «moodle»), inicio y fin,
  enfoque, distracciones evitadas y descansos.
- De cada distracción, solo el **nombre del programa** (`discord.exe`) o el **dominio**
  (`reddit.com`). **Nunca** se guardan direcciones completas, títulos de pestañas o de vídeos, ni
  la canción que suena.

En **Configuración → Privacidad**:

- **Exportar sesiones (CSV)…**: todas tus sesiones en una hoja de cálculo.
- **Borrar datos de estudio…**: borra sesiones, distracciones, descansos, logros y objetivos
  cumplidos (y quita un bloqueo de webs que quedara). Lo de Spotify se queda. No se puede
  deshacer.
- **Exportar perfil…** / **Importar perfil…**: toda la configuración (asignaturas, listas de
  bloqueo, objetivos…) en un fichero, para llevarla a otro PC. Al importar se revisa todo y no
  se guarda hasta que pulses **Guardar**.

---

## Si vienes de la v1

No tienes que hacer nada especial:

1. Actualiza los ficheros de la app y reinstala las dependencias (hay nuevas, como `psutil` y
   `pywebview`):

   ```powershell
   .\.venv\Scripts\python -m pip install -r requirements.txt
   ```

2. Arranca la app como siempre.

Tu `config.json`, tus estadísticas (`events.json`, `stats.db`) y No molestar siguen valiendo
tal cual: no se migra ni se reescribe nada. Las opciones nuevas toman su valor por defecto y
el asistente de estudio empieza **apagado**: la app se comporta igual que antes hasta que lo
enciendas. Los datos de estudio se añaden a los mismos ficheros y no cambian tus estadísticas
de Spotify.

---

## Juegos y pantalla completa

Mientras haya delante un juego u otro programa a pantalla completa, también en «pantalla
completa sin bordes», la app no saca ninguna ventana encima:

- los recordatorios y el botón de Spotify esperan, y salen al terminar o al salir del juego;
- si detecta una clase, no pregunta la asignatura hasta entonces;
- si una sesión termina, el resumen llega como aviso de Windows.

Spotify se sigue pausando igual. Los navegadores no cuentan: con un vídeo a pantalla completa,
el botón sale como siempre.

Además, los recordatorios nunca se activan, ni siquiera al pulsarlos: puedes contestarlos sin que
el programa que estés usando pierda el foco.

---

## Idioma

La app está en español y en inglés: bandeja, avisos, ventanas, recordatorios, logros y
dashboard. Al principio usa el idioma de Windows (español si Windows está en español, de
cualquier país; si no, inglés). Para cambiarlo: **Configuración → General → Idioma**
(Automático, Español o English). Se aplica al guardar, sin reiniciar.

Las fechas y los números siguen el idioma elegido. Tus asignaturas, temas y el texto del botón
se quedan como los escribiste (el texto del botón por defecto sí se traduce).

---

## Problemas frecuentes

**He añadido una web y no se bloquea.** Comprueba, por orden:

1. Que haya una **sesión de estudio en marcha** (icono verde). Fuera de las sesiones no se
   bloquea nada.
2. Que estén encendidos **Bloquear distracciones** y **Bloquear webs**, y que el permiso diga
   **Permiso activado**.
3. Si la web ya estaba abierta, **cierra la pestaña y ábrela de nuevo** (el navegador reutiliza
   la conexión un rato).

**La sesión terminó sola antes de tiempo.** Las sesiones automáticas terminan tras 15 minutos
sin ver la clase sonando: si pausas el vídeo mucho rato o cambias a otra pestaña, cuenta como
que ya no hay clase. Sube **Terminar sola tras** o empieza la sesión a mano desde la bandeja.

**No detecta mi campus.** Abre la clase, ve a **Configuración → Estudio**, añade una palabra del
título de la pestaña en **Palabras clave de tu campus** y pulsa **Probar la detección**.

**No sale el botón de Spotify.** Tiene que estar abierto Spotify (la app de escritorio) y el
vídeo en Chrome, Edge o Firefox. Para otro reproductor, añádelo en **Configuración →
Aplicaciones**. Las sesiones que ve Windows se apuntan en `spotify_coordinator.log` al arrancar.

**El icono está rojo.** Windows no deja leer sus controles multimedia. La app lo reintenta sola
cada 10 s; si sigue, reinicia la app (bandeja → **Salir** y vuelve a abrirla).

**Abro el acceso directo y no pasa nada.** Si la app ya estaba abierta, sale un aviso: búscala
en la bandeja.
