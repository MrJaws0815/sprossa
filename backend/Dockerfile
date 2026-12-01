FROM python:3.13-slim

WORKDIR /app

# System-Deps für psycopg2 / asyncpg
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

# Python-Abhängigkeiten (separater Layer für Caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App-Code
COPY app/ ./app/
# Alembic mit ins Image: sonst sind Migrationen im Container nicht lauffähig
# (Befund 01.12.2026: "No config file 'alembic.ini' found" -- die Dateien
# mussten erst per docker cp hineinkopiert werden).
COPY alembic.ini ./
COPY alembic/ ./alembic/
# Wartungs-/Diagnoseskripte (z. B. scripts/regen.py fuer Plan-Neuerzeugung).
COPY scripts/ ./scripts/

# Port für uvicorn
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]