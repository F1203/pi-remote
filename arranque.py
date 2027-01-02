#!/usr/bin/env python3
"""Al iniciar sesión: abre Brave y, un segundo después de que aparece, lo pone en pantalla completa.

Lo llama ~/.config/autostart/brave.desktop. No se usa --start-fullscreen porque Brave tomaba la
medida de la pantalla antes de que el escritorio terminara de armarse y quedaban franjas.
"""
import socket
import subprocess
import time

import ventanas

BRAVE = ["/usr/bin/brave-browser-stable", "--force-device-scale-factor=1.5"]
ESPERA = 1  # segundos entre que aparece la ventana y la pantalla completa


def esperar(listo, segundos):
    """Repite listo() hasta que dé verdadero o se acabe el tiempo."""
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        try:
            if listo():
                return True
        except (OSError, RuntimeError):
            pass
        time.sleep(0.2)
    return False


def servidor_listo():
    socket.create_connection(("127.0.0.1", 8080), 1).close()
    return True


if __name__ == "__main__":
    esperar(servidor_listo, 10)  # la página que se restaura la sirve pi-remote
    subprocess.Popen(BRAVE, start_new_session=True)
    if esperar(lambda: ventanas.is_open("brave-browser"), 30):
        time.sleep(ESPERA)
        esperar(lambda: ventanas.fullscreen("brave-browser"), 5)
