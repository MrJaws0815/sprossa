"""L-02: Live-Sync fuer die gemeinsame Einkaufsliste.

Zwei Personen im selben Supermarkt: Wer etwas abhakt, soll es beim anderen
sehen. Umgesetzt mit Server-Sent Events statt WebSockets - der Datenfluss ist
einbahnig (Server -> Client), SSE ist dafuer einfacher, laeuft ueber normales
HTTP und verbindet sich nach einem Abbruch von selbst neu.

Der Zustand liegt in der Datenbank (`grocery_item.is_checked`), der Kanal
verteilt nur die Aenderung. So stimmt die Liste auch, wenn das Handy offline
war und spaeter wieder dazukommt.
"""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from typing import AsyncIterator
from uuid import UUID

# Liste -> Menge der wartenden Verbindungen
_abonnenten: dict[str, set[asyncio.Queue]] = defaultdict(set)


def abonnieren(list_id: UUID) -> asyncio.Queue:
    """Legt eine Warteschlange fuer eine Liste an."""
    queue: asyncio.Queue = asyncio.Queue(maxsize=50)
    _abonnenten[str(list_id)].add(queue)
    return queue


def abbestellen(list_id: UUID, queue: asyncio.Queue) -> None:
    _abonnenten[str(list_id)].discard(queue)
    if not _abonnenten[str(list_id)]:
        _abonnenten.pop(str(list_id), None)


def melden(list_id: UUID, ereignis: dict) -> None:
    """Schickt ein Ereignis an alle Wartenden einer Liste.

    Nicht blockierend: Ist die Warteschlange eines Clients voll, wird das
    Ereignis verworfen, statt den Request zu blockieren. Die naechste
    Aktualisierung holt den Zustand ohnehin aus der Datenbank.
    """
    for queue in list(_abonnenten.get(str(list_id), ())):
        try:
            queue.put_nowait(ereignis)
        except asyncio.QueueFull:
            pass


async def ereignisse(list_id: UUID) -> AsyncIterator[str]:
    """Generator im SSE-Format."""
    queue = abonnieren(list_id)
    try:
        # Sofort ein Lebenszeichen, damit der Client weiss, dass der Kanal steht
        yield f"event: bereit\ndata: {json.dumps({'list_id': str(list_id)})}\n\n"
        while True:
            try:
                ereignis = await asyncio.wait_for(queue.get(), timeout=25)
            except asyncio.TimeoutError:
                # Kommentarzeile haelt die Verbindung offen (Proxies trennen
                # sonst nach 30-60 Sekunden)
                yield ": ping\n\n"
                continue
            yield f"data: {json.dumps(ereignis)}\n\n"
    finally:
        abbestellen(list_id, queue)
