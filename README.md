# CV Rhythm Game — Warriyo: Mortals

Juego de ritmo controlado por **visión por computadora**: el jugador usa la
webcam para mover la mano hacia las **4 esquinas** de la pantalla y "pulsar"
las flechas que aparecen al ritmo de la canción.

Proyecto pensado como **proyecto final del curso de Computer Vision**.

---

## Objetivo del proyecto

Aplicar visión por computadora a una experiencia interactiva real:

- Capturar vídeo en tiempo real con **OpenCV**.
- Detectar la mano del jugador con **MediaPipe Hands**.
- Convertir la posición de la mano en un cursor sobre una ventana de
  **Pygame**.
- Sincronizar las acciones del jugador con una canción usando **BPM fijo**.
- Implementar un sistema de puntuación, combo y dificultad típico de un
  juego de ritmo.

---

## Descripción general

- El juego está diseñado **exclusivamente** para la canción
  *Warriyo - Mortals (feat. Laura Brehm)* (Future Trap, NCS, libre de
  copyright).
- BPM **fijo en 90** (no se detecta automáticamente).
- 4 zonas activas, una por esquina de la ventana:
  `top_left`, `top_right`, `bottom_left`, `bottom_right`.
- 3 dificultades: **Fácil**, **Normal** y **Difícil**.
- Las notas siguen una **beatmap manual** definida en `beatmaps.py`.
- El jugador acierta poniendo la mano dentro de la zona correcta dentro
  de la ventana de tiempo permitida.

---

## Librerías utilizadas

| Librería       | Uso                                                          |
|----------------|--------------------------------------------------------------|
| `pygame`       | Ventana del juego, audio (música), HUD, eventos de teclado.  |
| `opencv-python`| Captura y manipulación de frames de la webcam.               |
| `mediapipe`    | Detección de la mano y de la punta del dedo índice.          |
| `numpy`        | Manipulación de imagen para el fondo de cámara.              |

---

## Instalación de dependencias

Se recomienda usar un entorno virtual:

```bash
python3 -m venv .venv
source .venv/bin/activate         # Linux / macOS
.venv\Scripts\activate            # Windows
```

Instalar dependencias:

```bash
pip install pygame opencv-python mediapipe numpy
```

Si MediaPipe da problemas durante la instalación, suele ayudar:

```bash
pip install --upgrade pip
pip install mediapipe
```

---

## Cómo ejecutar el juego

Desde la carpeta `rhythm_cv_game/`:

```bash
python main.py
```

Controles:

- **Menú**:
  - `← →` o `1 / 2 / 3`: cambiar dificultad
  - `Enter` o `Espacio`: iniciar
  - `Q` o `Esc`: salir
- **Partida**:
  - Mueve la mano frente a la webcam para mover el cursor amarillo.
  - `Esc`: abandonar y volver al menú.
- **Resultados**:
  - `R`: reiniciar partida con la misma dificultad
  - `M`: volver al menú
  - `Q` o `Esc`: salir

---

## Cómo colocar el archivo MP3

El proyecto espera el archivo en:

```
rhythm_cv_game/assets/song.mp3
```

Para simplificar el código, **renombra el archivo original** a `song.mp3`
y colócalo dentro de la carpeta `assets/`. Si prefieres no renombrarlo,
puedes editar la constante `SONG_PATH` en `config.py`.

Si el archivo no se encuentra, el juego mostrará un error claro al iniciar.

---

## Cómo funciona la detección de manos

`hand_tracker.py` encapsula toda la parte de visión por computadora:

1. **Captura**: `cv2.VideoCapture(0)` abre la webcam por defecto.
2. **Espejo**: el frame se voltea horizontalmente con `cv2.flip(frame, 1)`
   para que el jugador se vea como en un espejo (mover la mano a la
   derecha mueve el cursor a la derecha).
3. **Conversión a RGB**: MediaPipe espera RGB, OpenCV trabaja en BGR.
4. **Detección con MediaPipe Hands**:
   - `max_num_hands=1` (solo se detecta una mano).
   - Confianza mínima de detección y tracking ajustables en `config.py`.
5. **Punto de referencia**: se usa el **landmark 8** (punta del dedo
   índice) como cursor del jugador. Está parametrizado en
   `HAND_LANDMARK_INDEX` por si se quiere usar otro punto (por ejemplo,
   `0` para la base de la palma).
6. **Mapeo a la ventana del juego**: las coordenadas normalizadas
   `(x, y) ∈ [0, 1]` se multiplican por el tamaño de la ventana de
   Pygame para obtener un cursor en pantalla.
7. **Visualización**: se dibujan los landmarks y un círculo amarillo
   sobre la punta del dedo índice como ayuda visual.

Si en un frame **no se detecta mano**, el juego sigue corriendo
normalmente, simplemente no se registran aciertos.

---

## Cómo funciona el sistema de zonas

Las 4 zonas se calculan en `config.get_zone_centers()`:

| Zona            | Posición aproximada                       |
|-----------------|-------------------------------------------|
| `top_left`      | esquina superior izquierda                |
| `top_right`     | esquina superior derecha                  |
| `bottom_left`   | esquina inferior izquierda                |
| `bottom_right`  | esquina inferior derecha                  |

Cada zona es un **círculo** de radio `ZONE_RADIUS` centrado a
`ZONE_MARGIN` del borde de la ventana.

Detección de pulsación (`game.Game._corner_under_hand`):

1. Tomar la posición `(hx, hy)` de la mano.
2. Para cada zona, calcular `(hx - cx)² + (hy - cy)²`.
3. Si esa distancia² ≤ `ZONE_RADIUS²`, la mano está dentro de esa zona.

Cuando el jugador entra en una zona, se intenta acertar la **nota más
cercana en tiempo** de esa esquina, siempre que esté dentro de la
ventana de acierto. Hay un **cooldown** por zona para evitar que un
solo gesto cuente como múltiples pulsaciones.

---

## Cómo funciona la sincronización con BPM 90

Constantes clave (en `config.py`):

```python
BPM = 90
SECONDS_PER_BEAT = 60 / BPM      # 0.6667 s por beat
SONG_OFFSET = 0.0
```

Cada evento de la beatmap es un dict:

```python
{"beat": 16,    "corner": "top_left"}
{"beat": 16.5,  "corner": "bottom_right"}
{"beat": 16.25, "corner": "top_right"}    # solo en Difícil
```

La conversión a tiempo real se hace en `game.Note.__init__`:

```python
event_time = beat * SECONDS_PER_BEAT + SONG_OFFSET
```

El reloj de la canción se mide con `time.perf_counter()` desde que se
llama a `pygame.mixer.music.play()`. Para ver venir cada nota, se usa
`NOTE_LEAD_TIME` (1 segundo por defecto): un anillo se contrae sobre la
zona durante ese tiempo y, al llegar al beat exacto, la zona destella
durante la ventana de acierto.

### Ajuste fino (`SONG_OFFSET`)

- Si las flechas aparecen **tarde** respecto a la música → **bajar**
  `SONG_OFFSET` (por ejemplo a `-0.1`).
- Si aparecen **demasiado pronto** → **subir** `SONG_OFFSET` (por
  ejemplo a `+0.1`).

Solo edita ese valor en `config.py` y vuelve a ejecutar el juego.

---

## Cómo modificar la beatmap

Las beatmaps viven en `beatmaps.py`, una lista por dificultad:

- `BEATMAP_FACIL`
- `BEATMAP_NORMAL`
- `BEATMAP_DIFICIL`

Para añadir una nota basta con incluir un dict nuevo en la lista
correspondiente:

```python
{"beat": 24.5, "corner": "bottom_left"}
```

Reglas:

- `beat` puede ser entero o decimal. Para Difícil se permiten cuartos
  de beat (`24.25`, `24.75`).
- `corner` debe ser una de: `"top_left"`, `"top_right"`,
  `"bottom_left"`, `"bottom_right"` (sin alias).

No hace falta ordenar la lista: `Game` la ordena automáticamente por
tiempo al cargarla.

---

## Explicación de las dificultades

| Dificultad | Densidad de notas        | Ventana de acierto | Penalización por fallo | Cooldown |
|------------|--------------------------|--------------------|------------------------|----------|
| **Fácil**  | 1 nota cada 1–2 beats    | 0.55 s             | -25                    | 0.30 s   |
| **Normal** | 1 nota por beat + medios | 0.38 s             | -50                    | 0.25 s   |
| **Difícil**| Medios y algunos cuartos | 0.25 s             | -75                    | 0.18 s   |

Notas adicionales:

- **Fácil**: muchos espacios para reaccionar, patrones predecibles
  alrededor de las 4 esquinas en círculo.
- **Normal**: empieza a alternar lados izquierdo/derecho y mete
  dobletes en medios beats.
- **Difícil**: ráfagas de medios beats, cuartos de beat puntuales y
  patrones en cruz que obligan a moverse más rápido por la pantalla.

---

## Sistema de puntuación

En `game.py`:

- **Acierto**: `+100` puntos base, más `combo * 5` de bonus.
- **Fallo**: pierde puntos según la dificultad (`-25` / `-50` / `-75`).
- La puntuación nunca baja de `0`.
- Se mantiene el **combo actual** y el **combo máximo** alcanzado.
- La **precisión** se calcula como:

```
precision = aciertos / notas_jugadas * 100
```

Donde `notas_jugadas = aciertos + fallos`.

---

## Limitaciones conocidas

- La detección depende de la calidad de la webcam y de la iluminación.
  Con poca luz, MediaPipe puede perder la mano de vez en cuando.
- Solo se detecta **una mano**. Para Difícil podrías querer dos manos,
  pero se quería mantener el alcance del proyecto contenido.
- La beatmap es **manual** y solo cubre los primeros ~60–90 segundos de
  la canción. Los segundos restantes pasan sin notas.
- La sincronización depende de `pygame.mixer.music`, cuya latencia varía
  ligeramente entre sistemas operativos. Si notas un desfase constante,
  ajústalo con `SONG_OFFSET`.
- En equipos sin GPU dedicada y con resolución alta de cámara, el FPS
  puede bajar. Si pasa, baja `CAMERA_WIDTH` y `CAMERA_HEIGHT` en
  `config.py`.

---

## Posibles mejoras futuras

- **Soporte de dos manos**: usar las dos manos para cubrir esquinas
  diagonales en Difícil.
- **Detección de gestos** (puño cerrado / mano abierta) para diferenciar
  tipos de notas.
- **Editor de beatmap** simple, que permita marcar beats con la barra
  espaciadora mientras suena la canción.
- **Animaciones de partículas** cuando se rompe un combo grande.
- **Guardar puntuaciones** en un archivo JSON para una tabla de records.
- **Calibración inicial** (mover la mano a cada esquina al inicio para
  ajustar zonas según el campo de visión real de la cámara).
- **Detección automática del BPM** (por ejemplo con `librosa`) para
  generalizar el juego a otras canciones.

---

## Estructura del proyecto

```
rhythm_cv_game/
├── main.py            # Punto de entrada y máquina de estados (menú/partida/resultados)
├── game.py            # Lógica de partida: notas, scoring, render
├── hand_tracker.py    # Webcam + MediaPipe Hands
├── beatmaps.py        # Beatmaps manuales para Fácil, Normal y Difícil
├── config.py          # Constantes globales (BPM, colores, zonas, dificultades)
├── assets/
│   └── song.mp3       # Warriyo - Mortals (renombrar al copiar)
└── README.md
```

---

## Créditos

- Música: **Warriyo - Mortals (feat. Laura Brehm)**, publicado por
  *NoCopyrightSounds (NCS)*. Música libre de copyright para usos como
  este proyecto académico.
- Detección de manos: **Google MediaPipe**.
- Visión por computadora y vídeo: **OpenCV**.
- Gráficos y audio: **Pygame**.
