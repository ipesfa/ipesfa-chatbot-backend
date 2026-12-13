"""Caché en memoria de respuestas ya generadas por Gemini.

Gemini (free tier) tarda entre 1 y 10 s por respuesta y tiene un límite de
pedidos por minuto compartido entre dev y prod. Una pregunta repetida (ej. la
misma consulta de varios estudiantes en época de inscripciones) se responde
al instante desde acá, sin gastar cupo.

La clave incluye:
- la pregunta normalizada (minúsculas, sin tildes ni signos, espacios
  colapsados): "¿Cómo me anoto?" y "como me anoto" son la misma;
- la fecha de hoy: el prompt le pasa la fecha a Gemini para que juzgue si
  algo "ya pasó", así que una respuesta de ayer puede estar vencida hoy;
- el mtime del índice de contenido: cuando corre reindex.py, todo lo
  guardado deja de usarse (el contenido del sitio pudo cambiar).

Es por proceso (Passenger puede levantar más de uno) y se pierde con cada
restart/deploy: es un atajo, no una fuente de verdad.
"""

import os
import re
import threading
import unicodedata
from collections import OrderedDict
from datetime import date

from .config import Config

_MAX_ENTRIES = 500

_lock = threading.Lock()
_entries: "OrderedDict[tuple, dict]" = OrderedDict()


def _normalize(message: str) -> str:
    text = unicodedata.normalize("NFKD", message.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9ñ]+", " ", text)
    return text.strip()


def _content_version() -> float | None:
    try:
        return os.path.getmtime(Config.CONTENT_INDEX_PATH)
    except OSError:
        return None


def _key(message: str) -> tuple:
    return (_normalize(message), date.today().isoformat(), _content_version())


def get(message: str) -> dict | None:
    key = _key(message)
    with _lock:
        hit = _entries.get(key)
        if hit is not None:
            _entries.move_to_end(key)
        return hit


def put(message: str, response: dict) -> None:
    key = _key(message)
    if not key[0]:
        return
    with _lock:
        _entries[key] = response
        _entries.move_to_end(key)
        while len(_entries) > _MAX_ENTRIES:
            _entries.popitem(last=False)
