#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Лира Студия для ПК: локальный сервер и браузерный редактор.

Запусти этот файл — откроется редактор Лиры с обучением ИИ и генератором кода.
Нужен только Python 3.8+ и интернет для первого запуска Pyodide.
"""
from __future__ import annotations

import argparse
import http.server
import socket
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, fmt, *args):
        pass


def free_port(start: int) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("не нашёл свободный порт")


def main() -> int:
    parser = argparse.ArgumentParser(description="Лира Студия для ПК")
    parser.add_argument("--port", type=int, default=8765, help="начальный порт")
    parser.add_argument("--no-browser", action="store_true", help="не открывать браузер")
    args = parser.parse_args()

    port = free_port(args.port)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{port}/docs/"
    print("Лира Студия запущена.")
    print("Открой в браузере:", url)
    print("Остановить: Ctrl+C или закрой это окно.")
    if not args.no_browser:
        webbrowser.open(url)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nОстановлено.")
    finally:
        server.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
