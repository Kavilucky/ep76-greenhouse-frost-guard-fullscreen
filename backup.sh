#!/usr/bin/env bash
# Дамп базы и копия настроек. Вторую копию унесите на другой диск, третью вне сервера (правило 3-2-1).
set -euo pipefail
cd "$(dirname "$0")"
out="backup/$(date +%Y-%m-%d_%H%M)"
mkdir -p "$out"
chmod 700 backup "$out"
docker compose exec -T postgres pg_dump -U greenhouse greenhouse > "$out/greenhouse.sql"
test -s "$out/greenhouse.sql"
cp docker-compose.yml .env init.sql mosquitto.conf passwd "$out/"
echo "Копия: $out"
