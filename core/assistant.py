from pathlib import Path

from core.api_client import APIClient
from core import storage

ROOT = Path(__file__).resolve().parent.parent
PERSONALITY_FILE = ROOT / "config" / "personality.md"


def build_context(history, question):
    """Arma una lista de mensajes válida para ambos proveedores.

    - descarta mensajes vacíos (Anthropic los rechaza);
    - empieza siempre con un mensaje del usuario (Anthropic lo exige);
    - une mensajes seguidos del mismo rol para que los roles se alternen.
    """
    messages = []
    for item in [*history, {"role": "user", "content": question}]:
        content = (item.get("content") or "").strip()
        if not content:
            continue
        if not messages and item["role"] != "user":
            continue
        if messages and messages[-1]["role"] == item["role"]:
            messages[-1]["content"] += "\n\n" + content
        else:
            messages.append({"role": item["role"], "content": content})
    return messages


class Assistant:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.client = APIClient(settings, transport=transport)
        self.context_limit = settings["context_messages"]
        storage.initialize()
        self.system_prompt = PERSONALITY_FILE.read_text(encoding="utf-8")

    def close(self):
        self.client.close()

    def set_provider(self, provider):
        self.client.set_provider(provider)

    def get_provider(self):
        return self.client.provider

    def get_model(self):
        return self.client.model

    def ask_stream(self, question):
        """Genera StreamEvent mientras llega la respuesta.

        Solo guarda en el historial si la respuesta terminó y no está vacía.
        Si se interrumpe (Ctrl+C), no se guarda nada.
        """
        history = storage.get_recent(self.context_limit)
        messages = build_context(history, question)
        parts = []
        for event in self.client.stream(messages, self.system_prompt):
            if event.type == "text":
                parts.append(event.text)
            yield event
        answer = "".join(parts)
        if answer.strip():
            storage.save_exchange(question, answer)

    def ask(self, question):
        """Versión sin streaming (útil para scripts)."""
        return "".join(e.text for e in self.ask_stream(question) if e.type == "text")

    def clear(self):
        storage.clear_history()
