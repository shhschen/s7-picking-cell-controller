"""Phase 1 connectivity spike: a TCP echo server for fixed-length telegrams.

The PLC connects to this program as a TCP client (TSEND_C / TRCV_C). Every
telegram is exactly TELEGRAM_LEN characters; the server reads one whole
telegram and sends the same bytes back. Standard library only.

Usage:  python tools/spike_echo_server.py [port]
"""

import socket
import sys
from datetime import datetime

TELEGRAM_LEN = 48
DEFAULT_PORT = 2000


def log(message: str) -> None:
    print(f"{datetime.now():%H:%M:%S.%f}"[:-3], message, flush=True)


def read_exact(conn: socket.socket, length: int) -> bytes | None:
    """Read exactly `length` bytes, or return None if the peer closed."""
    data = b""
    while len(data) < length:
        chunk = conn.recv(length - len(data))
        if not chunk:
            return None
        data += chunk
    return data


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PORT
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("0.0.0.0", port))
        server.listen(1)
        log(f"Listening on port {port}, telegram length {TELEGRAM_LEN}")
        while True:
            conn, addr = server.accept()
            log(f"Client connected from {addr[0]}:{addr[1]}")
            with conn:
                while True:
                    telegram = read_exact(conn, TELEGRAM_LEN)
                    if telegram is None:
                        log("Client closed the connection")
                        break
                    log(f"RX {telegram!r}")
                    conn.sendall(telegram)
                    log("TX echoed")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Stopped")
