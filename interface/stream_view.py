"""Vista que muestra la respuesta mientras llega, con avatar opcional debajo.

    with StreamView(console, avatar) as view:
        view.on_text("trozo")   # cada trozo que llega
        view.on_done(event)     # al terminar (uso de tokens, motivo de parada)

Mientras llega el texto se muestra solo la parte final que cabe en la
pantalla, con el avatar animado debajo. Al terminar se borra esa vista
temporal y se imprime la respuesta completa con el avatar en reposo.
"""
import time

from rich.console import Group
from rich.live import Live
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel
from rich.segment import Segment, Segments
from rich.status import Status
from rich.text import Text

COMPACT_WIDTH = 60


def is_compact(console):
    return console.width < COMPACT_WIDTH


def response_panel(renderable, console, subtitle=None):
    compact = is_compact(console)
    return Panel(
        renderable,
        title="[bold red]Asuka[/bold red]",
        subtitle=subtitle,
        border_style="red",
        padding=(0, 1) if compact else (1, 2),
    )


class _Screen:
    """Lo que se dibuja en cada cuadro: final de la respuesta + avatar."""

    def __init__(self, view):
        self.view = view

    def _avatar(self, console):
        avatar = self.view.avatar
        return avatar if avatar is not None and avatar.fits(console) else None

    def _tail(self, console, options, reserved):
        compact = is_compact(console)
        inner_width = max(10, options.max_width - (4 if compact else 6))
        max_lines = max(3, console.size.height - reserved - (4 if compact else 6))
        md = Markdown(self.view.text)
        lines = console.render_lines(md, options.update(width=inner_width, height=None), pad=False)
        if len(lines) > max_lines:
            lines = lines[-max_lines:]
        segments = []
        for i, line in enumerate(lines):
            segments.extend(line)
            if i < len(lines) - 1:
                segments.append(Segment.line())
        return response_panel(Segments(segments), console, subtitle="[dim]escribiendo…[/dim]")

    def __rich_console__(self, console, options):
        avatar = self._avatar(console)
        reserved = avatar.height(console) + 1 if avatar else 0
        if self.view.text:
            top = self._tail(console, options, reserved)
        else:
            dots = "." * (1 + int(time.monotonic() * 3) % 3)
            top = Text(f"Asuka está pensando{dots}", style="bold red")
        yield Group(top, avatar.render(console)) if avatar else top


class StreamView:
    def __init__(self, console, avatar=None, fps=8):
        self.console = console
        self.avatar = avatar
        self.fps = fps
        self.parts = []
        self.done_event = None
        self._status = None
        self._live = None

    @property
    def text(self):
        return "".join(self.parts)

    # --------------------------------------------------------------- ciclo

    def __enter__(self):
        if self.avatar is not None and self.avatar.fits(self.console):
            # Con avatar, la vista en vivo arranca de inmediato (ella "piensa").
            self._start_live()
        else:
            self._status = Status(
                "[bold red]Asuka está pensando...[/bold red]", console=self.console, spinner="dots"
            )
            self._status.start()
        return self

    def on_text(self, chunk):
        self.parts.append(chunk)
        if self.avatar is not None:
            self.avatar.heard_text()
        if self._live is None:
            self._stop_status()
            self._start_live()

    def on_done(self, event):
        self.done_event = event

    def __exit__(self, exc_type, exc, tb):
        self._stop_status()
        if self._live is not None:
            self._live.stop()
            self._live = None

        text = self.text
        if exc_type is not None:
            note = "interrumpida" if exc_type is KeyboardInterrupt else "incompleta"
            if text.strip():
                self.console.print(
                    response_panel(Markdown(text), self.console, subtitle=f"[dim]{note} · no se guardó[/dim]")
                )
            return False

        if text.strip():
            self.console.print(response_panel(Markdown(text), self.console))
            if self.avatar is not None and self.avatar.fits(self.console):
                self.console.print(self.avatar.render_idle(self.console))
        self._print_footer()
        return False

    # ------------------------------------------------------------- helpers

    def _start_live(self):
        self._live = Live(
            _Screen(self),
            console=self.console,
            refresh_per_second=self.fps,
            transient=True,
        )
        self._live.start()

    def _stop_status(self):
        if self._status is not None:
            self._status.stop()
            self._status = None

    def _print_footer(self):
        event = self.done_event
        if event is None:
            return
        if event.stop_reason == "max_tokens":
            if self.text.strip():
                self.console.print("[yellow]⚠ Respuesta cortada por ASUKA_MAX_TOKENS.[/yellow]")
            else:
                self.console.print(
                    "[yellow]⚠ El modelo gastó todos los tokens (probablemente razonando) "
                    "y no respondió. Sube ASUKA_MAX_TOKENS en .env.[/yellow]"
                )
        elif event.stop_reason == "filtered":
            self.console.print("[yellow]⚠ El proveedor bloqueó o rechazó la respuesta.[/yellow]")
        elif not self.text.strip():
            self.console.print("[yellow]⚠ Respuesta vacía; no se guardó en el historial.[/yellow]")
        elif event.stop_reason not in (None, "end"):
            self.console.print(f"[dim]Motivo de parada: {escape(str(event.stop_reason))}[/dim]")
        if event.input_tokens or event.output_tokens:
            self.console.print(
                f"[dim]tokens ↑{event.input_tokens:,} ↓{event.output_tokens:,}[/dim]".replace(",", ".")
            )
