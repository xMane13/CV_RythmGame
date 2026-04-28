"""
main.py
-------
Punto de entrada del juego de ritmo basado en Computer Vision.

Maneja los tres "estados" globales de la aplicacion:
    1. MENU       -> pantalla inicial, eleccion de dificultad.
    2. PLAYING    -> partida en curso (delegada a game.Game).
    3. RESULTS    -> pantalla final con puntuacion y opciones.

Tambien inicializa Pygame, abre la webcam (HandTracker) y se asegura
de liberar recursos al salir.

Controles globales:
    Menu:
        FLECHAS / 1 2 3   -> elegir dificultad
        ENTER / ESPACIO   -> iniciar partida
        Q / ESC           -> salir
    Partida:
        ESC               -> abandonar y volver al menu
    Resultados:
        R                 -> reiniciar con la misma dificultad
        M                 -> volver al menu
        Q / ESC           -> salir
"""

import sys
import time
import traceback

import pygame

from config import (
    WINDOW_WIDTH,
    WINDOW_HEIGHT,
    FPS,
    COLOR_BG,
    COLOR_WHITE,
    COLOR_GRAY,
    COLOR_YELLOW,
    COLOR_GREEN,
    COLOR_RED,
    COLOR_BLUE,
    SONG_PATH,
    SONG_TITLE,
    BPM,
    DIFFICULTY_ORDER,
)
from game import Game
from hand_tracker import HandTracker

# Estados globales de la aplicación
STATE_MENU    = "menu"
STATE_PLAYING = "playing"
STATE_RESULTS = "results"


def init_pygame():
    """Inicializa pygame y crea la ventana principal y las fuentes."""
    pygame.init()
    # mixer.pre_init mejora la latencia del audio.
    try:
        pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=512)
    except pygame.error:
        pass
    pygame.mixer.init()

    screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
    pygame.display.set_caption("CV Rhythm Game - Warriyo: Mortals")

    fonts = {
        "title":  pygame.font.SysFont("arial", 64, bold=True),
        "large":  pygame.font.SysFont("arial", 44, bold=True),
        "medium": pygame.font.SysFont("arial", 30, bold=True),
        "small":  pygame.font.SysFont("arial", 22),
        "tiny":   pygame.font.SysFont("arial", 18),
    }

    return screen, fonts


def draw_text_centered(screen, font, text, color, y, x=None):
    """Renderiza texto centrado horizontalmente (o en x si se da)."""
    surf = font.render(text, True, color)
    if x is None:
        x = WINDOW_WIDTH // 2
    rect = surf.get_rect(center=(x, y))
    screen.blit(surf, rect)
    return rect


# ---------------------------------------------------------------------------
# MENU
# ---------------------------------------------------------------------------
def draw_menu(screen, fonts, selected_idx):
    """Dibuja la pantalla inicial."""
    screen.fill(COLOR_BG)

    # Título
    draw_text_centered(screen, fonts["title"],
                       "CV RHYTHM GAME", COLOR_YELLOW, 90)
    draw_text_centered(screen, fonts["medium"],
                       SONG_TITLE, COLOR_WHITE, 155)
    draw_text_centered(screen, fonts["small"],
                       f"BPM fijo: {BPM}  |  Genero: Future Trap (NCS)",
                       COLOR_GRAY, 195)

    # Instrucciones
    instructions = [
        "Mueve una o dos manos frente a la webcam.",
        "Toca con cualquiera de tus manos la esquina iluminada en el momento correcto.",
        "Usar las dos manos te ayuda en Dificil cuando aparecen notas casi simultaneas.",
    ]
    y = 250
    for line in instructions:
        draw_text_centered(screen, fonts["small"], line, COLOR_WHITE, y)
        y += 30

    # Selector de dificultad
    draw_text_centered(screen, fonts["medium"],
                       "Selecciona dificultad:", COLOR_WHITE, 380)

    diff_y = 430
    spacing = 220
    base_x = WINDOW_WIDTH // 2 - spacing
    for i, name in enumerate(DIFFICULTY_ORDER):
        x = base_x + i * spacing
        is_sel = (i == selected_idx)
        color = COLOR_YELLOW if is_sel else COLOR_WHITE
        # Caja
        rect = pygame.Rect(x - 90, diff_y - 35, 180, 70)
        pygame.draw.rect(screen, color, rect, width=3, border_radius=10)
        if is_sel:
            inner = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            inner.fill((255, 220, 60, 40))
            screen.blit(inner, rect.topleft)
        draw_text_centered(screen, fonts["medium"], name, color, diff_y, x=x)

    # Pistas de teclado
    draw_text_centered(screen, fonts["small"],
                       "<- ->  o  1 / 2 / 3   para cambiar dificultad",
                       COLOR_GRAY, 540)
    draw_text_centered(screen, fonts["small"],
                       "ENTER / ESPACIO: iniciar     Q / ESC: salir",
                       COLOR_GRAY, 575)

    # Pie
    draw_text_centered(screen, fonts["tiny"],
                       "Proyecto final - Computer Vision",
                       COLOR_GRAY, WINDOW_HEIGHT - 25)


def menu_loop(screen, fonts, clock, initial_idx=0):
    """
    Loop del menu. Devuelve:
        - nombre de la dificultad elegida si el jugador presiona ENTER.
        - None si el jugador decide salir (Q/ESC o cerrar ventana).
    """
    selected = initial_idx
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    return None
                if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    return DIFFICULTY_ORDER[selected]
                if event.key in (pygame.K_LEFT, pygame.K_a):
                    selected = (selected - 1) % len(DIFFICULTY_ORDER)
                if event.key in (pygame.K_RIGHT, pygame.K_d):
                    selected = (selected + 1) % len(DIFFICULTY_ORDER)
                if event.key == pygame.K_1:
                    selected = 0
                if event.key == pygame.K_2:
                    selected = 1
                if event.key == pygame.K_3:
                    selected = 2

        draw_menu(screen, fonts, selected)
        pygame.display.flip()
        clock.tick(FPS)


# ---------------------------------------------------------------------------
# PARTIDA
# ---------------------------------------------------------------------------
def play_loop(screen, fonts, clock, tracker, difficulty):
    """
    Crea una partida, corre su bucle y devuelve los resultados (dict)
    o None si el jugador abandonó con ESC.
    """
    game = Game(screen, fonts, difficulty)
    game.start()

    last_t = time.perf_counter()

    while game.running:
        # 1) Eventos.
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                game.stop()
                return None
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    game.stop()
                    return None

        # 2) Webcam + deteccion de manos (puede haber 1 o 2).
        cam_frame, hand_positions = tracker.read()

        # 3) Actualizar y dibujar.
        now = time.perf_counter()
        dt = now - last_t
        last_t = now
        game.update_and_draw(cam_frame, hand_positions, dt)

        pygame.display.flip()
        clock.tick(FPS)

    return game.get_results()


# ---------------------------------------------------------------------------
# RESULTADOS
# ---------------------------------------------------------------------------
def draw_results(screen, fonts, results):
    screen.fill(COLOR_BG)

    # Si la partida termino por vida agotada, mostramos GAME OVER.
    if results.get("game_over"):
        draw_text_centered(screen, fonts["title"], "GAME OVER",
                           COLOR_RED, 90)
        draw_text_centered(screen, fonts["small"],
                           "Te quedaste sin vida", COLOR_GRAY, 145)
    else:
        draw_text_centered(screen, fonts["title"], "RESULTADOS",
                           COLOR_YELLOW, 90)
        draw_text_centered(screen, fonts["medium"], SONG_TITLE,
                           COLOR_WHITE, 150)
    draw_text_centered(
        screen, fonts["small"],
        f"Dificultad: {results['difficulty']}", COLOR_GRAY, 185
    )

    # Bloque de estadísticas
    stats = [
        ("Puntuacion final",       f"{results['score']}",                    COLOR_YELLOW),
        ("Aciertos",               f"{results['hits']} / {results['total']}", COLOR_GREEN),
        ("Fallos",                 f"{results['misses']}",                   COLOR_RED),
        ("Combo maximo",           f"{results['max_combo']}",                COLOR_BLUE),
        ("Precision",              f"{results['precision']:.1f}%",           COLOR_WHITE),
    ]

    y = 260
    label_x = WINDOW_WIDTH // 2 - 200
    value_x = WINDOW_WIDTH // 2 + 200
    for label, value, color in stats:
        lbl = fonts["medium"].render(label, True, COLOR_WHITE)
        screen.blit(lbl, lbl.get_rect(midleft=(label_x, y)))
        val = fonts["medium"].render(value, True, color)
        screen.blit(val, val.get_rect(midright=(value_x, y)))
        y += 55

    # Opciones
    draw_text_centered(screen, fonts["small"],
                       "R: reiniciar     M: menu     Q / ESC: salir",
                       COLOR_GRAY, WINDOW_HEIGHT - 60)


def results_loop(screen, fonts, clock, results):
    """
    Devuelve:
        "restart" -> jugar de nuevo con la misma dificultad
        "menu"    -> volver al menu
        "quit"    -> salir del programa
    """
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "quit"
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    return "quit"
                if event.key == pygame.K_r:
                    return "restart"
                if event.key == pygame.K_m:
                    return "menu"

        draw_results(screen, fonts, results)
        pygame.display.flip()
        clock.tick(FPS)


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------
def main():
    # 1) Pygame
    try:
        screen, fonts = init_pygame()
    except pygame.error as e:
        print(f"[ERROR] Fallo al inicializar Pygame: {e}")
        print("Asegurate de tener pygame instalado: pip install pygame")
        return 1

    clock = pygame.time.Clock()

    # 2) Verificar canción
    import os
    if not os.path.isfile(SONG_PATH):
        print(f"[ERROR] No se encontro el archivo de musica:\n  {SONG_PATH}")
        print("Coloca el MP3 en la carpeta 'assets/' con el nombre 'song.mp3'.")
        pygame.quit()
        return 1

    # 3) Webcam + MediaPipe
    try:
        tracker = HandTracker(camera_index=0)
    except Exception as e:
        print(f"[ERROR] No se pudo iniciar la webcam o MediaPipe: {e}")
        print("Comprueba que tienes una webcam conectada y que mediapipe")
        print("esta instalado: pip install mediapipe opencv-python")
        pygame.quit()
        return 1

    # 4) Bucle de estados (menu <-> playing <-> results)
    try:
        last_diff_idx = 0   # recordamos la última dificultad seleccionada
        state = STATE_MENU
        last_difficulty = None
        last_results = None

        while True:
            if state == STATE_MENU:
                difficulty = menu_loop(screen, fonts, clock, last_diff_idx)
                if difficulty is None:
                    break  # salir
                last_difficulty = difficulty
                last_diff_idx = DIFFICULTY_ORDER.index(difficulty)
                state = STATE_PLAYING

            elif state == STATE_PLAYING:
                results = play_loop(screen, fonts, clock, tracker,
                                    last_difficulty)
                if results is None:
                    # Abandonó: vuelve al menú.
                    state = STATE_MENU
                else:
                    last_results = results
                    state = STATE_RESULTS

            elif state == STATE_RESULTS:
                action = results_loop(screen, fonts, clock, last_results)
                if action == "restart":
                    state = STATE_PLAYING
                elif action == "menu":
                    state = STATE_MENU
                else:  # quit
                    break

    except Exception:
        # Cualquier error inesperado: lo imprimimos pero igual liberamos.
        traceback.print_exc()
    finally:
        # 5) Liberar todo.
        try:
            tracker.release()
        except Exception:
            pass
        pygame.quit()

    return 0


if __name__ == "__main__":
    sys.exit(main())
