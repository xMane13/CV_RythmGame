"""
config.py
---------
Constantes globales del juego de ritmo.

Aquí están centralizados los valores que se usan en todos los módulos:
- Datos de la canción (BPM fijo en 90, ruta del MP3).
- Tamaño de ventana y de cámara.
- Colores, fuentes y tiempos.
- Definición de las 4 zonas de las esquinas.
- Ventanas de acierto por dificultad.
- Sistema de puntuación.

Modificar este archivo es la forma más rápida de ajustar el juego sin
tocar la lógica principal.
"""

import os

# ---------------------------------------------------------------------------
# RUTAS
# ---------------------------------------------------------------------------
# Carpeta donde está este archivo (rhythm_cv_game/)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Ruta absoluta al MP3. La canción debe estar en assets/song.mp3.
SONG_PATH = os.path.join(BASE_DIR, "assets", "song.mp3")

# Nombre legible de la canción (solo para mostrar en pantalla).
SONG_TITLE = "Warriyo - Mortals (feat. Laura Brehm)"

# ---------------------------------------------------------------------------
# DATOS MUSICALES
# ---------------------------------------------------------------------------
# El BPM es FIJO porque el juego está diseñado solo para esta canción.
BPM = 90

# Duración de un beat en segundos. Con 90 BPM => ~0.6667 s por beat.
SECONDS_PER_BEAT = 60.0 / BPM

# Offset de sincronización (en segundos).
# - Si las flechas aparecen TARDE respecto a la música, BAJAR este valor.
# - Si las flechas aparecen MUY PRONTO respecto a la música, SUBIR este valor.
SONG_OFFSET = 0.0

# Tiempo extra (en segundos) que las notas se muestran ANTES de su beat
# para que el jugador tenga tiempo de ver venir la nota.
NOTE_LEAD_TIME = 1.0

# ---------------------------------------------------------------------------
# VENTANA Y CÁMARA
# ---------------------------------------------------------------------------
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720
FPS = 60

# Resolución a la que se procesan los frames de la webcam.
# Se mantiene la misma proporción que la ventana para no deformar.
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720

# ---------------------------------------------------------------------------
# COLORES (RGB)
# ---------------------------------------------------------------------------
COLOR_BG = (15, 15, 25)
COLOR_WHITE = (240, 240, 240)
COLOR_GRAY = (120, 120, 130)
COLOR_YELLOW = (255, 220, 60)
COLOR_GREEN = (60, 220, 120)
COLOR_RED = (230, 70, 90)
COLOR_BLUE = (80, 160, 255)
COLOR_PURPLE = (180, 100, 240)
COLOR_ORANGE = (255, 150, 60)

# Color por esquina (para diferenciar visualmente las zonas).
CORNER_COLORS = {
    "top_left":     COLOR_BLUE,
    "top_right":    COLOR_PURPLE,
    "bottom_left":  COLOR_GREEN,
    "bottom_right": COLOR_ORANGE,
}

# ---------------------------------------------------------------------------
# ZONAS DE LAS 4 ESQUINAS
# ---------------------------------------------------------------------------
# Las 4 esquinas válidas. Estos nombres se usan en las beatmaps.
CORNERS = ["top_left", "top_right", "bottom_left", "bottom_right"]

# Tamaño del círculo (radio en píxeles) que representa cada zona.
ZONE_RADIUS = 110

# Margen desde el borde de la ventana hasta el centro de cada zona.
ZONE_MARGIN = 140


def get_zone_centers():
    """
    Calcula la posición (x, y) del CENTRO de cada zona en coordenadas
    de la ventana de Pygame. Devuelve un dict {nombre_esquina: (x, y)}.
    """
    return {
        "top_left":     (ZONE_MARGIN, ZONE_MARGIN),
        "top_right":    (WINDOW_WIDTH - ZONE_MARGIN, ZONE_MARGIN),
        "bottom_left":  (ZONE_MARGIN, WINDOW_HEIGHT - ZONE_MARGIN),
        "bottom_right": (WINDOW_WIDTH - ZONE_MARGIN, WINDOW_HEIGHT - ZONE_MARGIN),
    }


# ---------------------------------------------------------------------------
# DIFICULTADES
# ---------------------------------------------------------------------------
# Cada dificultad define:
#   - hit_window:      tiempo (s) de tolerancia antes/después del beat exacto.
#   - miss_penalty:    puntos que se pierden por fallar.
#   - cooldown:        tiempo (s) mínimo entre dos pulsaciones del jugador
#                      en la misma zona, para evitar dobles activaciones.
#   - health_gain:     vida que se recupera por cada acierto.
#   - health_loss:     vida que se pierde por cada fallo.
DIFFICULTIES = {
    "Facil": {
        "hit_window":   0.55,   # 0.50 - 0.60 s aproximadamente
        "miss_penalty": 25,
        "cooldown":     0.30,
        "health_gain":  4,
        "health_loss":  6,
        "label":        "Facil",
    },
    "Normal": {
        "hit_window":   0.38,   # 0.35 - 0.40 s aproximadamente
        "miss_penalty": 50,
        "cooldown":     0.25,
        "health_gain":  3,
        "health_loss":  10,
        "label":        "Normal",
    },
    "Dificil": {
        "hit_window":   0.25,   # 0.20 - 0.30 s aproximadamente
        "miss_penalty": 75,
        "cooldown":     0.18,
        "health_gain":  2,
        "health_loss":  14,
        "label":        "Dificil",
    },
}

# Lista ordenada para mostrar en el menú.
DIFFICULTY_ORDER = ["Facil", "Normal", "Dificil"]

# ---------------------------------------------------------------------------
# PUNTUACIÓN
# ---------------------------------------------------------------------------
HIT_POINTS = 100        # Puntos base por acierto.
COMBO_BONUS_PER_HIT = 5 # Multiplicador: combo * 5 puntos extra por acierto.

# ---------------------------------------------------------------------------
# VIDA
# ---------------------------------------------------------------------------
HEALTH_MAX = 100        # Vida maxima (y vida inicial).
HEALTH_MIN = 0          # Si llega a 0 -> Game Over.
# Las cantidades exactas de gain/loss estan en DIFFICULTIES.

# ---------------------------------------------------------------------------
# DETECCIÓN DE MANO
# ---------------------------------------------------------------------------
# Confianza mínima para que MediaPipe considere válida la detección.
HAND_DETECTION_CONFIDENCE = 0.6
HAND_TRACKING_CONFIDENCE = 0.5

# Numero maximo de manos a detectar simultaneamente.
# Con 2 manos el jugador puede cubrir esquinas opuestas a la vez,
# muy util en Dificil cuando aparecen secuencias rapidas en cuartos de beat.
MAX_HANDS = 2

# Punto que se usa como "cursor" del jugador.
# 8 = punta del dedo índice (estándar de MediaPipe Hands).
HAND_LANDMARK_INDEX = 8
