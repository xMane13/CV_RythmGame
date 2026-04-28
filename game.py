"""
game.py
-------
Lógica principal del juego de ritmo.

Contiene la clase Game, que se encarga de:
- Cargar la beatmap segun la dificultad.
- Reproducir la cancion.
- Detectar aciertos y fallos comparando la posicion de la mano con las
  zonas de las 4 esquinas.
- Llevar puntuacion, combo, aciertos, fallos y precision.
- Dibujar el HUD, las zonas, las notas activas y el feedback visual.
- Mostrar el frame de la webcam de fondo (estilo "ventana de espejo").

El bucle principal vive en `main.py`. Aqui solo se actualiza un frame
del juego por llamada a Game.update_and_draw(...).
"""

import math
import time

import cv2
import numpy as np
import pygame

from config import (
    SONG_PATH,
    SECONDS_PER_BEAT,
    SONG_OFFSET,
    NOTE_LEAD_TIME,
    WINDOW_WIDTH,
    WINDOW_HEIGHT,
    COLOR_BG,
    COLOR_WHITE,
    COLOR_GRAY,
    COLOR_YELLOW,
    COLOR_GREEN,
    COLOR_RED,
    COLOR_ORANGE,
    CORNER_COLORS,
    CORNERS,
    ZONE_RADIUS,
    DIFFICULTIES,
    HIT_POINTS,
    COMBO_BONUS_PER_HIT,
    HEALTH_MAX,
    HEALTH_MIN,
    get_zone_centers,
)
from beatmaps import get_beatmap


class Note:
    """
    Representa una nota individual de la beatmap.

    Atributos:
        beat       : numero de beat (puede ser decimal).
        corner     : "top_left" | "top_right" | "bottom_left" | "bottom_right".
        time_s     : tiempo absoluto en segundos en el que se "cumple" el beat.
        hit        : True si el jugador la acertó.
        missed     : True si ya pasó la ventana de acierto sin hit.
        feedback_t : timestamp (en segundos del juego) en el que se resolvio,
                     se usa para animaciones tipo "pop" tras hit/miss.
    """

    __slots__ = ("beat", "corner", "time_s", "hit", "missed", "feedback_t")

    def __init__(self, beat, corner):
        self.beat = beat
        self.corner = corner
        self.time_s = beat * SECONDS_PER_BEAT + SONG_OFFSET
        self.hit = False
        self.missed = False
        self.feedback_t = None

    @property
    def resolved(self):
        """True si la nota ya fue acertada o fallada."""
        return self.hit or self.missed


class Game:
    """
    Estado y lógica de una partida.

    Uso:
        game = Game(screen, fonts, difficulty)
        game.start()                                # arranca la canción
        while game.running:
            game.update_and_draw(cam_frame, hand_pos, dt)
        results = game.get_results()
    """

    # ----- Estados internos del flujo de juego -----
    STATE_PLAYING  = "playing"
    STATE_FINISHED = "finished"

    def __init__(self, screen, fonts, difficulty):
        self.screen = screen
        self.fonts = fonts
        self.difficulty = difficulty

        # Parametros de dificultad (ventana de acierto, penalizacion, cooldown,
        # vida ganada/perdida).
        self.diff_cfg = DIFFICULTIES[difficulty]
        self.hit_window = self.diff_cfg["hit_window"]
        self.miss_penalty = self.diff_cfg["miss_penalty"]
        self.cooldown = self.diff_cfg["cooldown"]
        self.health_gain = self.diff_cfg["health_gain"]
        self.health_loss = self.diff_cfg["health_loss"]

        # Cargar beatmap y convertir a objetos Note.
        raw_events = get_beatmap(difficulty)
        self.notes = [Note(e["beat"], e["corner"]) for e in raw_events]
        self.notes.sort(key=lambda n: n.time_s)
        self.total_notes = len(self.notes)

        # Centros de las 4 zonas en pantalla.
        self.zone_centers = get_zone_centers()

        # ----- Estado de partida -----
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.hits = 0
        self.misses = 0
        self.notes_played = 0   # aciertos + fallos definitivos

        # Vida: empieza llena, sube con aciertos y baja con fallos.
        # Si llega a 0 -> game over inmediato.
        self.health = float(HEALTH_MAX)
        self.game_over = False

        # Cooldown por (esquina, indice_de_mano): evita que un solo gesto
        # cuente como muchos hits, pero permite que la otra mano golpee
        # la misma esquina sin esperar.
        # Clave: (corner_name, hand_idx) -> timestamp del proximo permiso.
        self.last_press_time = {}

        # Lista de posiciones de manos (en coords de ventana).
        # Vacia si no se detecta ninguna mano.
        self.hand_positions = []

        # Tiempo absoluto de la canción (s) que llevamos reproducidos.
        self.song_time = 0.0
        self._start_perf = None       # time.perf_counter() al arrancar

        # Mensajes flotantes ("HIT!", "MISS", "+150").
        self.floating_msgs = []  # lista de dicts: {text, color, x, y, t_end}

        # Para no marcar como miss una nota cuyo tiempo ya pasó porque la
        # canción aún no había arrancado (durante NOTE_LEAD_TIME).
        self.state = self.STATE_PLAYING

        # Duración de la canción una vez cargada (en segundos).
        self.song_length = None

        # Cargar la canción en pygame.mixer.
        self._load_song()

    # ------------------------------------------------------------------
    # CARGA Y CONTROL DE LA CANCIÓN
    # ------------------------------------------------------------------
    def _load_song(self):
        """Carga el MP3 con pygame.mixer.music. Lanza error claro si falla."""
        try:
            pygame.mixer.music.load(SONG_PATH)
        except pygame.error as e:
            raise RuntimeError(
                f"No se pudo cargar la cancion en '{SONG_PATH}'.\n"
                f"Verifica que el archivo existe y que es un MP3 valido.\n"
                f"Detalle: {e}"
            )

        # Para saber cuando termina la canción de forma robusta, usamos
        # pygame.mixer.Sound solo para medir su longitud.
        try:
            sound = pygame.mixer.Sound(SONG_PATH)
            self.song_length = sound.get_length()
        except pygame.error:
            # Si falla, dejamos None y nos basaremos solo en la beatmap.
            self.song_length = None

    def start(self):
        """Inicia la reproduccion y el reloj del juego."""
        pygame.mixer.music.play()
        self._start_perf = time.perf_counter()
        self.state = self.STATE_PLAYING

    @property
    def running(self):
        return self.state == self.STATE_PLAYING

    # ------------------------------------------------------------------
    # LÓGICA DE NOTAS
    # ------------------------------------------------------------------
    def _check_hits(self):
        """
        Para cada mano detectada, comprueba si esta dentro de alguna
        zona y, en caso afirmativo, intenta acertar la nota mas cercana
        de esa esquina dentro de la ventana de acierto.

        Si el jugador esta usando dos manos, las dos pueden marcar hits
        de forma independiente en el mismo frame (en zonas distintas, o
        incluso en la misma zona si hay dos notas casi simultaneas).
        """
        if not self.hand_positions:
            return

        now = self.song_time

        for hand_idx, hand_pos in enumerate(self.hand_positions):
            corner = self._corner_under_hand(hand_pos)
            if corner is None:
                continue

            # Cooldown por (zona, mano). La otra mano puede seguir
            # golpeando la misma zona sin esperar.
            key = (corner, hand_idx)
            if now - self.last_press_time.get(key, -999.0) < self.cooldown:
                continue

            # Buscar la nota MÁS CERCANA en tiempo de esa esquina, no
            # resuelta, dentro de la ventana de acierto.
            best_note = None
            best_dt = self.hit_window + 1.0
            for note in self.notes:
                if note.resolved or note.corner != corner:
                    continue
                dt = abs(note.time_s - now)
                if dt > self.hit_window:
                    if note.time_s - now > self.hit_window:
                        break
                    continue
                if dt < best_dt:
                    best_dt = dt
                    best_note = note

            if best_note is not None:
                # ¡Acierto!
                best_note.hit = True
                best_note.feedback_t = now
                self.hits += 1
                self.notes_played += 1
                self.combo += 1
                self.max_combo = max(self.max_combo, self.combo)

                gained = HIT_POINTS + self.combo * COMBO_BONUS_PER_HIT
                self.score += gained

                # Recuperar vida (con tope en HEALTH_MAX).
                self.health = min(HEALTH_MAX, self.health + self.health_gain)

                self.last_press_time[key] = now
                self._spawn_floating_msg(
                    f"+{gained}", COLOR_GREEN, self.zone_centers[corner]
                )

    def _corner_under_hand(self, hand_pos):
        """
        Devuelve el nombre de la zona en la que está la mano dada, o None.
        Usa distancia euclidiana al centro <= ZONE_RADIUS.
        """
        hx, hy = hand_pos
        for name, (cx, cy) in self.zone_centers.items():
            dx = hx - cx
            dy = hy - cy
            if dx * dx + dy * dy <= ZONE_RADIUS * ZONE_RADIUS:
                return name
        return None

    def _check_misses(self):
        """
        Marca como 'missed' las notas cuyo tiempo de acierto ya pasó
        sin que el jugador las tocara.
        """
        now = self.song_time
        for note in self.notes:
            if note.resolved:
                continue
            # Si el tiempo de la nota + ventana ya quedó atrás, es miss.
            if now - note.time_s > self.hit_window:
                note.missed = True
                note.feedback_t = now
                self.misses += 1
                self.notes_played += 1
                self.combo = 0
                self.score = max(0, self.score - self.miss_penalty)

                # Perder vida (con tope inferior en HEALTH_MIN).
                self.health = max(HEALTH_MIN, self.health - self.health_loss)

                self._spawn_floating_msg(
                    "MISS", COLOR_RED, self.zone_centers[note.corner]
                )

    # ------------------------------------------------------------------
    # MENSAJES FLOTANTES
    # ------------------------------------------------------------------
    def _spawn_floating_msg(self, text, color, pos):
        """Crea un mensaje que sube y se desvanece sobre la zona."""
        x, y = pos
        self.floating_msgs.append({
            "text":  text,
            "color": color,
            "x":     x,
            "y":     y,
            "t_end": self.song_time + 0.7,   # dura 0.7 s
            "t_start": self.song_time,
        })

    def _update_floating_msgs(self):
        self.floating_msgs = [
            m for m in self.floating_msgs if m["t_end"] > self.song_time
        ]

    # ------------------------------------------------------------------
    # ACTUALIZACIÓN PRINCIPAL POR FRAME
    # ------------------------------------------------------------------
    def update_and_draw(self, cam_frame, hand_positions, dt):
        """
        Actualiza el estado del juego y dibuja un frame.

        Parametros:
            cam_frame      : np.ndarray BGR de la webcam (puede ser None).
            hand_positions : lista de (x, y) en coords de ventana.
                             Lista vacia si no se detecto ninguna mano.
            dt             : segundos transcurridos desde el ultimo frame.
        """
        # 1) Actualizar reloj de canción.
        self.song_time = time.perf_counter() - self._start_perf

        # 2) Guardar posiciones de manos para esta iteracion.
        # Aceptar tambien None o tupla (compatibilidad si alguien pasa
        # algo distinto a una lista).
        if hand_positions is None:
            self.hand_positions = []
        elif isinstance(hand_positions, tuple) and len(hand_positions) == 2 \
                and not isinstance(hand_positions[0], (tuple, list)):
            # Se paso una sola posicion (x, y) en vez de lista.
            self.hand_positions = [hand_positions]
        else:
            self.hand_positions = list(hand_positions)

        # 3) Resolver hits y misses (solo si la canción ya pasó el lead time
        #    para que no haya misses en negativo al comienzo).
        if self.song_time >= 0:
            self._check_hits()
            self._check_misses()

        # 4) Mensajes flotantes.
        self._update_floating_msgs()

        # 5) Dibujar todo.
        self._draw_camera_background(cam_frame)
        self._draw_zones()
        self._draw_active_notes()
        self._draw_floating_msgs()
        self._draw_hand_cursor()
        self._draw_hud()

        # 6) ¿Se acabó la partida?
        self._check_end_condition()

    # ------------------------------------------------------------------
    # DIBUJO
    # ------------------------------------------------------------------
    def _draw_camera_background(self, cam_frame):
        """Pinta el frame de la webcam, oscurecido, como fondo del juego."""
        self.screen.fill(COLOR_BG)
        if cam_frame is None:
            return

        # Convertir BGR (OpenCV) -> RGB (pygame).
        rgb = cv2.cvtColor(cam_frame, cv2.COLOR_BGR2RGB)
        # Redimensionar al tamaño de la ventana.
        rgb = cv2.resize(rgb, (WINDOW_WIDTH, WINDOW_HEIGHT))
        # Oscurecer un poco para que el HUD se lea bien.
        rgb = (rgb * 0.55).astype(np.uint8)
        # pygame surface a partir de array (ojo: necesita transpose).
        surf = pygame.image.frombuffer(rgb.tobytes(), (WINDOW_WIDTH, WINDOW_HEIGHT), "RGB")
        self.screen.blit(surf, (0, 0))

    def _draw_zones(self):
        """Dibuja las 4 zonas circulares de las esquinas."""
        for name, (cx, cy) in self.zone_centers.items():
            color = CORNER_COLORS[name]
            # Anillo exterior tenue
            pygame.draw.circle(self.screen, color, (cx, cy), ZONE_RADIUS, width=4)
            # Relleno muy translucido (simulado con un círculo más pequeño)
            inner = pygame.Surface((ZONE_RADIUS * 2, ZONE_RADIUS * 2), pygame.SRCALPHA)
            pygame.draw.circle(inner, (*color, 35), (ZONE_RADIUS, ZONE_RADIUS), ZONE_RADIUS)
            self.screen.blit(inner, (cx - ZONE_RADIUS, cy - ZONE_RADIUS))

            # Etiqueta de la zona.
            label = self.fonts["small"].render(name, True, COLOR_WHITE)
            rect = label.get_rect(center=(cx, cy + ZONE_RADIUS + 22))
            self.screen.blit(label, rect)

    def _draw_active_notes(self):
        """
        Dibuja las notas que estan a punto de "cumplir" su beat:
        un anillo que se cierra hacia la zona conforme se acerca el
        tiempo perfecto. Cuando la nota esta dentro de la ventana de
        acierto, la zona destella.
        """
        now = self.song_time
        for note in self.notes:
            if note.resolved:
                # Animación corta de feedback.
                if note.feedback_t is not None:
                    age = now - note.feedback_t
                    if 0 <= age <= 0.3:
                        cx, cy = self.zone_centers[note.corner]
                        radius = int(ZONE_RADIUS + age * 250)
                        alpha = max(0, int(200 * (1 - age / 0.3)))
                        col = COLOR_GREEN if note.hit else COLOR_RED
                        s = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
                        pygame.draw.circle(s, (*col, alpha), (radius, radius), radius, width=6)
                        self.screen.blit(s, (cx - radius, cy - radius))
                continue

            # ¿Está la nota dentro de la ventana de "preview"?
            time_until = note.time_s - now
            if time_until > NOTE_LEAD_TIME:
                continue   # todavia muy lejos en el tiempo
            if time_until < -self.hit_window:
                continue   # ya esta marcada o por marcarse como miss

            cx, cy = self.zone_centers[note.corner]
            color = CORNER_COLORS[note.corner]

            # Anillo que se contrae conforme nos acercamos al beat.
            # Cuando time_until = NOTE_LEAD_TIME -> anillo grande
            # Cuando time_until = 0              -> anillo del tamaño de la zona
            if time_until > 0:
                frac = time_until / NOTE_LEAD_TIME       # 1 -> 0
                ring_radius = int(ZONE_RADIUS + frac * 180)
            else:
                # Estamos dentro de la ventana de acierto: la zona destella.
                ring_radius = ZONE_RADIUS
                # Pulso luminoso
                pulse = (math.sin(now * 18) + 1) * 0.5
                glow = pygame.Surface((ZONE_RADIUS * 3, ZONE_RADIUS * 3), pygame.SRCALPHA)
                alpha = int(100 + 80 * pulse)
                pygame.draw.circle(
                    glow, (*color, alpha),
                    (ZONE_RADIUS * 3 // 2, ZONE_RADIUS * 3 // 2),
                    ZONE_RADIUS + 30,
                )
                self.screen.blit(
                    glow,
                    (cx - ZONE_RADIUS * 3 // 2, cy - ZONE_RADIUS * 3 // 2),
                )

            pygame.draw.circle(
                self.screen, color, (cx, cy), ring_radius, width=6
            )

    def _draw_hand_cursor(self):
        """Dibuja un punto donde está cada mano detectada."""
        # Colores distintos por mano para que el jugador las distinga.
        cursor_colors = [COLOR_YELLOW, (255, 120, 200)]   # mano 1, mano 2

        for i, pos in enumerate(self.hand_positions):
            x, y = pos
            color = cursor_colors[i % len(cursor_colors)]
            pygame.draw.circle(self.screen, color, (x, y), 18)
            pygame.draw.circle(self.screen, COLOR_WHITE, (x, y), 18, width=3)
            # Numerito de mano para feedback visual.
            label = self.fonts["tiny"].render(str(i + 1), True, COLOR_BG) \
                if "tiny" in self.fonts else None
            if label is not None:
                rect = label.get_rect(center=(x, y))
                self.screen.blit(label, rect)

    def _draw_floating_msgs(self):
        """Dibuja los mensajes flotantes que suben y se desvanecen."""
        for m in self.floating_msgs:
            t_norm = (self.song_time - m["t_start"]) / 0.7
            t_norm = max(0.0, min(1.0, t_norm))
            offset_y = int(t_norm * -50)
            alpha = int(255 * (1 - t_norm))

            text = self.fonts["medium"].render(m["text"], True, m["color"])
            text.set_alpha(alpha)
            rect = text.get_rect(center=(m["x"], m["y"] + offset_y))
            self.screen.blit(text, rect)

    def _draw_hud(self):
        """Dibuja la informacion de partida en pantalla."""
        # Barra superior.
        font_big = self.fonts["medium"]
        font_small = self.fonts["small"]

        # Fondo semi-transparente para el HUD superior.
        hud = pygame.Surface((WINDOW_WIDTH, 50), pygame.SRCALPHA)
        hud.fill((0, 0, 0, 130))
        self.screen.blit(hud, (0, 0))

        score_text  = font_big.render(f"Score: {self.score}", True, COLOR_WHITE)
        combo_text  = font_small.render(f"Combo: {self.combo}", True, COLOR_YELLOW)
        max_text    = font_small.render(f"Max combo: {self.max_combo}", True, COLOR_WHITE)
        diff_text   = font_small.render(f"Dificultad: {self.difficulty}", True, COLOR_WHITE)
        hits_text   = font_small.render(f"Aciertos: {self.hits}", True, COLOR_GREEN)
        misses_text = font_small.render(f"Fallos: {self.misses}", True, COLOR_RED)

        self.screen.blit(score_text, (15, 8))
        self.screen.blit(combo_text, (260, 14))
        self.screen.blit(max_text,   (400, 14))
        self.screen.blit(hits_text,  (570, 14))
        self.screen.blit(misses_text,(700, 14))
        self.screen.blit(diff_text,  (WINDOW_WIDTH - 230, 14))

        # Indicador de tiempo / progreso de canción.
        if self.song_length and self.song_length > 0:
            progress = max(0.0, min(1.0, self.song_time / self.song_length))
            bar_w = 300
            bar_x = WINDOW_WIDTH // 2 - bar_w // 2
            pygame.draw.rect(self.screen, COLOR_GRAY,
                             (bar_x, WINDOW_HEIGHT - 25, bar_w, 8), border_radius=4)
            pygame.draw.rect(self.screen, COLOR_WHITE,
                             (bar_x, WINDOW_HEIGHT - 25, int(bar_w * progress), 8),
                             border_radius=4)

        # Barra de vida (centrada bajo el HUD superior).
        self._draw_health_bar()

    def _draw_health_bar(self):
        """
        Dibuja la barra de vida del jugador.
        - Verde cuando la vida es alta (>= 60%).
        - Amarillo en zona media (30-60%).
        - Rojo cuando es baja (< 30%) y parpadea cuando es critica (< 15%).
        """
        bar_w = 360
        bar_h = 22
        bar_x = WINDOW_WIDTH // 2 - bar_w // 2
        bar_y = 56

        ratio = max(0.0, min(1.0, self.health / HEALTH_MAX))

        # Color segun nivel.
        if ratio >= 0.60:
            fill_color = COLOR_GREEN
        elif ratio >= 0.30:
            fill_color = COLOR_YELLOW
        else:
            fill_color = COLOR_RED

        # Parpadeo cuando esta critica.
        critical = ratio < 0.15
        if critical:
            # Pulso a partir del reloj de cancion.
            blink = (math.sin(self.song_time * 12) + 1) * 0.5
            # Mezcla rojo <-> naranja para efecto.
            r = int(COLOR_RED[0] * blink + COLOR_ORANGE[0] * (1 - blink))
            g = int(COLOR_RED[1] * blink + COLOR_ORANGE[1] * (1 - blink))
            b = int(COLOR_RED[2] * blink + COLOR_ORANGE[2] * (1 - blink))
            fill_color = (r, g, b)

        # Fondo de la barra.
        pygame.draw.rect(self.screen, (40, 40, 50),
                         (bar_x, bar_y, bar_w, bar_h), border_radius=8)
        # Relleno proporcional.
        if ratio > 0:
            pygame.draw.rect(
                self.screen, fill_color,
                (bar_x, bar_y, int(bar_w * ratio), bar_h),
                border_radius=8,
            )
        # Borde.
        pygame.draw.rect(self.screen, COLOR_WHITE,
                         (bar_x, bar_y, bar_w, bar_h),
                         width=2, border_radius=8)

        # Etiqueta "VIDA xx/100" centrada sobre la barra.
        label_text = f"VIDA  {int(self.health)} / {HEALTH_MAX}"
        label = self.fonts["small"].render(label_text, True, COLOR_WHITE)
        rect = label.get_rect(center=(WINDOW_WIDTH // 2, bar_y + bar_h // 2))
        self.screen.blit(label, rect)

    # ------------------------------------------------------------------
    # FIN DE PARTIDA
    # ------------------------------------------------------------------
    def _check_end_condition(self):
        """
        El juego termina cuando:
          - La cancion ha terminado (si conocemos su duracion), O
          - Pygame.mixer.music dejo de sonar (fallback), O
          - La vida del jugador llega a 0 (Game Over inmediato).

        Antes terminabamos tambien cuando se resolvian todas las notas,
        pero eso cortaba la cancion antes de tiempo si la beatmap no
        cubria los ultimos segundos. Ahora se respeta siempre la
        duracion completa de la cancion.
        """
        # 1) Game Over por vida agotada.
        if self.health <= HEALTH_MIN:
            self.game_over = True
            self.state = self.STATE_FINISHED
            try:
                pygame.mixer.music.stop()
            except pygame.error:
                pass
            return

        # 2) Fin de cancion.
        song_done = False
        if self.song_length is not None:
            song_done = self.song_time >= self.song_length
        # Fallback: si el mixer ya no esta sonando y arrancó hace rato.
        if not pygame.mixer.music.get_busy() and self.song_time > 1.0:
            song_done = True

        if song_done:
            self.state = self.STATE_FINISHED
            try:
                pygame.mixer.music.stop()
            except pygame.error:
                pass

    def stop(self):
        """Permite cortar la partida desde fuera (p. ej. tecla ESC)."""
        self.state = self.STATE_FINISHED
        try:
            pygame.mixer.music.stop()
        except pygame.error:
            pass

    # ------------------------------------------------------------------
    # RESULTADOS
    # ------------------------------------------------------------------
    def get_results(self):
        """
        Devuelve un dict con los datos finales de la partida.
        precision = aciertos / total_notas_jugadas * 100  (o 0 si no jugó nada).
        """
        if self.notes_played > 0:
            precision = self.hits / self.notes_played * 100.0
        else:
            precision = 0.0

        return {
            "score":      self.score,
            "hits":       self.hits,
            "misses":     self.misses,
            "max_combo":  self.max_combo,
            "precision":  precision,
            "difficulty": self.difficulty,
            "total":      self.total_notes,
            "health":     int(self.health),
            "game_over":  self.game_over,
        }
