#!/bin/bash
# Einmalige Einrichtung des Webservers (läuft per Cloud-Config als root beim ersten Start).
# Ubuntu LTS. Installiert Caddy, Website, Formular-Dienst, automatische Aktualisierung,
# TLS-Prüfung und Firewall. Enthält keine Zugangsdaten.
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
REPO=/opt/genesis-website

apt-get update
apt-get install -y curl gpg rsync git ufw unattended-upgrades dnsutils

# Caddy aus dem offiziellen Paketarchiv, sonst aus Ubuntu
if curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg \
   && curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt -o /etc/apt/sources.list.d/caddy-stable.list; then
  chmod o+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg /etc/apt/sources.list.d/caddy-stable.list
  apt-get update
fi
apt-get install -y caddy

# Benutzer für die automatische Aktualisierung (ohne Login, ohne Root-Rechte)
id deploy >/dev/null 2>&1 || useradd --system --home-dir "$REPO" --shell /usr/sbin/nologin deploy
chown -R deploy:deploy "$REPO"
install -d -o deploy -g deploy -m 755 /var/www/genesis
runuser -u deploy -- rsync -a --delete "$REPO/site/" /var/www/genesis/

# Formular-Dienst
install -d -m 755 /opt/genesis-anfrage
install -m 644 "$REPO/server/anfrage_dienst.py" /opt/genesis-anfrage/
install -m 644 "$REPO/server/genesis-anfrage.service" /etc/systemd/system/
[ -f /etc/genesis-anfrage.env ] || install -m 600 "$REPO/server/genesis-anfrage.env" /etc/genesis-anfrage.env

# Automatische Aktualisierung der Website und TLS-Prüfung
install -m 755 "$REPO/server/deploy.sh" /usr/local/bin/genesis-deploy
install -m 755 "$REPO/server/tls-check.sh" /usr/local/bin/genesis-tls-check
install -m 644 "$REPO/server/genesis-deploy.service" "$REPO/server/genesis-deploy.timer" \
               "$REPO/server/genesis-tls-check.service" "$REPO/server/genesis-tls-check.timer" /etc/systemd/system/

# Caddy-Konfiguration mit Testadresse <ip>.sslip.io
IP4=$(curl -s --max-time 5 http://169.254.169.254/hetzner/v1/metadata/public-ipv4 || hostname -I | awk '{print $1}')
sed "s/__TESTHOST__/${IP4//./-}.sslip.io/; s/__IP4__/$IP4/" "$REPO/server/Caddyfile" > /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile

# SSH nur mit Schlüssel
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' > /etc/ssh/sshd_config.d/90-genesis.conf
systemctl reload ssh || systemctl reload sshd || true

# Firewall
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable

systemctl daemon-reload
systemctl enable --now genesis-anfrage.service genesis-deploy.timer genesis-tls-check.timer
systemctl enable caddy
systemctl restart caddy

echo "Einrichtung abgeschlossen: $(date -Is)"
