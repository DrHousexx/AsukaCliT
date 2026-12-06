#!/usr/bin/env sh
# Instalador de ASUKA CLI para Termux (también funciona en Linux).
# Uso:  sh install.sh
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

echo "==> Instalando ASUKA CLI en $DIR"

# 1. Paquetes del sistema (solo en Termux)
if command -v pkg >/dev/null 2>&1; then
    pkg install -y python git
fi

# 2. Entorno virtual y dependencias
if [ ! -d .venv ]; then
    python -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip >/dev/null
.venv/bin/python -m pip install -r requirements.txt

# 3. Archivo .env (nunca se sobrescribe si ya existe)
if [ ! -f .env ]; then
    cp .env.example .env
    echo "==> Se creó .env: complétalo con tus API keys (nano .env)"
fi
chmod 600 .env

# 4. Comando 'asuka' para abrirla desde cualquier carpeta
if [ -n "$PREFIX" ] && [ -d "$PREFIX/bin" ]; then
    BIN="$PREFIX/bin"
else
    BIN="$HOME/.local/bin"
    mkdir -p "$BIN"
fi
cat > "$BIN/asuka" <<EOF
#!/usr/bin/env sh
exec "$DIR/.venv/bin/python" "$DIR/main.py" "\$@"
EOF
chmod +x "$BIN/asuka"

echo "==> Listo. Edita tus claves con:  nano $DIR/.env"
echo "==> Luego abre Asuka con:        asuka"
