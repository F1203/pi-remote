"""Series que tienen varios géneros a la vez («y») y/o una calificación mínima (ver anime_notas.py).

animeav1 solo sabe buscar las que tienen cualquiera de los elegidos («o»), y sus listados no dicen los
géneros de cada serie. Acá se guarda qué series tiene cada género (anime-generos.json, se arma la
primera vez que se combina ese género y después solo se le suma lo nuevo) y se cruzan.
"""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ARCHIVO = Path(__file__).resolve().parent / "anime-generos.json"  # no va al repo (.gitignore)
ACTUALIZAR = 12 * 3600      # cada cuánto se buscan series nuevas de un género
REHACER = 30 * 24 * 3600    # cada cuánto se lee entero otra vez
POR_PAGINA = 20
TOPE = 1000                 # el sitio no muestra más de 1000 series por búsqueda
ANIOS = ((1900, 2005), (2006, 2012), (2013, 2017), (2018, 2021), (2022, 2100))
A_LA_VEZ = 6

_lock = threading.Lock()          # el índice
_lock_busquedas = threading.Lock()
_indice = None                    # género -> {leido, visto, series: {slug: [id, título, tipo, slug del tipo]}}
_busquedas = {}                   # búsqueda -> Cruce


def _paginas(leer, query, desde, hasta):
    with ThreadPoolExecutor(A_LA_VEZ) as ex:
        return list(ex.map(lambda p: leer(query + [("page", p)]), range(desde, hasta + 1)))


def _sumar(series, datos):
    """Agrega las series de una página; devuelve cuántas eran nuevas."""
    antes = len(series)
    for m in datos.get("results") or []:
        cat = m.get("category") or {}
        series[m["slug"]] = [m.get("id"), m.get("title"), cat.get("name"), cat.get("slug")]
    return len(series) - antes


def _leer_todo(leer, genero):
    series = {}
    base = [("genre", genero), ("order", "latest_added")]
    primera = leer(base)
    _sumar(series, primera)
    pag = primera.get("pagination") or {}
    total, paginas = pag.get("totalRecords", 0), pag.get("totalPages", 1)
    entero = total < TOPE
    # Si pasa del tope: lo último (incluye lo que todavía no tiene fecha) y el resto por años
    for d in _paginas(leer, base, 2, paginas if entero else 5):
        _sumar(series, d)
    for a, b in () if entero else ANIOS:
        q = base + [("minYear", a), ("maxYear", b)]
        d = leer(q)
        _sumar(series, d)
        for x in _paginas(leer, q, 2, (d.get("pagination") or {}).get("totalPages", 1)):
            _sumar(series, x)
    return series


def _guardar():
    tmp = ARCHIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(_indice, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(ARCHIVO)


def series_de(leer, genero):
    global _indice
    with _lock:
        if _indice is None:
            try:
                _indice = json.loads(ARCHIVO.read_text())
            except (OSError, ValueError):
                _indice = {}
        ahora = time.time()
        g = _indice.get(genero)
        if g and ahora - g["visto"] < ACTUALIZAR:
            return g["series"]
        try:
            if not g or ahora - g["leido"] > REHACER:
                g = {"leido": ahora, "visto": ahora, "series": _leer_todo(leer, genero)}
            else:
                series = dict(g["series"])  # otra copia: la anterior puede estar usándose
                for p in range(1, 51):
                    if not _sumar(series, leer([("genre", genero), ("order", "latest_added"), ("page", p)])):
                        break
                g = {"leido": g["leido"], "visto": ahora, "series": series}
        except OSError:
            if not g:
                raise
            return g["series"]  # sin conexión: con lo que se sabía
        if g["series"]:
            _indice[genero] = g
            _guardar()
        return g["series"]


def _con_estado(leer, series, estado):
    """Las que están en ese estado. En emisión y próximas son pocas; las demás están finalizadas."""
    grupos = {}
    for e in ("emision", "proximamente"):
        d = leer([("status", e)])
        grupos[e] = {}
        _sumar(grupos[e], d)
        for x in _paginas(leer, [("status", e)], 2, (d.get("pagination") or {}).get("totalPages", 1)):
            _sumar(grupos[e], x)
    if estado in grupos:
        return {s: v for s, v in series.items() if s in grupos[estado]}
    return {s: v for s, v in series.items() if not any(s in g for g in grupos.values())}


class Cruce:
    """Una búsqueda que el sitio no sabe hacer: varios géneros a la vez («y») y/o una calificación mínima.
    Se sabe de antemano qué series son; el sitio se recorre (a medida que se piden páginas) para darlas en
    el orden pedido."""

    def __init__(self, leer, generos, filtros, puntuadas, cualquiera):
        self.lock = threading.Lock()
        self.vence = time.time() + 1800
        self.leer = leer
        indices = {g: series_de(leer, g) for g in generos}
        if cualquiera:  # el sitio sí sabe buscar las que tienen alguno
            en_sitio = generos
            series = {s: v for i in indices.values() for s, v in i.items()}
        else:
            en_sitio = [min(generos, key=lambda g: len(indices[g]))] if generos else []
            series = {s: v for g in en_sitio for s, v in indices[g].items() if all(s in i for i in indices.values())}
        if puntuadas is not None:  # vienen de mejor a peor
            series = {s: v for s, v in puntuadas.items() if not generos or s in series}
        cat = filtros.get("category")
        if cat:
            series = {s: v for s, v in series.items() if v[3] == cat}
        if filtros.get("status") and series:
            series = _con_estado(leer, series, filtros["status"])
        orden = filtros.get("order")
        if orden == "title":
            series = dict(sorted(series.items(), key=lambda x: (x[1][1] or "").casefold()))
        elif orden == "latest_added":
            series = dict(sorted(series.items(), key=lambda x: -int(x[1][0] or 0)))
        self.comunes = series
        self.query = [*(("genre", g) for g in en_sitio), *filtros.items()]
        self.hallados, self.vistos = [], set()
        self.leidas, self.fin = 0, not self.comunes

    def _avanzar(self):
        for d in _paginas(self.leer, self.query, self.leidas + 1, self.leidas + A_LA_VEZ):
            self.leidas += 1
            for m in d.get("results") or []:
                if m["slug"] in self.comunes and m["slug"] not in self.vistos:
                    self.vistos.add(m["slug"])
                    self.hallados.append(m)
            if self.leidas >= (d.get("pagination") or {}).get("totalPages", 1):
                self.fin = True
                break
        if len(self.vistos) >= len(self.comunes):
            self.fin = True
        elif self.fin:  # las que quedaron después del tope del sitio, al final
            for s, v in self.comunes.items():
                if s not in self.vistos:
                    self.hallados.append({"id": v[0], "slug": s, "title": v[1], "category": {"name": v[2], "slug": v[3]}})

    def pagina(self, n):
        with self.lock:
            hasta = n * POR_PAGINA
            while len(self.hallados) < min(hasta, len(self.comunes)) and not self.fin:
                self._avanzar()
            total = len(self.comunes)
            return {"results": self.hallados[hasta - POR_PAGINA:hasta], "page": n,
                    "pages": max(1, -(-total // POR_PAGINA)), "total": total}


def buscar(leer, generos, filtros, pagina=1, minimo=0, puntuadas=None, cualquiera=False):
    """Una página de las series que tienen todos los géneros (o cualquiera de ellos) y, si se pide una
    calificación mínima, están en `puntuadas`. `leer(query)` trae una página del catálogo."""
    clave = json.dumps([sorted(generos), sorted(filtros.items()), minimo, cualquiera])
    with _lock_busquedas:
        c = _busquedas.get(clave)
        for k in [k for k, v in _busquedas.items() if v.vence < time.time()]:
            del _busquedas[k]
    if not c or c.vence < time.time():
        c = Cruce(leer, generos, filtros, puntuadas, cualquiera)
        with _lock_busquedas:
            _busquedas[clave] = c
    return c.pagina(pagina)
