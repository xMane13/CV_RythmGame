"""
hand_tracker.py
---------------
Encapsula la captura de webcam (OpenCV) y la detección de la mano
(MediaPipe Tasks - HandLandmarker, la API nueva de MediaPipe 0.10+).

Uso típico:
    tracker = HandTracker()
    frame, hand_pos = tracker.read()    # devuelve frame BGR y (x, y) o None
    tracker.release()

`hand_pos` está en coordenadas de la VENTANA del juego (no de la cámara),
para que `game.py` pueda compararlo directamente con las zonas de las esquinas.

Notas sobre MediaPipe:
- Desde MediaPipe 0.10+ la API clásica `mp.solutions.hands` puede no estar
  disponible. Aquí usamos `mediapipe.tasks.vision.HandLandmarker`, que es
  la API oficial actual.
- El modelo `hand_landmarker.task` se descarga la primera vez a
  `assets/hand_landmarker.task` y se reutiliza en ejecuciones posteriores.
"""

import os
import time
import urllib.request

import cv2

try:
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision as mp_vision
except ImportError as e:
    raise ImportError(
        "MediaPipe no esta instalado correctamente. Instala las dependencias con:\n"
        "    pip install --upgrade mediapipe\n"
    ) from e

from config import (
    BASE_DIR,
    CAMERA_WIDTH,
    CAMERA_HEIGHT,
    WINDOW_WIDTH,
    WINDOW_HEIGHT,
    HAND_DETECTION_CONFIDENCE,
    HAND_TRACKING_CONFIDENCE,
    HAND_LANDMARK_INDEX,
    MAX_HANDS,
)


# URL oficial del modelo HandLandmarker.
# Doc: https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"
)
MODEL_PATH = os.path.join(BASE_DIR, "assets", "hand_landmarker.task")


# Conexiones entre landmarks de la mano (21 puntos).
# Se usan solo para dibujar el "esqueleto" sobre el frame.
HAND_CONNECTIONS = [
    # Pulgar
    (0, 1), (1, 2), (2, 3), (3, 4),
    # Indice
    (0, 5), (5, 6), (6, 7), (7, 8),
    # Medio
    (5, 9), (9, 10), (10, 11), (11, 12),
    # Anular
    (9, 13), (13, 14), (14, 15), (15, 16),
    # Meñique
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
]


def _ensure_model_file():
    """
    Asegura que `MODEL_PATH` existe. Si no, lo descarga desde Google.
    Devuelve la ruta al archivo del modelo.
    """
    if os.path.isfile(MODEL_PATH) and os.path.getsize(MODEL_PATH) > 0:
        return MODEL_PATH

    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    print(f"[hand_tracker] Descargando modelo de MediaPipe a:\n  {MODEL_PATH}")
    print(f"[hand_tracker] (esto solo ocurre la primera vez, ~5-10 MB)")
    try:
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    except Exception as e:
        raise RuntimeError(
            "No se pudo descargar el modelo HandLandmarker.\n"
            f"URL: {MODEL_URL}\n"
            f"Detalle: {e}\n"
            "Soluciones:\n"
            "  1) Verifica tu conexion a internet.\n"
            "  2) Descarga el archivo manualmente y guardalo como:\n"
            f"     {MODEL_PATH}"
        ) from e

    return MODEL_PATH


class HandTracker:
    """
    Lee frames de la webcam y detecta la posición del dedo índice.

    Métodos públicos:
        read()    -> (frame_bgr, hand_pos_o_None)
        release() -> libera webcam y MediaPipe.
    """

    def __init__(self, camera_index=0):
        # ----- Webcam -----
        self.cap = cv2.VideoCapture(camera_index)
        if not self.cap.isOpened():
            raise RuntimeError(
                "No se pudo abrir la webcam. Verifica que esta conectada y "
                "que ningun otro programa la este usando."
            )
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)

        # ----- MediaPipe Tasks: HandLandmarker -----
        model_path = _ensure_model_file()

        base_options = mp_python.BaseOptions(model_asset_path=model_path)
        options = mp_vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=mp_vision.RunningMode.VIDEO,   # video con timestamps
            num_hands=MAX_HANDS,
            min_hand_detection_confidence=HAND_DETECTION_CONFIDENCE,
            min_hand_presence_confidence=HAND_DETECTION_CONFIDENCE,
            min_tracking_confidence=HAND_TRACKING_CONFIDENCE,
        )
        self.landmarker = mp_vision.HandLandmarker.create_from_options(options)

        # MediaPipe Tasks en modo VIDEO requiere un timestamp en ms
        # MONOTÓNICAMENTE creciente por cada llamada a detect_for_video.
        self._t0 = time.perf_counter()
        self._last_ts_ms = -1

    # ------------------------------------------------------------------
    def read(self):
        """
        Captura un frame y detecta la posición de TODAS las manos
        visibles (hasta MAX_HANDS).

        Devuelve:
            frame_bgr  : np.ndarray con el frame BGR (volteado tipo espejo).
                         None si la cámara falló al leer.
            hand_list  : lista de tuplas (x, y) en COORDENADAS DE LA VENTANA
                         del juego, una por cada mano detectada.
                         Lista vacia [] si no se detecta ninguna.
        """
        ok, frame = self.cap.read()
        if not ok or frame is None:
            return None, []

        # Voltear horizontalmente (efecto espejo).
        frame = cv2.flip(frame, 1)

        # MediaPipe espera RGB.
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # Objeto Image que pide la API nueva.
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        # Timestamp en ms (entero, monótono creciente).
        ts_ms = int((time.perf_counter() - self._t0) * 1000)
        if ts_ms <= self._last_ts_ms:
            ts_ms = self._last_ts_ms + 1
        self._last_ts_ms = ts_ms

        result = self.landmarker.detect_for_video(mp_image, ts_ms)

        hand_list = []
        if result.hand_landmarks:
            cam_h, cam_w = frame.shape[:2]

            # result.hand_landmarks es una lista (una entrada por mano).
            for landmarks in result.hand_landmarks:
                # Dibujar esqueleto sobre el frame para ayuda visual.
                points = [(int(lm.x * cam_w), int(lm.y * cam_h)) for lm in landmarks]

                # Conexiones (líneas verdes).
                for a, b in HAND_CONNECTIONS:
                    if a < len(points) and b < len(points):
                        cv2.line(frame, points[a], points[b], (0, 200, 0), 2)
                # Puntos (círculos rojos).
                for (px, py) in points:
                    cv2.circle(frame, (px, py), 4, (0, 0, 255), -1)

                # Punta del dedo índice (landmark 8) como cursor.
                lm = landmarks[HAND_LANDMARK_INDEX]
                cam_x = int(lm.x * cam_w)
                cam_y = int(lm.y * cam_h)
                cv2.circle(frame, (cam_x, cam_y), 14, (0, 255, 255), 3)

                # Coordenadas en la ventana del juego.
                game_x = int(lm.x * WINDOW_WIDTH)
                game_y = int(lm.y * WINDOW_HEIGHT)
                hand_list.append((game_x, game_y))

        return frame, hand_list

    # ------------------------------------------------------------------
    def release(self):
        """Libera la webcam y los recursos de MediaPipe."""
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        if self.landmarker is not None:
            try:
                self.landmarker.close()
            except Exception:
                pass
            self.landmarker = None
