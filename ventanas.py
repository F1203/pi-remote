"""Trae una ventana al frente en labwc, sin programas extra.

Habla directo el protocolo de Wayland `wlr-foreign-toplevel-management` (el que usa la barra de
tareas): lista las ventanas abiertas y activa la pedida, aunque esté minimizada o tapada por otra en
pantalla completa. Es bloqueante: desde asyncio, llamarlo con asyncio.to_thread.
"""
import os
import socket
import struct

MANAGER = "zwlr_foreign_toplevel_manager_v1"
MINIMIZED, ACTIVATED, FULLSCREEN = 1, 2, 3  # estados de una ventana en el protocolo


def _text(s):
    raw = s.encode() + b"\0"
    return struct.pack("=I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


def _read_text(data, at=0):
    n = struct.unpack_from("=I", data, at)[0]
    return data[at + 4:at + 4 + max(0, n - 1)].decode(errors="replace")


class _Wayland:
    def __init__(self):
        path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"),
                            os.environ.get("WAYLAND_DISPLAY", "wayland-0"))
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(2)
        self.sock.connect(path)
        self.last_id = 1  # 1 = wl_display
        self.globals = {}
        self.manager = None
        self.windows = {}  # id -> {"app", "states"}
        self.registry = self.new_id()
        self.send(1, 1, struct.pack("=I", self.registry))
        self.sync()

    def new_id(self):
        self.last_id += 1
        return self.last_id

    def send(self, obj, opcode, args=b""):
        self.sock.sendall(struct.pack("=II", obj, (8 + len(args)) << 16 | opcode) + args)

    def recv(self, n):
        out = b""
        while len(out) < n:
            part = self.sock.recv(n - len(out))
            if not part:
                raise ConnectionError("Wayland cerró la conexión")
            out += part
        return out

    def bind(self, interface, version=1):
        name, _ = self.globals[interface]
        obj = self.new_id()
        self.send(self.registry, 0, struct.pack("=I", name) + _text(interface) + struct.pack("=II", version, obj))
        return obj

    def sync(self):
        """Procesa todo lo que el compositor tenga para decir hasta ahora."""
        done = self.new_id()
        self.send(1, 0, struct.pack("=I", done))
        while True:
            obj, head = struct.unpack("=II", self.recv(8))
            opcode, data = head & 0xffff, self.recv((head >> 16) - 8)
            if obj == done:
                return
            if obj == 1 and opcode == 0:
                raise RuntimeError("Wayland: " + _read_text(data, 8))
            if obj == self.registry and opcode == 0:
                interface = _read_text(data, 4)
                self.globals[interface] = struct.unpack_from("=I", data)[0], interface
            elif obj == self.manager and opcode == 0:
                self.windows[struct.unpack("=I", data)[0]] = {"app": "", "states": ()}
            elif obj in self.windows:
                if opcode == 1:
                    self.windows[obj]["app"] = _read_text(data)
                elif opcode == 4:
                    n = struct.unpack_from("=I", data)[0]
                    self.windows[obj]["states"] = struct.unpack_from(f"={n // 4}I", data, 4)
                elif opcode == 6:
                    del self.windows[obj]


def is_open(app_id):
    """Si esa aplicación tiene alguna ventana abierta."""
    w = _Wayland()
    try:
        w.manager = w.bind(MANAGER)
        w.sync()
        return any(v["app"] == app_id for v in w.windows.values())
    finally:
        w.sock.close()


def fullscreen(app_id):
    """Pone en pantalla completa las ventanas de esa aplicación. Devuelve si ya lo estaban todas."""
    w = _Wayland()
    try:
        w.manager = w.bind(MANAGER, 2)  # set_fullscreen existe desde la versión 2
        w.sync()
        mine = {i: v for i, v in w.windows.items() if v["app"] == app_id}
        pending = [i for i, v in mine.items() if FULLSCREEN not in v["states"]]
        for i in pending:
            w.send(i, 8, struct.pack("=I", 0))  # set_fullscreen, en la pantalla donde esté
        w.sync()
        return bool(mine) and not pending
    finally:
        w.sock.close()


def bring_to_front(app_id):
    """Activa la ventana de esa aplicación. Devuelve False si no tiene ninguna abierta."""
    w = _Wayland()
    try:
        seat = w.bind("wl_seat")
        w.manager = w.bind(MANAGER)
        w.sync()
        mine = {i: v for i, v in w.windows.items() if v["app"] == app_id}
        if not mine:
            return False
        # Con varias: la que ya está en uso; si no, una que no esté minimizada
        win = max(mine, key=lambda i: (ACTIVATED in mine[i]["states"], MINIMIZED not in mine[i]["states"]))
        if ACTIVATED not in mine[win]["states"]:
            w.send(win, 3)  # unset_minimized
            w.send(win, 4, struct.pack("=I", seat))  # activate
            w.sync()
        return True
    finally:
        w.sock.close()
