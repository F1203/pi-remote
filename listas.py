"""Listas personalizadas («Viendo», «Pendientes» y las que se creen) de los modos anime y pelis.

Cada modo guarda las suyas en su estado: e["listas"] = [{id, nombre, items: {slug: {id, title, img, url, fecha}}}].
"""

import time

INICIALES = (("viendo", "Viendo"), ("pendientes", "Pendientes"))
MAXIMO = 40


def asegurar(e):
    if "listas" not in e:
        e["listas"] = [{"id": i, "nombre": n, "items": {}} for i, n in INICIALES]


def _buscar(e, id_):
    return next((x for x in e["listas"] if x["id"] == id_), None)


def _item(q):
    return {"id": q.get("id", ""), "title": q.get("title", "")[:200], "img": q.get("img", "")[:400],
            "url": q.get("url", "")[:400], "fecha": time.time()}


def empezo(e, slug, q):
    """Se empezó a ver: pasa sola de «Pendientes» a «Viendo» (si esas listas siguen existiendo)."""
    viendo, pendientes = _buscar(e, "viendo"), _buscar(e, "pendientes")
    if viendo and slug not in viendo["items"]:
        viendo["items"][slug] = _item(q)
    if pendientes:
        pendientes["items"].pop(slug, None)


def termino(e, slug):
    """Ya se vio entera: sale de «Viendo» y de «Pendientes»."""
    for id_, _ in INICIALES:
        lista = _buscar(e, id_)
        if lista:
            lista["items"].pop(slug, None)


def guardar(e, q):
    """Acciones l-…: crear, renombrar, subir y borrar listas, y poner o sacar un título. False si no se pudo."""
    acc, slug = q.get("accion"), q.get("slug", "")
    nombre = " ".join(q.get("nombre", "").split())[:40]
    if acc == "l-nueva":
        if not nombre:
            return False
        lista = next((x for x in e["listas"] if x["nombre"].lower() == nombre.lower()), None)
        if not lista:
            if len(e["listas"]) >= MAXIMO:
                return False
            lista = {"id": f"l{time.time_ns() // 1000}", "nombre": nombre, "items": {}}
            e["listas"].append(lista)
        if slug:
            lista["items"][slug] = _item(q)
        return True
    lista = _buscar(e, q.get("lista"))
    if not lista:
        return False
    if acc == "l-item" and slug:
        if q.get("on") == "1":
            lista["items"].setdefault(slug, _item(q))
        else:
            lista["items"].pop(slug, None)
    elif acc == "l-nombre" and nombre:
        lista["nombre"] = nombre
    elif acc == "l-subir":
        i = e["listas"].index(lista)
        e["listas"].insert(max(0, i - 1), e["listas"].pop(i))
    elif acc == "l-borrar":
        e["listas"].remove(lista)
    else:
        return False
    return True
