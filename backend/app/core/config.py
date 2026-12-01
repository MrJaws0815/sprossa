"""App-Konfiguration via Umgebungsvariablen"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    app_name: str = "Monatsmenue API"
    debug: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://monatsmenue:monatsmenue@localhost:5432/monatsmenue"
    database_url_sync: str = "postgresql://monatsmenue:monatsmenue@localhost:5432/monatsmenue"

    # Auth
    secret_key: str = "change-me-in-production"
    algorithm: str = "HS256"
    # 12h statt 24h: ein gestohlener Token bleibt halb so lange gueltig.
    access_token_expire_minutes: int = 60 * 12
    # Cookies nur ueber HTTPS senden. In der Test-Instanz laeuft HTTP,
    # dort wird MM_COOKIE_SECURE=false gesetzt.
    cookie_secure: bool = True
    # Registrierung offen? Vor Abschluss der juristischen Pruefung (B2) wird
    # die oeffentliche Registrierung in Produktion per MM_REGISTRATION_OPEN=false
    # gesperrt. Betroffene erhalten einen klaren Hinweis statt eines Fehlers.
    registration_open: bool = True
    # Aufbewahrung der Pageview-Daten. Die Datenschutzerklaerung nennt 90 Tage;
    # app/jobs/purge_pageviews.py setzt das technisch durch.
    pageview_retention_days: int = 90
    # Feedback-Board: neue Eintraege pro Stunde und IP-Hash. In Tests hochsetzen
    # (MM_FEEDBACK_BOARD_MAX_PRO_STUNDE=500), damit die Suite nicht ins Limit laeuft.
    feedback_board_max_pro_stunde: int = 3

    # Stripe
    stripe_api_key: Optional[str] = None
    stripe_webhook_secret: Optional[str] = None

    # SMTP (Strato)
    smtp_host: str = "smtp.strato.de"
    smtp_port: int = 587
    smtp_use_tls: bool = True
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_from: str = "hallo@sprossa.de"

    @property
    def smtp_enabled(self) -> bool:
        return bool(self.smtp_username and self.smtp_password)

    class Config:
        env_file = ".env"
        env_prefix = "MM_"


settings = Settings()