#!/bin/bash
# Sobald die Domain auf diesen Server zeigt und noch kein Zertifikat vorliegt,
# Caddy neu laden, damit das Zertifikat sofort angefordert wird (statt nach Wartezeit).
set -uo pipefail
DOMAIN=genesis-environmental.de
STAMP=/run/genesis-tls-check.last
IP4=$(curl -s --max-time 5 http://169.254.169.254/hetzner/v1/metadata/public-ipv4 || true)
[ -n "$IP4" ] || exit 0
dig +short A "$DOMAIN" @1.1.1.1 | grep -qx "$IP4" || exit 0
fehlt=0
for n in "$DOMAIN" "www.$DOMAIN"; do
  find /var/lib/caddy -path "*/$n/$n.crt" 2>/dev/null | grep -q . || fehlt=1
done
[ "$fehlt" = 1 ] || exit 0
# höchstens alle 10 Minuten neu laden
if [ -f "$STAMP" ] && [ $(( $(date +%s) - $(stat -c %Y "$STAMP") )) -lt 600 ]; then exit 0; fi
touch "$STAMP"
systemctl reload caddy && echo "Caddy neu geladen: Zertifikat für $DOMAIN wird angefordert"
