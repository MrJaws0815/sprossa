"""FastAPI-Hauptanwendung"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/Shutdown-Events (z.B. DB-Verbindung prüfen)."""
    # Startup
    yield
    # Shutdown
    # await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

@app.middleware("http")
async def security_headers(request, call_next):
    """Setzt Basis-Sicherheitsheader.

    Vorher fehlten sie komplett: Die Seite liess sich in einem fremden Frame
    einbetten (Clickjacking) und der Browser konnte MIME-Typen raten.
    """
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    # Nutzerspezifische API-Antworten gehoeren in keinen Zwischenspeicher.
    # Befund 08.12.2026: Ohne Cache-Control hielt der Browser GET-Antworten
    # fest - nach dem Wechsel von Konto A auf Konto B zeigte die App noch die
    # Daten von A ("Profil zeigt fremde Einstellungen"). no-store + Vary:Cookie
    # verhindert das; bereits vorhandene Header (SSE/Export/Set-Cookie) bleiben.
    if request.url.path.startswith("/api/") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        response.headers["Vary"] = "Cookie"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",     # Next.js Dev
        "http://localhost:3001",     # Next.js Dev (Test)
        "http://192.168.178.188:3001",  # Test-Instanz
        "http://192.168.178.188:3100",  # Test-Instanz Proxy
        "https://sprossa.de",        # Produktion
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Root Health ──────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.app_name}


@app.get("/healthz")
async def healthz():
    """Uptime-Endpoint fuer den Watchdog - prueft auch die Datenbank.

    T-03: Der Watchdog fragte bisher /healthz ab, das es nie gab. Wegen des
    Caddy-Fallbacks auf die Startseite antwortete die Adresse trotzdem mit
    200 (Fehlalarm-Gruen). Jetzt gibt es einen echten Endpoint, der bei
    fehlender DB-Verbindung 503 liefert.
    """
    from sqlalchemy import text as _sql_text

    from app.core.database import async_session_factory

    try:
        async with async_session_factory() as session:
            await session.execute(_sql_text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - jede Ursache ist ein Befund
        raise HTTPException(
            status_code=503,
            detail=f"database unavailable: {type(exc).__name__}",
        ) from exc
    return {"status": "ok", "app": settings.app_name, "database": "ok"}


# ─── Routen ────────────────────────────────────────────────────────────────

from app.routes.auth import router as auth_router
from app.routes.households import router as household_router
from app.routes.family import router as family_router
# SPR-046/SPR-049: Rezept-Liste/-Detail zuerst registrieren; der Family-Router
# bringt noch Alt-Definitionen derselben GET-Pfade mit, die damit nicht mehr
# greifen (FastAPI nimmt die erste passende Route).
from app.routes.recipes import router as recipes_router
from app.routes.public import router as public_router
from app.routes.quality import router as quality_router
from app.routes.products import router as products_router
from app.routes.warnings import router as warnings_router
from app.routes.waitlist import router as waitlist_router
from app.routes.swap import router as swap_router
from app.routes.track import router as track_router
from app.routes.feedback_board import router as feedback_board_router

app.include_router(auth_router, prefix="/api/v1")
app.include_router(household_router, prefix="/api/v1")
app.include_router(recipes_router, prefix="/api/v1")
app.include_router(public_router, prefix="/api/v1")
app.include_router(quality_router, prefix="/api/v1")
app.include_router(products_router, prefix="/api/v1")
app.include_router(warnings_router, prefix="/api/v1")
app.include_router(family_router, prefix="/api/v1")
app.include_router(waitlist_router, prefix="/api/v1")
app.include_router(swap_router, prefix="/api/v1")
app.include_router(track_router, prefix="/api/v1")
# Das alte Kontaktformular (POST /feedback -> DB + Mail an feedback@sprossa.de)
# ist abgeloest: Rueckmeldungen laufen ueber das Feedback-Board. Router bleibt
# im Code (Modell FeedbackMessage samt Tabelle existiert weiter), wird aber
# nicht mehr oeffentlich angeboten - weniger Angriffsflaeche.
app.include_router(feedback_board_router, prefix="/api/v1")


# ─── F2: hochgeladene Rezeptfotos ─────────────────────────────────────────
# Bewusst OHNE /api/v1-Prefix: Caddy leitet /media/recipes/* unveraendert an
# das Backend (siehe deploy/Caddyfile.b1, Block 2b). Ein Pfad unter /api/v1
# waere ueber die Aussen-URL nicht erreichbar.
@app.get("/media/recipes/{dateiname}")
async def rezept_bild(dateiname: str):
    import os
    from pathlib import Path

    from fastapi.responses import FileResponse

    if not dateiname.endswith(".webp") or "/" in dateiname or ".." in dateiname:
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    pfad = Path(os.getenv("MM_MEDIA_DIR", "/srv/sprossa/media")) / "recipes" / dateiname
    if not pfad.is_file():
        raise HTTPException(status_code=404, detail="Nicht gefunden.")
    return FileResponse(
        pfad, media_type="image/webp", headers={"Cache-Control": "public, max-age=300"}
    )
