"""Tests für SPR-031 (Audit-Trail) und AP-17 (Reset-Token-Hash)."""
import hashlib

from app.routes.auth import _reset_token_hash


def test_reset_token_hash_ist_stabil_und_verschieden():
    a = _reset_token_hash("abc-123")
    b = _reset_token_hash("abc-123")
    c = _reset_token_hash("abc-124")
    assert a == b                      # gleicher Token -> gleicher Hash
    assert a != c                      # anderer Token -> anderer Hash
    assert len(a) == 64                # sha256-hex
    # Kein Klartext im gespeicherten Wert
    assert "abc-123" not in a


def test_reset_token_hash_ignoriert_leerraum():
    """Links aus Mailclients tragen manchmal Whitespace an den Enden."""
    assert _reset_token_hash(" token-xyz ") == _reset_token_hash("token-xyz")


def test_reset_token_hash_ist_nicht_der_rohe_sha():
    """Namensraum-Präfix verhindert, dass ein Hash aus einem anderen Kontext passt."""
    roh = hashlib.sha256("abc-123".encode()).hexdigest()
    assert _reset_token_hash("abc-123") != roh
