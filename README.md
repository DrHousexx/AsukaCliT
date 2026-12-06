# ASUKA CLI 0.3

Asistente personal de IA para Termux/Android, escrito en Python. Incluye interfaz terminal con Rich, respuestas en streaming con OpenAI y Anthropic, historial local SQLite y personalidad configurable.

## Requisitos

- Termux actualizado (mantén la misma fuente de instalación para futuras actualizaciones).
- Python 3, pip y SQLite.
- Una API key y un modelo habilitado de OpenAI o Anthropic. Las suscripciones ChatGPT/Claude no incluyen necesariamente saldo de API; la facturación de API es independiente.

## Instalación en Termux

```bash
pkg update && pkg upgrade -y
pkg install -y git
git clone https://github.com/DrHousexx/AsukaCliT.git
cd AsukaCliT
sh install.sh
nano .env
asuka
```

`install.sh` instala Python, crea el entorno virtual, instala las dependencias, crea `.env` con permisos `600` (sin tocarlo si ya existe) y agrega el comando `asuka` para abrirla desde cualquier carpeta.

Para actualizar más adelante:

```bash
cd AsukaCliT && git pull && sh install.sh
```

Completa en `.env` los identificadores de modelo que estén disponibles en tus cuentas:

- `ASUKA_PROVIDER`: `openai` o `anthropic`
- `OPENAI_API_KEY` y `OPENAI_MODEL`
- `ANTHROPIC_API_KEY` y `ANTHROPIC_MODEL`
- `ASUKA_CONTEXT_MESSAGES`: cantidad de mensajes anteriores enviados como contexto.
- `ASUKA_MAX_TOKENS`: máximo por respuesta (súbelo si un modelo que razona devuelve respuestas vacías).
- `ASUKA_TIMEOUT`, `ASUKA_MAX_RETRIES`, `ASUKA_USER_NAME`: ver `.env.example`.

No publiques `.env`, no pegues claves en issues y no compartas capturas que las muestren.

## Comandos

- `/help`: ayuda.
- `/provider`: proveedor actual.
- `/provider openai`: cambiar a OpenAI.
- `/provider anthropic`: cambiar a Anthropic.
- `/model`: modelo actual.
- `/avatar on` / `/avatar off`: mostrar u ocultar el avatar animado.
- `/history [n]`: ver los últimos n mensajes (20 por defecto).
- `/clear`: borrar historial local (solicita confirmación).
- `/exit`: salir.

## Avatar animado

Debajo de cada respuesta aparece un avatar ASCII. Mientras llega el texto alterna 3 cuadros de boca (parece que habla) y en reposo parpadea. Hay dos tamaños: `config/avatar_large.txt` (44×22) y `config/avatar.txt` (26×12), sombreados con `░▒▓█`. En cada momento se usa el más grande que quepa sin ocupar más del 45% del alto de la pantalla; si ninguno cabe (por ejemplo con el teclado abierto en una pantalla chica) se oculta solo. Cada cuadro empieza con `=== nombre` (`idle`, `blink`, `talk_1`, `talk_2`, `talk_3`) y puedes editarlos sin tocar código. Se desactiva con `ASUKA_AVATAR=off` o `/avatar off`.

## Escribir y pegar

- Pegar texto de varias líneas (código, logs) lo envía como un solo mensaje.
- `ESC` y luego `Enter` agrega un salto de línea (ESC está en la fila extra de teclas de Termux).
- Escribir `"""` en una línea sola abre un bloque; otro `"""` lo cierra y lo envía.
- Flecha arriba recupera mensajes anteriores. `Ctrl+C` detiene una respuesta en curso (no se guarda).

## Privacidad y límites de la versión 0.1

- El historial se guarda en `data/asuka.db` en el almacenamiento privado de Termux.
- La aplicación envía a la API la pregunta actual y los últimos N mensajes configurados para mantener contexto. Esos mensajes salen del dispositivo y se procesan según las políticas del proveedor.
- La base SQLite y `.env` están excluidos de Git.
- No incluye ejecución de comandos del sistema ni memoria semántica.
- No es un servicio en segundo plano: se ejecuta cuando lanzas `python main.py`.

## Desarrollo

```bash
.venv/bin/python -m unittest -v   # pruebas sin red (simulan ambas APIs)
python -m py_compile main.py core/*.py interface/*.py
```

La interfaz recibe eventos (`core.api_client.StreamEvent`) y los dibuja en `interface/stream_view.py`. Ahí se dibuja también el avatar (`interface/avatar.py`).

## Seguridad

Usa únicamente claves API propias, protégelas con `chmod 600 .env` y revócalas si alguna vez se publican por accidente.
