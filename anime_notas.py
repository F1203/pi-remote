"""Series de animeav1 con una calificación mínima.

El sitio ordena por puntuación, pero no deja filtrar por ella ni dice la nota en los listados. Acá se
lee el catálogo ordenado por nota (por tramos de años: no muestra más de 1000 por búsqueda) y se busca
en qué lugar de cada tramo se corta cada mínimo, mirando la nota de unas pocas series. Se guarda en
anime-notas.json y se rehace en segundo plano cada tanto.
"""

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ARCHIVO = Path(__file__).resolve().parent / "anime-notas.json"  # no va al repo (.gitignore)
MINIMOS = (9, 8.5, 8, 7.5, 7, 6)  # los mismos que CALIFICACIONES en anime/app.js
REHACER = 3 * 24 * 3600
TOPE = 1000
ANIOS = ((1900, 2005), (2006, 2012), (2013, 2016), (2017, 2020), (2021, 2024), (2025, 2100))
A_LA_VEZ = 6

_lock = threading.Lock()
_indice = None        # {leido, series: {slug: [id, título, tipo, slug del tipo, mínimo que alcanza, nota aproximada]}}
_rehaciendo = False


def _tramo(leer, nota, desde, hasta):
    """Las series de esos años con nota suficiente: [(serie, mínimo que alcanza, nota aproximada)]."""
    q = [("order", "score"), ("minYear", desde), ("maxYear", hasta)]
    primera = leer(q)
    pag = primera.get("pagination") or {}
    if pag.get("totalRecords", 0) >= TOPE and desde < hasta:
        medio = (desde + hasta) // 2
        return _tramo(leer, nota, desde, medio) + _tramo(leer, nota, medio + 1, hasta)
    series = list(primera.get("results") or [])
    if not series:
        return []
    paginas = pag.get("totalPages", 1)
    leidas = 1
    with ThreadPoolExecutor(A_LA_VEZ) as ex:
        while leidas < paginas and nota(series[-1]["slug"]) >= MINIMOS[-1]:
            hasta_p = min(paginas, leidas + A_LA_VEZ)
            for d in ex.map(lambda p: leer(q + [("page", p)]), range(leidas + 1, hasta_p + 1)):
                series += d.get("results") or []
            leidas = hasta_p
    out, ini, arriba = [], 0, max(nota(series[0]["slug"]), MINIMOS[0])
    for m in MINIMOS:
        a, b = ini, len(series)  # la primera que no llega a este mínimo
        while a < b:
            c = (a + b) // 2
            if nota(series[c]["slug"]) >= m:
                a = c + 1
            else:
                b = c
        for i in range(ini, a):  # la nota exacta no hace falta: solo sirve para ordenar
            out.append((series[i], m, round(arriba - (arriba - m) * (i - ini) / (a - ini), 3)))
        ini, arriba = a, m
    return out


def _armar(leer, nota):
    global _indice
    hallados = [x for a, b in ANIOS for x in _tramo(leer, nota, a, b)]
    if not hallados:
        raise ValueError("catálogo sin calificaciones")
    series = {}
    for m, minimo, aprox in sorted(hallados, key=lambda x: -x[2]):
        cat = m.get("category") or {}
        series[m["slug"]] = [m.get("id"), m.get("title"), cat.get("name"), cat.get("slug"), minimo, aprox]
    _indice = {"leido": time.time(), "series": series}
    tmp = ARCHIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(_indice, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(ARCHIVO)


def _rehacer(leer, nota):
    global _rehaciendo
    try:
        _armar(leer, nota)
    except Exception as ex:  # se sigue con lo que había; se reintenta en la próxima búsqueda
        logging.warning("anime: no se pudieron actualizar las calificaciones: %r", ex)
    finally:
        _rehaciendo = False


def series_de(leer, nota, minimo):
    """{slug: [id, título, tipo, slug del tipo, …]} de las que tienen esa nota o más, de mejor a peor.

    `nota(slug)` devuelve la nota como número (0 si no tiene)."""
    global _indice, _rehaciendo
    with _lock:
        if _indice is None:
            try:
                _indice = json.loads(ARCHIVO.read_text())
            except (OSError, ValueError):
                _armar(leer, nota)  # la primera vez hay que esperarlo
        if time.time() - _indice["leido"] > REHACER and not _rehaciendo:
            _rehaciendo = True
            threading.Thread(target=_rehacer, args=(leer, nota), daemon=True).start()
        return {s: v for s, v in _indice["series"].items() if v[4] >= minimo}
