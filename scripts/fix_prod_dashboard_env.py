#!/usr/bin/env python3
"""Traegt DASHBOARD_USER/PASSWORD in die Prod-Compose ein (idempotent)."""
from pathlib import Path

P = Path("/opt/sprossa/docker-compose.yml")
s = P.read_text(encoding="utf-8")

if "DASHBOARD_USER" in s:
    print("compose: bereits vorhanden")
else:
    insert = (
        '      DASHBOARD_USER: "${DASHBOARD_USER:-sprossa}"\n'
        '      DASHBOARD_PASSWORD: "${DASHBOARD_PASSWORD:-}"\n'
    )
    if "      MM_SECRET_KEY:" not in s:
        raise SystemExit("MM_SECRET_KEY nicht gefunden - Abbruch")
    s = s.replace("      MM_SECRET_KEY:", insert + "      MM_SECRET_KEY:", 1)
    P.write_text(s, encoding="utf-8")
    print("compose: gepatcht")

env = Path("/opt/sprossa/.env")
e = env.read_text(encoding="utf-8")
have = [l.split("=", 1)[0] for l in e.splitlines() if l.startswith("DASHBOARD_")]
print("env: vorhandene DASHBOARD-Variablen:", have)