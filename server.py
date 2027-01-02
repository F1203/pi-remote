#!/usr/bin/env python3
"""Control remoto para la Raspberry Pi: trackpad, scroll, teclado y atajos de Brave desde el celular."""
import asyncio
import json
import logging
import logging.handlers
import re
import socket
import time
from http import HTTPStatus
from pathlib import Path

from evdev import AbsInfo, UInput, ecodes as e
from websockets.asyncio.server import serve, broadcast
from websockets.datastructures import Headers
from websockets.http11 import Response

import anime
import pelis
import youtube
import ventanas
import ble

PORT = 8080
BASE = Path(__file__).resolve().parent
WEB = BASE / "docs"  # la misma carpeta que publica GitHub Pages
ANIME = BASE / "anime"  # modo anime (pantalla para la tele, solo en la Pi)
YOUTUBE = BASE / "youtube"  # modo YouTube (igual, con la sesión de Brave)
CLAUDE_LAUNCHER = Path.home() / "Desktop" / "Claude-Code.desktop"  # botón de ⚙ en el celular
PELIS = BASE / "pelis"  # modo pelis (películas de Cinecalidad y otros)
MODS = {"ctrl": e.KEY_LEFTCTRL, "shift": e.KEY_LEFTSHIFT, "alt": e.KEY_LEFTALT, "logo": e.KEY_LEFTMETA}
# Nombres de tecla que manda la página -> códigos evdev (las letras no cambian de lugar en es/latam)
KEYS = {
    "space": e.KEY_SPACE, "Tab": e.KEY_TAB, "Return": e.KEY_ENTER, "BackSpace": e.KEY_BACKSPACE,
    "Escape": e.KEY_ESC, "Left": e.KEY_LEFT, "Right": e.KEY_RIGHT, "Up": e.KEY_UP, "Down": e.KEY_DOWN,
    "Home": e.KEY_HOME, "End": e.KEY_END, "Delete": e.KEY_DELETE,
    **{f"F{i}": getattr(e, f"KEY_F{i}") for i in range(1, 13)},
    **{c: getattr(e, f"KEY_{c.upper()}") for c in "abcdefghijklmnopqrstuvwxyz"},
    **{c: getattr(e, f"KEY_{c}") for c in "0123456789"}, ".": e.KEY_DOT, ",": e.KEY_COMMA,
}

clients = set()  # conexiones WebSocket del celular y, si hay Bluetooth, el enlace BLE
ble_link = None
last_click = {}  # último clic izquierdo pedido desde el celular: id, ws, time
key_lock = asyncio.Lock()

mouse = UInput(
    {
        e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
        e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL,
                   e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES],
    },
    name="pi-remote-mouse",
)
BUTTONS = {"l": e.BTN_LEFT, "r": e.BTN_RIGHT, "m": e.BTN_MIDDLE}
keyboard = UInput({e.EV_KEY: sorted(set(KEYS.values()) | set(MODS.values()))}, name="pi-remote-keyboard")
scroll_acc = {"v": 0.0, "h": 0.0}
# Brave/Chromium toma como doble clic dos clics a menos de 500 ms en el mismo lugar. El celular
# decide qué es doble toque (con el tiempo de sus ajustes); los clics sueltos se separan al menos
# este tiempo para que el sistema no los junte (pasa mucho con la latencia del Bluetooth).
DOUBLE_CLICK_GAP = 0.55
last_left = {"time": 0.0, "moved": True}


def move(dx, dy):
    if dx or dy:
        last_left["moved"] = True
    mouse.write(e.EV_REL, e.REL_X, int(dx))
    mouse.write(e.EV_REL, e.REL_Y, int(dy))
    mouse.syn()


def scroll(dx, dy):
    # 120 unidades hi-res = 1 "click" de rueda
    for axis, d, hi, lo in (("v", dy, e.REL_WHEEL_HI_RES, e.REL_WHEEL),
                            ("h", dx, e.REL_HWHEEL_HI_RES, e.REL_HWHEEL)):
        hi_val = int(d * 6)
        if not hi_val:
            continue
        mouse.write(e.EV_REL, hi, hi_val)
        scroll_acc[axis] += hi_val
        notches = int(scroll_acc[axis] / 120)
        if notches:
            mouse.write(e.EV_REL, lo, notches)
            scroll_acc[axis] -= notches * 120
    mouse.syn()


# Trackpad virtual: solo para el pellizco. Como libinput lo ve como un trackpad de notebook, el
# pellizco llega a Brave como gesto y hace el zoom "de celular" (agranda la vista alrededor del
# cursor sin reacomodar la página), no el zoom de Ctrl + rueda.
TP_W, TP_H = 4000, 2500  # unidades; 40 por mm = un trackpad de 10 x 6 cm
_tp_axis = lambda top: AbsInfo(0, 0, top, 0, 0, 40)
touchpad = UInput(
    {
        e.EV_KEY: [e.BTN_LEFT, e.BTN_TOUCH, e.BTN_TOOL_FINGER, e.BTN_TOOL_DOUBLETAP],
        e.EV_ABS: [(e.ABS_X, _tp_axis(TP_W)), (e.ABS_Y, _tp_axis(TP_H)),
                   (e.ABS_MT_SLOT, AbsInfo(0, 0, 1, 0, 0, 0)),
                   (e.ABS_MT_TRACKING_ID, AbsInfo(0, 0, 65535, 0, 0, 0)),
                   (e.ABS_MT_POSITION_X, _tp_axis(TP_W)), (e.ABS_MT_POSITION_Y, _tp_axis(TP_H))],
    },
    name="pi-remote-touchpad",
    input_props=[e.INPUT_PROP_POINTER, e.INPUT_PROP_BUTTONPAD],
)
# Mouse "absoluto" (como el de una máquina virtual): lleva el puntero directo a un punto de la
# pantalla. Lo usa el modo tele para hacer un clic real en el centro de un reproductor (hay
# reproductores que solo arrancan con un clic de verdad) y para esconder el puntero en la esquina.
ABS_MAX = 65535
abs_mouse = UInput(
    {e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT],
     e.EV_ABS: [(e.ABS_X, AbsInfo(0, 0, ABS_MAX, 0, 0, 0)), (e.ABS_Y, AbsInfo(0, 0, ABS_MAX, 0, 0, 0))]},
    name="pi-remote-abs",
)


pointer = {"parked": False}
abs_last = {"pos": None}  # puntero escondido en la esquina (se olvida al usar el trackpad)


async def park():
    """Esconde el puntero abajo a la derecha, donde queda prácticamente fuera de la pantalla."""
    if not pointer["parked"]:
        await abs_move(1, 1)


async def abs_move(fx, fy, click=False):
    """fx, fy: fracción de la pantalla (0..1). click: clic izquierdo ahí."""
    pointer["parked"] = fx >= 1 and fy >= 1 and not click
    x, y = int(min(max(fx, 0), 1) * ABS_MAX), int(min(max(fy, 0), 1) * ABS_MAX)
    # El kernel descarta una posición igual a la última de este dispositivo (aunque el puntero se
    # haya movido con el trackpad): cambiarla en 1 unidad, que en la pantalla es el mismo punto
    if (x, y) == abs_last["pos"]:
        x, y = (x - 1 if x else x + 1), (y - 1 if y else y + 1)
    abs_last["pos"] = (x, y)
    abs_mouse.write(e.EV_ABS, e.ABS_X, x)
    abs_mouse.write(e.EV_ABS, e.ABS_Y, y)
    abs_mouse.syn()
    if click:
        await asyncio.sleep(0.05)
        abs_mouse.write(e.EV_KEY, e.BTN_LEFT, 1)
        abs_mouse.syn()
        await asyncio.sleep(0.03)
        abs_mouse.write(e.EV_KEY, e.BTN_LEFT, 0)
        abs_mouse.syn()


PINCH_D0 = 300  # media separación inicial de los dedos virtuales (deja lugar para agrandar ~6 veces)
pinch = {"on": False, "tid": 0, "t0": 0.0, "watchdog": None}


def _tp_write(half):
    """Dos dedos en el centro del trackpad separados 2*half; None = levantarlos."""
    cx, cy = TP_W // 2, TP_H // 2
    for slot, sign in ((0, -1), (1, 1)):
        touchpad.write(e.EV_ABS, e.ABS_MT_SLOT, slot)
        if half is None:
            touchpad.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, -1)
            continue
        if not pinch["on"]:
            pinch["tid"] = (pinch["tid"] + 1) % 65000
            touchpad.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, pinch["tid"])
        touchpad.write(e.EV_ABS, e.ABS_MT_POSITION_X, cx + sign * half)
        touchpad.write(e.EV_ABS, e.ABS_MT_POSITION_Y, cy)
    if half is not None:
        touchpad.write(e.EV_ABS, e.ABS_X, cx - half)
        touchpad.write(e.EV_ABS, e.ABS_Y, cy)
    touchpad.write(e.EV_KEY, e.BTN_TOUCH, 0 if half is None else 1)
    touchpad.write(e.EV_KEY, e.BTN_TOOL_DOUBLETAP, 0 if half is None else 1)
    touchpad.syn()


def _pinch_watchdog():
    # Si se pierde el aviso de fin (se cortó el Bluetooth), no dejar los dedos virtuales apoyados
    pinch["watchdog"] = asyncio.get_running_loop().call_later(2, lambda: asyncio.ensure_future(pinch_end()))


async def pinch_begin():
    if pinch["on"]:
        await pinch_end()
    _tp_write(PINCH_D0)
    pinch.update(on=True, t0=time.monotonic())
    _pinch_watchdog()


def pinch_update(scale):
    if not pinch["on"]:
        return
    pinch["watchdog"].cancel()
    _tp_write(int(min(max(PINCH_D0 * scale, 40), TP_W // 2 - 10)))
    _pinch_watchdog()


async def pinch_end():
    if not pinch["on"]:
        return
    pinch["watchdog"].cancel()
    # Dos dedos que se apoyan y se levantan rápido son un "toque con 2" = clic derecho: evitarlo
    wait = pinch["t0"] + 0.3 - time.monotonic()
    if wait > 0:
        await asyncio.sleep(wait)
    _tp_write(None)
    pinch["on"] = False


def button(b, down):
    mouse.write(e.EV_KEY, BUTTONS[b], 1 if down else 0)
    mouse.syn()


async def run(*args):
    async with key_lock:
        proc = await asyncio.create_subprocess_exec(*args)
        return await proc.wait()


async def send_volume(client):
    """Le cuenta al celular el volumen actual (para la rueda). wpctl dice «Volume: 0.70 [MUTED]»."""
    proc = await asyncio.create_subprocess_exec(
        "wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@", stdout=asyncio.subprocess.PIPE)
    out = (await proc.communicate())[0].decode().split()
    if len(out) >= 2:
        await client.send(json.dumps({"t": "volst", "v": round(float(out[1]) * 100), "muted": "[MUTED]" in out}))


volume_lock = asyncio.Lock()  # que reaplicar el volumen no pise un giro de la rueda


async def reapply_volume():
    """Vuelve a aplicar el volumen que PipeWire ya informa. Al encender la Pi puede decir 50 % y sonar
    al 100 % hasta el primer cambio; como fijar el mismo valor podría no contar como cambio, se
    mueve 1 % y se vuelve. No toca el silencio."""
    async with volume_lock:
        out = (await output(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])).split()
        if len(out) < 2:
            return
        v = float(out[1])
        await run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v - 0.01 if v >= 0.01 else 0.01:.2f}")
        await run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v:.2f}")
        logging.info("volumen reaplicado: %d %%", round(v * 100))


def sound_open():
    """¿Hay alguna salida de sonido abierta? (ALSA la cierra unos segundos después de pausar)"""
    return any(f.read_text().strip() != "closed"
               for f in Path("/proc/asound").glob("card*/pcm*p/sub*/status"))


async def watch_sound():
    """Reaplica el volumen cuando aparece la salida al encender y cada vez que empieza a sonar algo."""
    ready = was_open = False
    while True:
        try:
            if not ready:
                ready = "alsa_output" in await output(["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"])
                if ready:
                    await reapply_volume()
            is_open = sound_open()
            if is_open and not was_open:
                await reapply_volume()
            was_open = is_open
        except Exception as ex:  # no cortar la vigilancia por un error suelto
            logging.warning("no pude reaplicar el volumen: %s", ex)
        await asyncio.sleep(0.3 if ready else 1)


def press_key(key, mods=()):
    # Teclado virtual real: más confiable que wtype para atajos (no cambia el keymap)
    code = KEYS[key]
    mods = [MODS[m] for m in mods if m in MODS]
    for m in mods:
        keyboard.write(e.EV_KEY, m, 1)
    keyboard.syn()
    keyboard.write(e.EV_KEY, code, 1)
    keyboard.syn()
    keyboard.write(e.EV_KEY, code, 0)
    keyboard.syn()
    for m in reversed(mods):
        keyboard.write(e.EV_KEY, m, 0)
    keyboard.syn()


# Caracteres que el teclado virtual puede escribir directo con la distribución latam (sin wtype)
DIRECT = {" ": ("space", ()), ".": (".", ()), ",": (",", ())}
DIRECT.update({c: (c, ()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
DIRECT.update({c.upper(): (c, ("shift",)) for c in "abcdefghijklmnopqrstuvwxyz"})


async def wtype_text(text, backspaces):
    # wtype arma un teclado temporal y le da al primer carácter el código físico 1 (= Escape).
    # Brave, para lo que no es letra o número, mira la tecla física: un espacio o un punto le
    # llegaban como Escape y deshacía lo escrito en la barra de direcciones. Por eso lo común se
    # escribe con el teclado virtual real y wtype queda solo para tildes, ñ y símbolos.
    async with key_lock:
        for _ in range(backspaces):
            press_key("BackSpace")
        chunk = ""
        for ch in text + "\0":
            if ch in DIRECT or ch == "\0":
                if chunk:
                    await asyncio.sleep(0.02)  # que el compositor procese antes lo del teclado virtual
                    # Shift_L ocupa el código 1 (Escape) para que ningún carácter real caiga ahí
                    proc = await asyncio.create_subprocess_exec(
                        "wtype", "-P", "Shift_L", "-p", "Shift_L", "--", chunk)
                    await proc.wait()
                    chunk = ""
                if ch != "\0":
                    key, mods = DIRECT[ch]
                    press_key(key, mods)
            else:
                chunk += ch


async def output(text):
    proc = await asyncio.create_subprocess_exec(*text, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.DEVNULL)
    out, _ = await proc.communicate()
    return out.decode()


asleep = False
screen_log = logging.getLogger("pantalla")  # también a un archivo: el log del sistema se borra al reiniciar
SCREEN_LOG_FILE = Path.home() / ".local/state/pi-remote/pantalla.log"
screen_lock = asyncio.Lock()  # prender/habilitar la pantalla de a uno


def send_to(targets, text):
    """Como broadcast(), pero también entiende el enlace Bluetooth."""
    targets = list(targets)
    if ble_link in targets:
        targets.remove(ble_link)
        asyncio.get_running_loop().create_task(ble_link.send(text))
    broadcast(targets, text)


def send_all(text):
    send_to(clients, text)


async def go_to_sleep():
    """Modo reposo: pausa lo que se esté reproduciendo (MPRIS) y apaga la señal de la pantalla."""
    global asleep
    names = await output(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                          "--object-path", "/org/freedesktop/DBus",
                          "--method", "org.freedesktop.DBus.ListNames"])
    for name in re.findall(r"org\.mpris\.MediaPlayer2\.[\w.\-]+", names):
        await output(["gdbus", "call", "--session", "--dest", name, "--object-path",
                      "/org/mpris/MediaPlayer2", "--method", "org.mpris.MediaPlayer2.Player.Pause"])
    screen_log.info("reposo: apagando la pantalla")
    await run("wlopm", "--off", "*")
    asleep = True
    send_all(json.dumps({"t": "sleep", "on": True}))


async def list_outputs():
    """Salidas reales (sin NOOP-1, la de mentira que labwc crea cuando no queda ninguna conectada)."""
    try:
        outs = json.loads(await output(["wlr-randr", "--json"]) or "[]")
    except ValueError:
        return []
    return [o for o in outs if not o["name"].startswith("NOOP")]


async def enable_output(o):
    """Habilita una salida que labwc dejó deshabilitada. Pasa si la tele se apagó (o desenchufó) en
    reposo: al volver, la salida está conectada pero sin modo, y `wlopm --on` no la prende."""
    modes = o.get("modes", [])
    best = next((md for md in modes if md.get("preferred")), modes[0] if modes else None)
    mode = ["--mode", f"{best['width']}x{best['height']}@{best['refresh']:.6f}Hz"] if best else []
    await run("wlr-randr", "--output", o["name"], "--on", *mode, "--pos", "0,0")
    ok = any(x["name"] == o["name"] and x.get("enabled") for x in await list_outputs())
    screen_log.info("salida %s deshabilitada: %s", o["name"], "habilitada" if ok else "no se pudo habilitar")


def tv_without_signal():
    """Mirada barata al kernel: ¿hay una pantalla conectada y ninguna recibiendo señal?"""
    connected = [c for c in Path("/sys/class/drm").glob("card*-*/status")
                 if c.read_text().strip() == "connected"]
    return bool(connected) and all((c.parent / "enabled").read_text().strip() == "disabled"
                                   for c in connected)


def kernel_screen_state():
    return ", ".join(f"{c.name.split('-', 1)[1]} {(c / 'status').read_text().strip()}/"
                     f"{(c / 'enabled').read_text().strip()}"
                     for c in sorted(Path("/sys/class/drm").glob("card*-HDMI*")))


async def watch_outputs():
    """Si la pantalla se pidió prender cuando la tele todavía estaba apagada, la habilita cuando
    aparece. En reposo no hace nada: ahí la prende wake()."""
    last = None
    while True:
        await asyncio.sleep(3)
        try:
            state = kernel_screen_state()
            if state != last:
                screen_log.info("kernel: %s (reposo: %s)", state, asleep)
                last = state
            if asleep or not tv_without_signal():
                continue
            async with screen_lock:
                outs = await list_outputs()
                if not asleep and outs and not any(o.get("enabled") for o in outs):
                    await enable_output(outs[0])
        except Exception as ex:  # no cortar la vigilancia por un error suelto
            logging.warning("no pude revisar la pantalla: %s", ex)


async def resync_outputs():
    """Vuelve a mandar la señal HDMI (modeset completo). Si la tele se apagó y se volvió a prender
    mientras la pantalla estaba en reposo, `wlopm --on` solo no alcanza: la Pi queda «prendida» pero
    la tele no recibe imagen. Cambiar a otro refresco de la misma resolución y volver lo arregla sin
    tocar las ventanas (mismo tamaño); si no hay otro refresco, se apaga y prende la salida."""
    outs = await list_outputs()
    if outs and not any(o.get("enabled") for o in outs):
        await enable_output(outs[0])
        return
    for o in outs:
        if not o.get("enabled"):
            continue
        name = o["name"]
        modes = o.get("modes", [])
        cur = next((md for md in modes if md.get("current")), None)
        if not cur:
            continue
        fmt = lambda md: f"{md['width']}x{md['height']}@{md['refresh']:.6f}Hz"
        alt = next((md for md in modes if md["width"] == cur["width"] and md["height"] == cur["height"]
                    and abs(md["refresh"] - cur["refresh"]) > 0.01), None)
        if alt:
            await run("wlr-randr", "--output", name, "--mode", fmt(alt))
            await run("wlr-randr", "--output", name, "--mode", fmt(cur))
        else:
            await run("wlr-randr", "--output", name, "--off")
            await run("wlr-randr", "--output", name, "--on", "--mode", fmt(cur))
        screen_log.info("señal de %s reenviada (%s)", name, fmt(cur))


async def wake(force=False):
    """force: el celular pidió prender la pantalla a propósito (botón del reposo): reenviar la señal
    aunque el servidor crea que ya estaba prendida."""
    global asleep
    if asleep or force:
        asleep = False
        screen_log.info("prendiendo la pantalla; kernel: %s", kernel_screen_state())
        async with screen_lock:
            await run("wlopm", "--on", "*")
            await resync_outputs()
        screen_log.info("después de prender; kernel: %s; salidas: %s", kernel_screen_state(),
                        [(o["name"], o.get("enabled")) for o in await list_outputs()])
        send_all(json.dumps({"t": "sleep", "on": False}))


extensions = set()  # conexiones de la extensión de Brave (/ext)
seek_waiters = {}  # id -> Future con la respuesta de la extensión
seek_seq = 0


async def mpris_seek(seconds):
    """Respaldo fuera de Brave: adelanta los reproductores MPRIS que estén reproduciendo."""
    names = await output(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                          "--object-path", "/org/freedesktop/DBus",
                          "--method", "org.freedesktop.DBus.ListNames"])
    done = False
    for name in re.findall(r"org\.mpris\.MediaPlayer2\.[\w.\-]+", names):
        status = await output(["gdbus", "call", "--session", "--dest", name, "--object-path",
                               "/org/mpris/MediaPlayer2", "--method", "org.freedesktop.DBus.Properties.Get",
                               "org.mpris.MediaPlayer2.Player", "PlaybackStatus"])
        if "Playing" in status:
            await output(["gdbus", "call", "--session", "--dest", name, "--object-path",
                          "/org/mpris/MediaPlayer2", "--method", "org.mpris.MediaPlayer2.Player.Seek",
                          str(int(seconds * 1_000_000))])
            done = True
    return done


async def ask_extension(msg):
    """Manda una orden a la extensión de Brave y devuelve su respuesta (None si nadie responde)."""
    global seek_seq
    for ext in list(extensions):
        seek_seq += 1
        fut = asyncio.get_running_loop().create_future()
        seek_waiters[seek_seq] = fut
        try:
            await ext.send(json.dumps({**msg, "id": seek_seq}))
            res = await asyncio.wait_for(fut, 4 if msg.get("t") == "nav" else 2)
            if res.get("ok"):
                return res
        except Exception as ex:
            logging.warning("extensión no respondió a %s: %s", msg.get("t"), ex)
        finally:
            seek_waiters.pop(seek_seq, None)
    return None


async def seek(seconds):
    """Adelanta el video: primero en la pestaña activa de Brave (vía extensión), si no por MPRIS.
    Devuelve la respuesta para el celular; la extensión agrega dónde quedó (pos) y cuánto dura (dur)."""
    res = await ask_extension({"t": "seek", "s": seconds})
    if res:
        return {"ok": True, **{k: round(res[k], 1) for k in ("pos", "dur") if k in res}}
    return {"ok": await mpris_seek(seconds)}


# Modo tele: si la extensión no responde, al menos teclas parecidas
NAV_KEYS = {"up": ("Up", ()), "down": ("Down", ()), "left": ("Left", ()), "right": ("Right", ()),
            "ok": ("Return", ()), "back": ("Left", ("alt",)), "search": ("l", ("ctrl",)),
            "play": ("space", ()), "rw5": ("Left", ()), "ff5": ("Right", ()), "cc": ("c", ()), "full": ("f", ())}
NAV_ACTIONS = set(NAV_KEYS) | {"home", "subs", "horario", "catalogo", "anime", "lista", "menu", "youtube", "canales", "historial", "pelis", "favoritos", "generos", "next"}
tv_state = {"watch": False, "site": ""}  # si la pestaña activa de Brave es un video de YouTube (lo avisa la extensión)


APPS = {"anime", "pelis", "youtube"}  # botones del celular que abren estas pantallas en Brave


async def open_browser(url):
    """Abre la dirección en Brave (lo arranca si está cerrado), fuera de este servicio para que no
    se cierre al reiniciarlo."""
    await run("systemd-run", "--user", "--collect", "--quiet",
              "/usr/bin/brave-browser-stable", "--force-device-scale-factor=1.5", url)


async def open_claude():
    """Abre el lanzador de Claude Code del escritorio, fuera de este servicio (ExitType=cgroup: la
    terminal sigue viva aunque gio termine enseguida)."""
    if not CLAUDE_LAUNCHER.exists():
        logging.warning("no está el lanzador %s", CLAUDE_LAUNCHER)
        return False
    return await run("systemd-run", "--user", "--collect", "--quiet", "--property=ExitType=cgroup",
                     "/usr/bin/gio", "launch", str(CLAUDE_LAUNCHER)) == 0


async def open_app(name):
    """Anime, Pelis y YouTube: traer Brave al frente, esté lo que esté en pantalla, y abrir esa página."""
    try:
        front = await asyncio.to_thread(ventanas.bring_to_front, "brave-browser")
    except Exception as ex:
        logging.warning("no se pudo traer Brave al frente: %s", ex)
        front = bool(extensions)
    if front:
        await asyncio.sleep(0.15)  # que la extensión se entere de qué ventana quedó activa
        if await ask_extension({"t": "nav", "a": name}):
            return
    await open_browser(f"http://127.0.0.1:{PORT}/{name}/")


async def nav(action):
    """Cruceta del modo tele. Devuelve si quedó enfocado un campo de texto (para abrir el teclado)."""
    if action in APPS:
        await open_app(action)
        return False
    res = await ask_extension({"t": "nav", "a": action})
    if res:
        if res.get("key") in KEYS:  # p. ej. "f" en YouTube: la pantalla completa necesita una tecla real
            async with key_lock:
                press_key(res["key"])
        return bool(res.get("editable"))
    if action in NAV_KEYS:
        key, mods = NAV_KEYS[action]
        async with key_lock:
            press_key(key, mods)
    return action == "search"


async def handle_extension(ws):
    extensions.add(ws)
    logging.info("extensión de Brave conectada")
    try:
        async for raw in ws:
            m = json.loads(raw)
            if m.get("t") == "key" and m.get("k") in ("f",):  # modo tele: pantalla completa de YouTube
                async with key_lock:
                    press_key(m["k"])
            elif m.get("t") == "mouse":  # modo tele: mover el puntero (y hacer clic) en un punto
                await wake()
                await abs_move(float(m.get("fx", 1)), float(m.get("fy", 1)), bool(m.get("click")))
                if m.get("park"):  # lugar elegido para esconder el puntero (p. ej. el centro de un video)
                    pointer["parked"] = True
            elif m.get("t") == "tvstate":
                tv_state["watch"] = bool(m.get("watch"))
                tv_state["site"] = str(m.get("site", ""))
                send_all(json.dumps({"t": "tv", **tv_state}))
            elif m.get("t") in ("seekres", "navres"):
                fut = seek_waiters.get(m.get("id"))
                if fut and not fut.done():
                    fut.set_result(m)
    finally:
        extensions.discard(ws)


async def keep_extension_alive():
    # Brave suspende el service worker de la extensión si pasan 30 s sin mensajes
    while True:
        await asyncio.sleep(20)
        broadcast(extensions, json.dumps({"t": "ping"}))


async def handle(ws):
    if ws.request.path == "/ext":
        return await handle_extension(ws)
    clients.add(ws)
    await ws.send(json.dumps({"t": "sleep", "on": asleep, **tv_state}))
    try:
        async for raw in ws:
            try:
                m = json.loads(raw)
                if m.get("t") == "hb":  # latido del celular: responder sin despertar la pantalla
                    await ws.send('{"t":"hb"}')
                    continue
                await dispatch(m, ws)
            except Exception as ex:  # un mensaje malo no debe tirar la conexión
                logging.warning("mensaje inválido %r: %s", raw, ex)
    finally:
        clients.discard(ws)


async def dispatch(m, client):
    """Ejecuta un mensaje del celular. client tiene send() (WebSocket o enlace Bluetooth)."""
    t = m.get("t")
    if t == "hb":
        return
    if t == "poweroff":
        logging.info("apagando la Raspberry Pi por pedido del celular")
        await run("systemctl", "poweroff")
        return
    if t == "reboot":
        logging.info("reiniciando la Raspberry Pi por pedido del celular")
        await run("systemctl", "reboot")
        return
    if t == "sleep":
        await go_to_sleep()
        return
    await wake(force=(t == "wake"))  # cualquier otra acción despierta la pantalla
    if t == "wake":
        return
    if t == "m":
        pointer["parked"] = False
        move(m["x"], m["y"])
    elif t == "park":  # el celular pasó a modo tele
        await park()
    elif t == "s":
        scroll(m.get("x", 0), m.get("y", 0))
    elif t == "pz":
        pointer["parked"] = False  # pellizco: p = "b" (empieza) / "e" (termina)
        await (pinch_begin() if m.get("p") == "b" else pinch_end())
    elif t == "pu":  # pellizco: s = separación actual / separación al empezar
        pinch_update(float(m.get("s", 1)))
    elif t == "c":
        if m.get("b", "l") == "l":
            # rep: toque seguido del anterior (doble/triple clic). Si no, que no se junte con el anterior.
            if not m.get("rep") and not last_left["moved"]:
                wait = last_left["time"] + DOUBLE_CLICK_GAP - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
            last_left.update(time=time.monotonic(), moved=False)
            if "id" in m:
                last_click.update(id=m["id"], ws=client, time=time.monotonic())
        button(m.get("b", "l"), True)
        button(m.get("b", "l"), False)
    elif t == "d":
        button(m.get("b", "l"), bool(m.get("down")))
    elif t == "k":
        async with key_lock:  # respetar el orden respecto al texto que escribe wtype
            press_key(str(m["k"]), m.get("mods", []))
    elif t == "txt":
        await wtype_text(str(m.get("s", "")), int(m.get("bs", 0)))
    elif t == "vol":
        # v = volumen en % (rueda), d = un paso de 5 % (páginas viejas); sin nada, solo informa cuánto hay
        level = None
        if "v" in m:
            level = f"{min(100, max(0, int(m['v'])))}%"
        elif "d" in m:
            level = "5%+" if m["d"] > 0 else "5%-"
        if level:
            async with volume_lock:
                await run("wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", level)
        await send_volume(client)
    elif t == "seek":
        res = await seek(float(m.get("s", 85)))
        # w = viene de la rueda; n = cuánto llevaba girado al mandarlo (vuelve igual)
        await client.send(json.dumps({"t": "seekres", **res, "w": bool(m.get("w")), "n": m.get("n", 0)}))
    elif t == "nav":  # modo tele: up/down/left/right/ok/back/home/search
        a = str(m.get("a", ""))
        if a in NAV_ACTIONS:
            await park()  # usando la cruceta el puntero no hace falta
            editable = await nav(a)
            await client.send(json.dumps({"t": "navres", "a": a, "editable": editable}))
    elif t == "claude":  # ⚙ → abrir Claude Code en la pantalla de la Pi
        await client.send(json.dumps({"t": "clauderes", "ok": await open_claude()}))
    elif t == "mute":
        await run("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle")
        await send_volume(client)


STATIC = {
    "index.html": "text/html; charset=utf-8",
    "tele.html": "text/html; charset=utf-8",
    "manifest-tele.webmanifest": "application/manifest+json",
    "manifest.webmanifest": "application/manifest+json",
    "sw.js": "text/javascript",
    "icon-192.png": "image/png",
    "icon-512.png": "image/png",
}


def http_response(status, body, ctype):
    body = body if isinstance(body, bytes) else body.encode()
    headers = Headers([
        ("Content-Type", ctype),
        ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"),
        ("Access-Control-Allow-Origin", "*"),
    ])
    return Response(status.value, status.phrase, headers, body)


ANIME_TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
               ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}


APPS = {"anime": (ANIME, anime.api), "youtube": (YOUTUBE, youtube.api), "pelis": (PELIS, pelis.api)}


async def app_request(app, path, query):
    """Modo anime / modo YouTube: la pantalla (anime/, youtube/) y sus datos (/<app>/api/...)."""
    carpeta, api = APPS[app]
    base = f"/{app}/"
    if path in (f"/{app}", base):
        path = base + "index.html"
    if path.startswith(base + "api/"):
        status, data = await asyncio.to_thread(api, path[len(base + "api/"):], query)
        return http_response(HTTPStatus(status), json.dumps(data, ensure_ascii=False), "application/json")
    name = path[len(base):]
    f = carpeta / name
    if "/" not in name and f.suffix in ANIME_TIPOS and f.is_file():
        return http_response(HTTPStatus.OK, f.read_bytes(), ANIME_TIPOS[f.suffix])
    return http_response(HTTPStatus.NOT_FOUND, "not found", "text/plain")


async def process_request(connection, request):
    path, _, query = request.path.partition("?")
    if path in ("/ws", "/ext"):
        return None
    app = path.strip("/").split("/")[0]
    if app in APPS:
        return await app_request(app, path, query)
    if path == "/focus":
        # La extensión de Brave informa, tras cada clic, si quedó enfocado un campo de texto.
        # Solo se reenvía si responde a un clic reciente hecho desde el celular.
        editable = "editable=1" in query
        logging.info("extensión: clic -> editable=%s", editable)
        ws = last_click.get("ws")
        if ws in clients and time.monotonic() - last_click["time"] < 1.5:
            send_to([ws], json.dumps({"t": "clickres", "id": last_click["id"], "editable": editable}))
            last_click.clear()
        return http_response(HTTPStatus.OK, "ok", "text/plain")
    name = "index.html" if path == "/" else path.lstrip("/")
    if name in STATIC:
        return http_response(HTTPStatus.OK, (WEB / name).read_bytes(), STATIC[name])
    return http_response(HTTPStatus.NOT_FOUND, "not found", "text/plain")


def local_ips():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


async def start_ble():
    global ble_link
    link = ble.BleLink(on_message=lambda m: dispatch(m, link),
                       hello=lambda: json.dumps({"t": "sleep", "on": asleep, **tv_state}),
                       on_pairing=wake_for_pairing)
    clients.add(link)
    ble_link = link
    try:
        await link.start()
    except Exception as ex:  # sin Bluetooth el control por WiFi sigue andando
        logging.warning("Bluetooth no disponible: %s", ex)
        clients.discard(link)
        ble_link = None


async def wake_for_pairing():
    # El código de emparejamiento se muestra en la pantalla: encenderla si estaba en reposo
    if asleep:
        await wake()


async def main():
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("websockets").setLevel(logging.WARNING)
    SCREEN_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fh = logging.handlers.RotatingFileHandler(SCREEN_LOG_FILE, maxBytes=200_000, backupCount=1, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    screen_log.addHandler(fh)
    screen_log.info("--- servidor iniciado")
    async with serve(handle, "0.0.0.0", PORT, process_request=process_request,
                     ping_interval=10, compression=None) as server:
        print(f"Pi Remote en http://{local_ips()}:{PORT}  o  http://{socket.gethostname()}.local:{PORT}",
              flush=True)
        asyncio.create_task(keep_extension_alive())
        asyncio.create_task(watch_outputs())
        asyncio.create_task(watch_sound())
        asyncio.create_task(start_ble())
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
