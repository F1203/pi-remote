"""Calificaciones para las tarjetas de los modos anime y pelis.

Los listados de los sitios no traen la nota: solo está en la página de cada título. Se busca una vez
y se guarda en notas.json (fuera del repo), así las tarjetas la muestran sin volver a pedirla.
"""

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ARCHIVO = Path(__file__).resolve().parent / "notas.json"  # no va al repo (.gitignore)
DURA = 7 * 86400         # una nota cambia poco
DURA_SIN_NOTA = 86400    # sin nota todavía (estrenos): volver a mirar al día siguiente
MAXIMO = 5000            # títulos guardados por modo
POR_PEDIDO = 12

_lock = threading.Lock()
_hilos = ThreadPoolExecutor(max_workers=4, thread_name_prefix="notas")  # no apurar a los sitios
_notas = None  # modo -> slug -> [nota o None, fecha]


def _cargar():
    global _notas
    if _notas is None:
        try:
            _notas = json.loads(ARCHIVO.read_text())
        except (OSError, ValueError):
            _notas = {}
    return _notas


def _numero(v):
    """La nota como número de 0 a 10 con un decimal; None si no hay."""
    try:
        n = round(float(str(v).replace(",", ".")), 1)
    except ValueError:
        return None
    return n if 0 < n <= 10 else None


def notas(modo, slugs, buscar):
    """{slug: nota o None}. buscar(slug) trae la nota del sitio; los que fallan no se incluyen."""
    slugs = [s for s in dict.fromkeys(slugs) if s][:POR_PEDIDO]
    ahora = time.time()
    out, faltan = {}, []
    with _lock:
        guardadas = _cargar().setdefault(modo, {})
        for s in slugs:
            nota, fecha = guardadas.get(s, (None, 0))
            if ahora - fecha < (DURA if nota else DURA_SIN_NOTA):
                out[s] = nota
            else:
                faltan.append(s)
    if not faltan:
        return out

    def una(slug):
        try:
            return slug, _numero(buscar(slug)), True
        except Exception as ex:  # un título caído no deja sin nota a los demás
            logging.info("notas: %s %s: %r", modo, slug, ex)
            return slug, None, False

    nuevas = {s: n for s, n, ok in _hilos.map(una, faltan) if ok}
    if nuevas:
        with _lock:
            guardadas.update({s: [n, ahora] for s, n in nuevas.items()})
            for s in sorted(guardadas, key=lambda s: guardadas[s][1])[:max(0, len(guardadas) - MAXIMO)]:
                del guardadas[s]
            tmp = ARCHIVO.with_suffix(".tmp")
            tmp.write_text(json.dumps(_notas, ensure_ascii=False))
            tmp.replace(ARCHIVO)
    return {**out, **nuevas}
