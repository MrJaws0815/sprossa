"""Passwort-Richtlinie.

Vorher reichte eine Mindestlaenge von acht Zeichen - "password" und
"12345678" kamen durch. Hier steht die Regel an einer Stelle, damit
Registrierung und Nutzeranlage nicht auseinanderlaufen.
"""

MIN_LAENGE = 10

# Die haeufigsten Passwoerter (Auszug aus bekannten Leak-Listen).
HAEUFIG = {
    "123456", "12345678", "123456789", "1234567890", "password", "passwort",
    "qwertz", "qwerty", "abc123", "abcdefg", "111111", "000000", "iloveyou",
    "letmein", "welcome", "monkey", "dragon", "sunshine", "princess",
    "football", "baseball", "superman", "trustno1", "master", "shadow",
    "passwort123", "password1", "password123", "hallo123", "sommer2024",
    "sommer2025", "sommer2026", "winter2024", "winter2025", "winter2026",
    "sprossa", "sprossa123", "familie", "familie123", "kinder", "kinder123",
}


def pruefe_passwort(passwort: str, email: str | None = None) -> str:
    """Prueft ein Passwort und gibt es zurueck. Wirft ValueError mit Begruendung."""
    if len(passwort) < MIN_LAENGE:
        raise ValueError(f"Das Passwort muss mindestens {MIN_LAENGE} Zeichen haben.")
    klein = passwort.lower()
    if klein in HAEUFIG:
        raise ValueError("Dieses Passwort ist zu verbreitet. Bitte wähle ein anderes.")
    if passwort.isdigit():
        raise ValueError("Ein Passwort aus reinen Ziffern ist zu leicht zu erraten.")
    if email:
        lokal = email.split("@")[0].lower()
        # Beide Richtungen pruefen: "testuser1234" ist genauso schlecht wie
        # "testuser1234xyz", wenn die Adresse testuser1234@... lautet.
        aehnlich = (klein == lokal
                    or (len(lokal) >= 4 and lokal in klein)
                    or (len(klein) >= 4 and klein in lokal))
        if aehnlich:
            raise ValueError("Das Passwort darf nicht aus deiner E-Mail-Adresse bestehen.")
    return passwort
