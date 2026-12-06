from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv

from core import storage
from core.api_client import APIError
from core.assistant import Assistant
from core.config import load_settings
from interface import terminal
from interface.input import InputReader

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
console = terminal.console

HELP = """
[bold red]/help[/bold red]                 Mostrar comandos
[bold red]/provider[/bold red]             Mostrar proveedor actual
[bold red]/provider openai[/bold red]      Cambiar a OpenAI
[bold red]/provider anthropic[/bold red]   Cambiar a Anthropic
[bold red]/model[/bold red]                Mostrar modelo actual
[bold red]/avatar on|off[/bold red]        Mostrar u ocultar el avatar
[bold red]/history \\[n][/bold red]          Mostrar los últimos n mensajes (20 por defecto)
[bold red]/clear[/bold red]                Borrar historial (pide confirmación)
[bold red]/exit[/bold red]                 Salir

[dim]Texto de varias líneas: pégalo directamente, usa ESC y luego Enter
para un salto de línea, o escribe \"\"\" para abrir y cerrar un bloque.
Ctrl+C detiene una respuesta en curso.[/dim]
"""


def handle_command(user_input, assistant, reader):
    """Ejecuta un comando. Devuelve False si hay que salir."""
    command, _, arg = user_input.partition(" ")
    command, arg = command.lower(), arg.strip()

    if command == "/exit":
        console.print("\n[bold red]Asuka:[/bold red] ¡Por fin! Hasta la próxima.")
        return False
    if command == "/help":
        console.print(HELP)
    elif command == "/provider":
        if not arg:
            terminal.print_info(f"Proveedor: {assistant.get_provider()}")
        else:
            try:
                assistant.set_provider(arg)
                terminal.print_status(assistant.get_provider(), assistant.get_model())
            except ValueError as exc:
                terminal.print_error(exc)
    elif command == "/avatar":
        if arg not in ("on", "off"):
            terminal.print_info(f"Avatar: {'on' if terminal.avatar else 'off'}. Usa /avatar on u /avatar off.")
        else:
            error = terminal.setup_avatar(arg == "on")
            if error:
                terminal.print_error(error)
            else:
                terminal.print_info(f"Avatar {arg}.")
    elif command == "/model":
        terminal.print_info(f"Modelo: {assistant.get_model()}")
    elif command == "/history":
        limit = int(arg) if arg.isdigit() and int(arg) > 0 else 20
        terminal.print_history(storage.get_history(limit))
    elif command == "/clear":
        if reader.confirm("¿Borrar todo el historial local?"):
            assistant.clear()
            terminal.print_info("Historial eliminado.")
    else:
        terminal.print_error(f"Comando desconocido: {command}. Escribe /help.")
    return True


def ask(assistant, question):
    with terminal.stream_view() as view:
        with closing(assistant.ask_stream(question)) as events:
            for event in events:
                if event.type == "text":
                    view.on_text(event.text)
                elif event.type == "done":
                    view.on_done(event)


def main():
    terminal.initialize()
    try:
        settings = load_settings()
        assistant = Assistant(settings)
    except (ValueError, OSError) as exc:
        terminal.print_error(exc)
        console.print("[dim]Revisa .env y config/personality.md.[/dim]")
        return

    error = terminal.setup_avatar(settings["avatar"])
    if error:
        terminal.print_error(error)
    reader = InputReader(settings["user_name"])
    terminal.print_status(assistant.get_provider(), assistant.get_model())
    console.print("[dim]Escribe /help para ver los comandos.[/dim]\n")

    try:
        while True:
            try:
                user_input = reader.read().strip()
                if not user_input:
                    continue
                if user_input.startswith("/") and "\n" not in user_input:
                    if not handle_command(user_input, assistant, reader):
                        break
                    continue
                ask(assistant, user_input)
            except KeyboardInterrupt:
                terminal.print_dim("Interrumpido. Usa /exit para salir.")
            except EOFError:
                break
            except APIError as exc:
                terminal.print_error(exc)
            except Exception as exc:  # último recurso: que la app no se cierre
                terminal.print_error(f"{type(exc).__name__}: {exc}")
    finally:
        assistant.close()


if __name__ == "__main__":
    main()
