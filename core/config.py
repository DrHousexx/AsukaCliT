"""Lectura y validación de la configuración desde .env."""
import os


def _number(name, default, minimum, cast=int):
    raw = os.getenv(name, "").strip() or str(default)
    try:
        value = cast(raw)
    except ValueError:
        kind = "entero" if cast is int else "número"
        raise ValueError(f"{name} debe ser un {kind} (valor actual: {raw!r}).") from None
    return max(minimum, value)


def load_settings():
    return {
        "provider": os.getenv("ASUKA_PROVIDER", "openai").strip().lower(),
        "openai_key": os.getenv("OPENAI_API_KEY", "").strip(),
        "openai_model": os.getenv("OPENAI_MODEL", "").strip(),
        "anthropic_key": os.getenv("ANTHROPIC_API_KEY", "").strip(),
        "anthropic_model": os.getenv("ANTHROPIC_MODEL", "").strip(),
        "avatar": os.getenv("ASUKA_AVATAR", "on").strip().lower() not in ("off", "0", "no", "false"),
        "user_name": os.getenv("ASUKA_USER_NAME", "").strip() or "Housexx",
        "context_messages": _number("ASUKA_CONTEXT_MESSAGES", 10, 0),
        "max_tokens": _number("ASUKA_MAX_TOKENS", 2048, 64),
        "timeout": _number("ASUKA_TIMEOUT", 120, 5.0, float),
        "max_retries": _number("ASUKA_MAX_RETRIES", 2, 0),
    }
