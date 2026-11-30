#!/bin/bash
# Holt den aktuellen Stand der Website von GitHub und spielt nur die statischen Dateien aus.
# Läuft als Benutzer deploy per systemd-Timer. Ändert keine Server-Konfiguration.
set -euo pipefail
cd /opt/genesis-website
git fetch --quiet --depth 1 origin main
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]; then
  git reset --quiet --hard origin/main
  rsync -a --delete site/ /var/www/genesis/
  echo "Website aktualisiert auf $(git rev-parse --short HEAD)"
fi
