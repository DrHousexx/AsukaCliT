from rich.console import Console
from rich.markup import escape

from interface.ascii_art import get_banner
from interface.stream_view import StreamView

console = Console()


def initialize():
    console.clear()
    console.print(get_banner())


def print_status(provider, model):
    console.print(
        f"[green]● ONLINE[/green] [dim]|[/dim] "
        f"[red]{escape(provider.upper())}[/red] [dim]|[/dim] {escape(model)}\n"
    )


def stream_view():
    return StreamView(console)


def print_error(message):
    console.print(f"\n[bold red]ERROR:[/bold red] {escape(str(message))}\n")


def print_info(message):
    console.print(f"[cyan]{escape(str(message))}[/cyan]")


def print_dim(message):
    console.print(f"[dim]{escape(str(message))}[/dim]")


def print_history(rows):
    if not rows:
        print_info("No existe historial.")
        return
    for row in rows:
        console.print(f"[dim]{escape(str(row['created_at']))}[/dim] [bold]{row['role'].upper()}[/bold]")
        # markup=False: el texto se muestra tal cual, aunque tenga [corchetes].
        console.print(row["content"], markup=False, highlight=False)
        console.print()
