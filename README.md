# genesis-environmental.de

Website der Genesis Environmental Solutions GmbH.

- `site/` – fertige, statische Website. Was hier auf `main` liegt, ist spätestens zwei Minuten später live.
- `server/` – Einrichtung des Webservers (Caddy, Formular-Dienst für Preisanfragen, automatische Aktualisierung).
- `cloud-config.yaml` – Cloud-Config für einen neuen Hetzner-Server (Ubuntu LTS).

Der Server holt nur die Dateien aus `site/` automatisch. Änderungen an `server/` werden nur bei einer
Neueinrichtung übernommen. Zugangsdaten liegen nicht im Repository.
