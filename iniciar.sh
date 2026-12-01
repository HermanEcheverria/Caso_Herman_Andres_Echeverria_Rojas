#!/usr/bin/env bash
# Arranca todo el proyecto con un solo comando (Linux / macOS):
#   1. Docker: PostgreSQL, portal, worker http (Novex, Batres) y Adminer
#   2. Worker de navegador (PedidosYa, GNC, Farmacosto): abre Google Chrome con el perfil
#      del proyecto y atiende los escaneos que se lancen desde el portal.
# Uso:  ./iniciar.sh      (deje la terminal abierta)
set -e
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
PUERTO=$(grep -E '^APP_PORT=' .env | head -1 | cut -d= -f2 | cut -d' ' -f1); PUERTO=${PUERTO:-8000}

echo "[1/3] Levantando Docker (portal, PostgreSQL, worker http)..."
docker compose up -d --build

echo "[2/3] Esperando el portal en http://localhost:$PUERTO ..."
for _ in $(seq 60); do curl -fs "http://127.0.0.1:$PUERTO/salud" >/dev/null && break; sleep 2; done
(command -v xdg-open >/dev/null && xdg-open "http://localhost:$PUERTO") || (command -v open >/dev/null && open "http://localhost:$PUERTO") || true

echo "[3/3] Worker de navegador (PedidosYa, GNC, Farmacosto)..."
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -r requirements-navegador.txt
echo "Listo. Lance los escaneos desde el portal (Configuración > Escanear ahora). Deje esta terminal abierta."
exec .venv/bin/python -m recolectores.worker --tipo navegador
