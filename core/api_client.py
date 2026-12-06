"""Cliente de streaming para OpenAI y Anthropic.

Ambos proveedores se exponen con la misma interfaz: `stream()` es un
generador que emite `StreamEvent`. La interfaz (y en el futuro el avatar)
solo conoce estos eventos, nunca el formato propio de cada API.
"""
from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass

import httpx

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
PROVIDERS = ("openai", "anthropic")

# Estados HTTP que suelen resolverse solos si se reintenta.
RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}

STATUS_HINTS = {
    400: "Petición rechazada",
    401: "API key inválida o revocada",
    403: "La API key no tiene permiso para esto",
    404: "Modelo no encontrado o sin acceso (revisa el ID en .env)",
    413: "El mensaje es demasiado grande",
    429: "Límite de uso alcanzado o sin saldo",
    500: "Error interno del proveedor",
    502: "Proveedor no disponible",
    503: "Proveedor no disponible",
    529: "Proveedor saturado",
}

# Motivos de parada normalizados para ambos proveedores.
STOP_REASONS = {
    "stop": "end",
    "end_turn": "end",
    "stop_sequence": "end",
    "length": "max_tokens",
    "max_tokens": "max_tokens",
    "content_filter": "filtered",
    "refusal": "filtered",
}


class APIError(RuntimeError):
    def __init__(self, message, status=None, retryable=False, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retryable = retryable
        self.retry_after = retry_after


@dataclass
class StreamEvent:
    """Evento emitido mientras llega una respuesta.

    type:
      "text" -> llegó un trozo de texto (`text`).
      "done" -> terminó; incluye `stop_reason` y el uso de tokens.
    """

    type: str
    text: str = ""
    stop_reason: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0


def iter_sse(response):
    """Parser mínimo de Server-Sent Events: emite (event, data)."""
    event, data = None, []
    for line in response.iter_lines():
        if not line:
            if data:
                yield event, "\n".join(data)
            event, data = None, []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        if value.startswith(" "):
            value = value[1:]
        if field == "event":
            event = value
        elif field == "data":
            data.append(value)
    if data:
        yield event, "\n".join(data)


def _error_message(body):
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return (body or "").strip()[:300]
    err = data.get("error") if isinstance(data, dict) else None
    if isinstance(err, dict):
        return str(err.get("message") or err.get("type") or "")
    if isinstance(err, str):
        return err
    return str(data)[:300]


def _error_code(body):
    try:
        err = json.loads(body).get("error") or {}
        return err.get("code") or err.get("type")
    except (ValueError, TypeError, AttributeError):
        return None


class APIClient:
    def __init__(self, settings, transport=None, sleep=time.sleep):
        self.settings = settings
        self.provider = None
        self.api_key = None
        self.model = None
        self._sleep = sleep
        self._http = httpx.Client(
            timeout=httpx.Timeout(settings["timeout"], connect=15.0),
            transport=transport,
        )
        self.set_provider(settings["provider"])

    def close(self):
        self._http.close()

    def set_provider(self, provider):
        provider = provider.lower().strip()
        if provider not in PROVIDERS:
            raise ValueError("Proveedor no soportado. Usa openai o anthropic.")

        key = self.settings[f"{provider}_key"]
        model = self.settings[f"{provider}_model"]
        if not key:
            raise ValueError(f"Falta la API key para {provider}. Configúrala en .env.")
        if not model or model.startswith("CAMBIAR_"):
            raise ValueError(f"Falta configurar un ID de modelo válido para {provider} en .env.")

        self.provider, self.api_key, self.model = provider, key, model

    # ------------------------------------------------------------------ público

    def stream(self, messages, system_prompt):
        """Genera StreamEvent. Reintenta solo si aún no llegó texto."""
        if self.provider == "openai":
            url, headers, payload = self._openai_request(messages, system_prompt)
            parse = self._parse_openai
        else:
            url, headers, payload = self._anthropic_request(messages, system_prompt)
            parse = self._parse_anthropic

        attempt = 0
        while True:
            attempt += 1
            emitted = False
            try:
                with self._http.stream("POST", url, headers=headers, json=payload) as resp:
                    if resp.status_code >= 400:
                        resp.read()
                        raise self._http_error(resp)
                    for event in parse(resp):
                        if event.type == "text":
                            emitted = True
                        yield event
                    return
            except httpx.TimeoutException:
                error = APIError(
                    "Tiempo de espera agotado. Sube ASUKA_TIMEOUT si usas un modelo que razona mucho.",
                    retryable=True,
                )
            except httpx.TransportError as exc:
                error = APIError(f"Error de red: {exc}", retryable=True)
            except APIError as exc:
                error = exc

            if emitted or not error.retryable or attempt > self.settings["max_retries"]:
                raise error
            delay = error.retry_after or min(2 ** attempt, 20) + random.random()
            self._sleep(min(delay, 30))

    # ------------------------------------------------------------------ OpenAI

    def _openai_request(self, messages, system_prompt):
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "max_completion_tokens": self.settings["max_tokens"],
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        return OPENAI_URL, headers, payload

    def _parse_openai(self, resp):
        finish, tokens_in, tokens_out, finished = None, 0, 0, False
        for _, data in iter_sse(resp):
            if data.strip() == "[DONE]":
                finished = True
                break
            chunk = json.loads(data)
            if chunk.get("error"):
                raise APIError(f"OpenAI: {_error_message(data)}", retryable=True)
            usage = chunk.get("usage")
            if usage:
                tokens_in = usage.get("prompt_tokens", 0)
                tokens_out = usage.get("completion_tokens", 0)
            for choice in chunk.get("choices") or []:
                text = (choice.get("delta") or {}).get("content")
                if text:
                    yield StreamEvent("text", text)
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
        if not finished:
            raise APIError("La conexión se cortó antes de terminar la respuesta.", retryable=True)
        yield StreamEvent(
            "done",
            stop_reason=STOP_REASONS.get(finish, finish),
            input_tokens=tokens_in,
            output_tokens=tokens_out,
        )

    # --------------------------------------------------------------- Anthropic

    def _anthropic_request(self, messages, system_prompt):
        payload = {
            "model": self.model,
            "max_tokens": self.settings["max_tokens"],
            "system": system_prompt,
            "messages": messages,
            "stream": True,
        }
        headers = {"x-api-key": self.api_key, "anthropic-version": ANTHROPIC_VERSION}
        return ANTHROPIC_URL, headers, payload

    def _parse_anthropic(self, resp):
        stop, tokens_in, tokens_out, finished = None, 0, 0, False
        for event, data in iter_sse(resp):
            obj = json.loads(data)
            kind = obj.get("type", event)
            if kind == "message_start":
                usage = (obj.get("message") or {}).get("usage") or {}
                tokens_in = (
                    usage.get("input_tokens", 0)
                    + usage.get("cache_creation_input_tokens", 0)
                    + usage.get("cache_read_input_tokens", 0)
                )
                tokens_out = usage.get("output_tokens", 0)
            elif kind == "content_block_delta":
                delta = obj.get("delta") or {}
                if delta.get("type") == "text_delta" and delta.get("text"):
                    yield StreamEvent("text", delta["text"])
            elif kind == "message_delta":
                stop = (obj.get("delta") or {}).get("stop_reason") or stop
                tokens_out = (obj.get("usage") or {}).get("output_tokens", tokens_out)
            elif kind == "message_stop":
                finished = True
                break
            elif kind == "error":
                err = obj.get("error") or {}
                raise APIError(
                    f"Anthropic: {err.get('message') or err.get('type')}",
                    retryable=err.get("type") in ("overloaded_error", "api_error"),
                )
        if not finished:
            raise APIError("La conexión se cortó antes de terminar la respuesta.", retryable=True)
        yield StreamEvent(
            "done",
            stop_reason=STOP_REASONS.get(stop, stop),
            input_tokens=tokens_in,
            output_tokens=tokens_out,
        )

    # ----------------------------------------------------------------- errores

    def _http_error(self, resp):
        body = resp.text
        status = resp.status_code
        hint = STATUS_HINTS.get(status, f"HTTP {status}")
        detail = _error_message(body)
        retryable = status in RETRYABLE_STATUS
        # En OpenAI, quedarse sin saldo también es 429 pero no se arregla reintentando.
        if _error_code(body) in ("insufficient_quota", "billing_hard_limit_reached"):
            retryable = False
            hint = "Sin saldo en la cuenta de API"
        retry_after = None
        try:
            retry_after = float(resp.headers.get("retry-after", ""))
        except ValueError:
            pass
        message = f"{self.provider} · {hint}" + (f": {detail}" if detail else "")
        return APIError(message, status=status, retryable=retryable, retry_after=retry_after)
