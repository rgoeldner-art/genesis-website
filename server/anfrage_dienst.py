#!/usr/bin/env python3
"""Preisanfragen der Website als E-Mail an info@ weiterleiten.

Kleiner Dienst ohne Fremdbibliotheken (nur Python-Standardbibliothek).
Läuft auf dem Webserver hinter Caddy und nimmt POST /api/anfrage entgegen.
Speichert nichts, schreibt keine Personendaten ins Log.

Einstellungen per Umgebungsvariablen (Datei /etc/genesis-anfrage.env):
  SMTP_HOST   smtp-relay.gmail.com (Google-SMTP-Relay, Freigabe per Server-IP)
              oder smtp.gmail.com mit SMTP_USER/SMTP_PASS (App-Passwort)
  SMTP_PORT   587
  SMTP_USER, SMTP_PASS   nur bei Anmeldung per App-Passwort (nie ins Repository)
  SMTP_HELO   Name, mit dem sich der Server meldet (Standard genesis-environmental.de)
  SMTP_IPV4=1 nur über IPv4 verbinden (die Relay-Freigabe gilt für die IPv4-Adresse)
  MAIL_FROM   system@genesis-environmental.de
  MAIL_TO     info@genesis-environmental.de
  BIND        127.0.0.1   PORT 8090
  DRY_RUN=1   Mail nur ausgeben statt senden (Test)
"""
import json, os, re, smtplib, socket, ssl, sys, threading, time
from collections import defaultdict, deque
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENV = os.environ.get
FIELDS = {  # Feld: (Bezeichnung, max. Länge)
    "art": ("Geschäftsart", 20), "produkt": ("Produkt", 60), "menge": ("Menge", 120), "bezug": ("Lieferweg", 60),
    "plz": ("PLZ Lieferstelle", 20), "termin": ("Liefertermin/Laufzeit", 80), "firma": ("Firma", 120),
    "name": ("Ansprechpartner", 120), "tel": ("Telefon", 40), "email": ("E-Mail", 160), "text": ("Anmerkungen", 2000),
}
class SMTP4(smtplib.SMTP):
    """SMTP-Verbindung ausschließlich über IPv4."""
    def _get_socket(self, host, port, timeout):
        err = OSError(f"keine IPv4-Adresse für {host}")
        for *_, addr in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM):
            try:
                return socket.create_connection(addr, timeout, self.source_address)
            except OSError as exc:
                err = exc
        raise err


MAIL_RE = re.compile(r"^[^\s@<>\"',;]+@[^\s@<>\"',;]+\.[A-Za-z]{2,}$")
MAX_BODY = 16 * 1024
PER_IP, PER_IP_WINDOW = 5, 3600          # höchstens 5 Anfragen je Stunde und IP
GLOBAL, GLOBAL_WINDOW = 60, 3600         # höchstens 60 Anfragen je Stunde insgesamt
MIN_FILL_MS = 2500                       # schneller ausgefüllt = Bot

_lock = threading.Lock()
_hits = defaultdict(deque)
_all = deque()


def _allowed(ip):
    now = time.time()
    with _lock:
        for q, win in ((_hits[ip], PER_IP_WINDOW), (_all, GLOBAL_WINDOW)):
            while q and now - q[0] > win:
                q.popleft()
        if len(_hits[ip]) >= PER_IP or len(_all) >= GLOBAL:
            return False
        _hits[ip].append(now)
        _all.append(now)
        return True


def _clean(value, limit):
    value = str(value or "")
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value)  # Steuerzeichen raus
    return value.strip()[:limit]


def _validate(data):
    if not isinstance(data, dict):
        return None, "format"
    if _clean(data.get("website"), 200):           # Honeypot gefüllt
        return None, "spam"
    try:
        if int(data.get("dauer", 0)) < MIN_FILL_MS:
            return None, "spam"
    except (TypeError, ValueError):
        return None, "spam"
    out = {k: _clean(data.get(k), n) for k, (_, n) in FIELDS.items()}
    for k in ("art", "produkt", "bezug", "firma", "name", "tel", "email", "plz", "menge", "termin"):
        out[k] = out[k].replace("\n", " ").replace("\r", " ")
    if not out["firma"] or not out["menge"]:
        return None, "pflicht"
    if not out["tel"] and not out["email"]:
        return None, "kontakt"
    if out["email"] and not MAIL_RE.match(out["email"]):
        return None, "email"
    return out, None


def _send(out):
    msg = EmailMessage()
    subject = f"Preisanfrage Website: {out['produkt'] or 'Produkt'} – {out['firma']}"
    msg["Subject"] = subject[:180]
    msg["From"] = formataddr(("Genesis Website", ENV("MAIL_FROM", "system@genesis-environmental.de")))
    msg["To"] = ENV("MAIL_TO", "info@genesis-environmental.de")
    if out["email"]:
        msg["Reply-To"] = formataddr((out["name"] or out["firma"], out["email"]))
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="genesis-environmental.de")
    lines = ["Neue Preisanfrage über die Website", ""]
    for k, (label, _) in FIELDS.items():
        if k == "text":
            continue
        lines.append(f"{label + ':':<24}{out[k] or '–'}")
    if out["text"]:
        lines += ["", "Anmerkungen:", out["text"]]
    lines += ["", "Antworten Sie direkt auf diese Mail, um dem Kunden zu schreiben." if out["email"] else "Der Kunde hat keine E-Mail angegeben, bitte telefonisch zurückmelden."]
    msg.set_content("\n".join(lines))
    if ENV("DRY_RUN") == "1":
        sys.stdout.write(msg.as_string() + "\n")
        sys.stdout.flush()
        return
    ctx = ssl.create_default_context()
    cls = SMTP4 if ENV("SMTP_IPV4") == "1" else smtplib.SMTP
    with cls(ENV("SMTP_HOST", "smtp-relay.gmail.com"), int(ENV("SMTP_PORT", "587")), timeout=20,
             local_hostname=ENV("SMTP_HELO") or "genesis-environmental.de") as smtp:
        smtp.starttls(context=ctx)
        if ENV("SMTP_USER") and ENV("SMTP_PASS"):
            smtp.login(ENV("SMTP_USER"), ENV("SMTP_PASS"))
        smtp.send_message(msg)


class Handler(BaseHTTPRequestHandler):
    server_version = "genesis-anfrage"
    sys_version = ""

    def log_message(self, fmt, *args):  # keine IPs oder Inhalte ins Log
        pass

    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _ip(self):
        # Caddy setzt X-Forwarded-For; dem Header nur trauen, wenn die Verbindung lokal kommt
        if self.client_address[0] in ("127.0.0.1", "::1"):
            xff = self.headers.get("X-Forwarded-For", "")
            if xff:
                return xff.split(",")[0].strip()
        return self.client_address[0]

    def do_POST(self):
        if self.path.split("?")[0] != "/api/anfrage":
            return self._json(404, {"ok": False})
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._json(415, {"ok": False})
        origin = self.headers.get("Origin") or ""
        if origin and origin.split("://", 1)[-1] != (self.headers.get("Host") or ""):
            return self._json(403, {"ok": False})  # nur Anfragen von der eigenen Website
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._json(400, {"ok": False})
        if length <= 0 or length > MAX_BODY:
            return self._json(413, {"ok": False})
        if not _allowed(self._ip()):
            return self._json(429, {"ok": False, "fehler": "zu_viele"})
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._json(400, {"ok": False})
        out, err = _validate(data)
        if err == "spam":
            return self._json(200, {"ok": True})  # Bots bekommen keine Rückmeldung, dass sie aufgefallen sind
        if err:
            return self._json(422, {"ok": False, "fehler": err})
        try:
            _send(out)
        except Exception as exc:  # Versandfehler nur ohne Personendaten protokollieren
            sys.stderr.write(f"Versand fehlgeschlagen: {type(exc).__name__}\n")
            return self._json(502, {"ok": False, "fehler": "versand"})
        return self._json(200, {"ok": True})

    def do_GET(self):
        if self.path == "/api/anfrage/status":
            return self._json(200, {"ok": True})
        return self._json(404, {"ok": False})


def main():
    if ENV("DRY_RUN") != "1" and bool(ENV("SMTP_USER")) != bool(ENV("SMTP_PASS")):
        sys.exit("SMTP_USER und SMTP_PASS nur zusammen setzen (siehe /etc/genesis-anfrage.env)")
    srv = ThreadingHTTPServer((ENV("BIND", "127.0.0.1"), int(ENV("PORT", "8090"))), Handler)
    srv.serve_forever()


if __name__ == "__main__":
    main()
