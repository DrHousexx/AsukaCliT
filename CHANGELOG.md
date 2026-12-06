# Cambios

## 0.3

- Avatar ASCII original animado debajo de la respuesta: 3 cuadros de boca al hablar, parpadeo en reposo.
- Cuadros editables en `config/avatar.txt`; `/avatar on|off` y `ASUKA_AVATAR`.
- Avatar sombreado original (orejitas de gato, lentes, dos colitas) en dos tamaños: 44×22 y 26×12; se elige el más grande que quepa, o se oculta.
- README: las pruebas se corren con `.venv/bin/python -m unittest -v`.

## 0.2

**Nuevo**
- Streaming: la respuesta se ve mientras llega, con OpenAI y con Anthropic.
- Arquitectura por eventos (`StreamEvent` → `StreamView`) lista para conectar un avatar animado.
- Entrada con prompt_toolkit: flechas, historial persistente, pegado multilínea como un solo mensaje, ESC+Enter para salto de línea y bloques `"""`.
- Uso de tokens al final de cada respuesta (↑ entrada, ↓ salida).
- Modo compacto automático en pantallas angostas (< 60 columnas).
- `/history n`, aviso de comando desconocido, comandos sin distinguir mayúsculas.
- Nuevas variables: `ASUKA_USER_NAME`, `ASUKA_MAX_TOKENS`, `ASUKA_MAX_RETRIES`.
- Tests sin red: `python -m unittest -v`.

**Corregido**
- Texto con `[corchetes]` hacía fallar `/history` y los mensajes de error.
- Con `ASUKA_CONTEXT_MESSAGES` impar, Anthropic rechazaba el contexto (empezaba con `assistant`).
- Respuestas vacías (modelos que gastan todo en razonar) se guardaban y rompían las siguientes peticiones a Anthropic.
- Errores HTTP ahora muestran el mensaje real del proveedor; reintentos automáticos en 429/5xx/529 (no en "sin saldo").
- Pregunta y respuesta se guardan en una sola transacción; las conexiones SQLite se cierran.
- Una sola conexión HTTP reutilizada (menos espera por mensaje con datos móviles).
- Configuración inválida en `.env` muestra un error claro.
