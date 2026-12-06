"""Línea de entrada con historial, flechas y soporte multilínea.

Usa prompt_toolkit si está instalado. Si no, cae a input() con readline.

- Pegar texto con varias líneas lo manda como UN solo mensaje.
- ESC y luego Enter agrega un salto de línea (la tecla ESC está en la
  fila extra de Termux).
- Escribir \"\"\" en una línea sola abre un bloque hasta el siguiente \"\"\".
"""
from html import escape as html_escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HISTORY_FILE = ROOT / "data" / ".input_history"
BLOCK = '"""'


class InputReader:
    def __init__(self, user_name):
        self.user_name = user_name
        self._session = None
        try:
            self._setup_prompt_toolkit()
        except ImportError:
            self._setup_readline()

    def _setup_prompt_toolkit(self):
        from prompt_toolkit import PromptSession
        from prompt_toolkit.formatted_text import HTML
        from prompt_toolkit.history import FileHistory
        from prompt_toolkit.key_binding import KeyBindings

        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_FILE.touch(exist_ok=True)
        try:
            HISTORY_FILE.chmod(0o600)
        except OSError:
            pass

        bindings = KeyBindings()

        @bindings.add("escape", "enter")
        def _newline(event):
            event.current_buffer.insert_text("\n")

        self._message = HTML(f"<ansired><b>{html_escape(self.user_name)}</b></ansired> › ")
        self._session = PromptSession(
            history=FileHistory(str(HISTORY_FILE)),
            key_bindings=bindings,
            prompt_continuation=lambda width, line, wrap: "… ".rjust(width),
            enable_open_in_editor=False,
        )

    def _setup_readline(self):
        try:
            import readline  # noqa: F401  (activa flechas e historial en input())
        except ImportError:
            pass
        # \001 y \002 le indican a readline qué caracteres no ocupan espacio.
        self._message = f"\001\033[1;31m\002{self.user_name}\001\033[0m\002 › "

    def _raw(self, message):
        if self._session is not None:
            return self._session.prompt(message)
        return input(message)

    def confirm(self, question):
        """Pregunta sí/no usando la misma línea de entrada (evita que se pierdan teclas)."""
        try:
            if self._session is not None:
                from prompt_toolkit import prompt
                answer = prompt(f"{question} [s/N] ")
            else:
                answer = input(f"{question} [s/N] ")
        except (KeyboardInterrupt, EOFError):
            return False
        return answer.strip().lower() in ("s", "si", "sí", "y", "yes")

    def read(self):
        text = self._raw(self._message)
        if text.strip() != BLOCK:
            return text
        # Modo bloque: útil si el pegado multilínea no funciona en tu terminal.
        lines = []
        while True:
            line = self._raw("… ")
            if line.strip() == BLOCK:
                return "\n".join(lines)
            lines.append(line)
