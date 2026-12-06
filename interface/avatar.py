"""Avatar ASCII animado que se muestra debajo de la respuesta.

Los cuadros se leen de config/avatar_large.txt (si existe) y de
config/avatar.txt. En cada dibujo se usa la versión más grande que quepa en
la pantalla; si ninguna cabe, el avatar se oculta.

Mientras llega texto se alternan los cuadros talk_*; en reposo usa idle y
parpadea de vez en cuando.
"""
import time
from pathlib import Path

from rich.align import Align
from rich.text import Text

ROOT = Path(__file__).resolve().parent.parent
AVATAR_FILES = [ROOT / "config" / "avatar_large.txt", ROOT / "config" / "avatar.txt"]

TALK_FPS = 6           # cambios de boca por segundo
TALK_PAUSE = 0.35      # segundos sin texto nuevo para cerrar la boca
BLINK_EVERY = 3.5      # segundos entre parpadeos
BLINK_LENGTH = 0.15    # duración del parpadeo
MIN_TEXT_LINES = 10    # líneas que siempre se reservan para la respuesta
MAX_SCREEN_SHARE = 0.45  # el avatar ocupa como máximo este % del alto


def load_frames(path):
    frames, current = {}, None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("=== "):
            current = line[4:].strip()
            frames[current] = []
        elif current is not None:
            frames[current].append(line.rstrip())
        # las líneas antes del primer cuadro son comentarios
    for rows in frames.values():
        while rows and not rows[-1]:
            rows.pop()
    if "idle" not in frames:
        raise ValueError(f"{path} necesita al menos un cuadro '=== idle'.")
    width = max(len(row) for rows in frames.values() for row in rows)
    height = max(len(rows) for rows in frames.values())
    for name, rows in frames.items():
        rows += [""] * (height - len(rows))
        frames[name] = [row.ljust(width) for row in rows]
    return frames


class Variant:
    """Un juego de cuadros de un tamaño."""

    def __init__(self, frames):
        self.frames = frames
        talk = [frames[k] for k in sorted(frames) if k.startswith("talk")] or [frames["idle"]]
        # ida y vuelta: 1 2 3 2 1 2 3 ... se ve más natural
        self.talk = talk + talk[-2:0:-1] if len(talk) > 2 else talk
        self.height = len(frames["idle"])
        self.width = len(frames["idle"][0])

    def fits(self, console):
        return (
            console.width >= self.width + 2
            and console.height >= self.height + MIN_TEXT_LINES
            and self.height <= console.height * MAX_SCREEN_SHARE
        )


class Avatar:
    def __init__(self, variants, style="bold bright_red"):
        # de la más grande a la más chica
        self.variants = sorted(variants, key=lambda v: v.width * v.height, reverse=True)
        self.style = style
        self.last_text = 0.0

    @classmethod
    def from_files(cls, paths=AVATAR_FILES):
        variants = [Variant(load_frames(p)) for p in paths if Path(p).exists()]
        if not variants:
            raise ValueError("No se encontró config/avatar.txt.")
        return cls(variants)

    # --------------------------------------------------------------- tamaño

    def variant(self, console):
        for v in self.variants:
            if v.fits(console):
                return v
        return None

    def fits(self, console):
        return self.variant(console) is not None

    def height(self, console):
        v = self.variant(console)
        return v.height if v else 0

    # ------------------------------------------------------------ animación

    def heard_text(self):
        """Avisar que llegó texto nuevo (abre la boca)."""
        self.last_text = time.monotonic()

    def current(self, variant, now=None):
        now = time.monotonic() if now is None else now
        if now - self.last_text < TALK_PAUSE:
            return variant.talk[int(now * TALK_FPS) % len(variant.talk)]
        if "blink" in variant.frames and now % BLINK_EVERY < BLINK_LENGTH:
            return variant.frames["blink"]
        return variant.frames["idle"]

    def _text(self, rows):
        return Align.center(Text("\n".join(rows), style=self.style, no_wrap=True))

    def render(self, console):
        v = self.variant(console)
        return self._text(self.current(v)) if v else Text("")

    def render_idle(self, console):
        v = self.variant(console)
        return self._text(v.frames["idle"]) if v else Text("")
