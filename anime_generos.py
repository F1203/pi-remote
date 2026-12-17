"""Series que tienen varios géneros a la vez («y»).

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


class Cruce:
    """Una búsqueda «y»: recorre el género con menos series, en el orden pedido, y deja pasar las que
    están en los demás. Lee del sitio a medida que se piden páginas."""

    def __init__(self, leer, generos, filtros):
        self.lock = threading.Lock()
        self.vence = time.time() + 1800
        self.leer = leer
        indices = {g: series_de(leer, g) for g in generos}
        self.base = min(generos, key=lambda g: len(indices[g]))
        self.comunes = {s: v for s, v in indices[self.base].items() if all(s in i for i in indices.values())}
        cat = filtros.get("category")
        if cat:
            self.comunes = {s: v for s, v in self.comunes.items() if v[3] == cat}
        self.con_estado = bool(filtros.get("status"))  # el índice no sabe el estado: lo filtra el sitio
        self.query = [("genre", self.base), *filtros.items()]
        self.hallados, self.vistos = [], set()
        self.leidas, self.fin = 0, not self.comunes

    def _avanzar(self):
        for d in _paginas(self.leer, self.query, self.leidas + 1, self.leidas + 4):
            self.leidas += 1
            for m in d.get("results") or []:
                if m["slug"] in self.comunes and m["slug"] not in self.vistos:
                    self.vistos.add(m["slug"])
                    self.hallados.append(m)
            if self.leidas >= (d.get("pagination") or {}).get("totalPages", 1):
                self.fin = True
                break
        if not self.con_estado:
            if len(self.vistos) >= len(self.comunes):
                self.fin = True
            elif self.fin:  # las que quedaron después del tope del sitio, al final
                for s, (id_, titulo, cat, cat_slug) in self.comunes.items():
                    if s not in self.vistos:
                        self.hallados.append({"id": id_, "slug": s, "title": titulo, "category": {"name": cat, "slug": cat_slug}})

    def pagina(self, n):
        with self.lock:
            hasta = n * POR_PAGINA
            while len(self.hallados) <= hasta and not self.fin:
                self._avanzar()
            mas = len(self.hallados) > hasta
            total = len(self.hallados) if self.fin else None if self.con_estado else len(self.comunes)
            return {"results": self.hallados[hasta - POR_PAGINA:hasta], "page": n, "pages": n + 1 if mas else n, "total": total}


def buscar(leer, generos, filtros, pagina=1):
    """Una página de las series que tienen todos los géneros. `leer(query)` trae una página del catálogo."""
    clave = json.dumps([sorted(generos), sorted(filtros.items())])
    with _lock_busquedas:
        c = _busquedas.get(clave)
        for k in [k for k, v in _busquedas.items() if v.vence < time.time()]:
            del _busquedas[k]
    if not c or c.vence < time.time():
        c = Cruce(leer, generos, filtros)
        with _lock_busquedas:
            _busquedas[clave] = c
    return c.pagina(pagina)
