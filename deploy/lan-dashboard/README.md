# LAN-Monitoring-Dashboard (Raspberry Pi)

Läuft als systemd-Dienst `sprossa-stats-lan` auf Port **3200**, bindet an `0.0.0.0`
und holt die Daten serverseitig über den SSH-Tunnel (`sprossa-dashboard-tunnel`,
127.0.0.1:8090) aus dem Produktions-Backend. Der Browser im LAN braucht weder
Passwort noch Tunnel.

- `server.py` → `/home/mrjaws/sprossa-dashboard/server.py`
- `index.html` → `/home/mrjaws/sprossa-dashboard/index.html` (wird pro Request gelesen, Änderung braucht **keinen** Neustart)

Zugangsdaten für das Upstream: `/home/mrjaws/.sprossa-secrets/dashboard_auth` (chmod 600).

Die öffentliche Route `/api/v1/track/dashboard*` bleibt in Caddy bewusst auf 403.
