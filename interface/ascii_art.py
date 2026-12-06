from rich.panel import Panel
from rich.text import Text

ASUKA_ART = r"""
       /\_/\
      ( o.o )
       > ^ <

     A S U K A
  PERSONAL AI SYSTEM
"""


def get_banner():
    art = Text(ASUKA_ART, style="bold bright_red")
    return Panel(
        art,
        title="[bold bright_red]ASUKA CLI[/bold bright_red]",
        subtitle="[dim]Personal AI Environment v0.2[/dim]",
        border_style="red",
        padding=(1, 3),
    )
