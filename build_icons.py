#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Рисует простые PNG-иконки для PWA без внешних зависимостей."""
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "docs"


def lerp(a, b, t):
    return int(a + (b - a) * t)


def rounded(x, y, size, radius):
    if x < radius and y < radius:
        return (x - radius) ** 2 + (y - radius) ** 2 <= radius ** 2
    if x >= size - radius and y < radius:
        return (x - (size - radius - 1)) ** 2 + (y - radius) ** 2 <= radius ** 2
    if x < radius and y >= size - radius:
        return (x - radius) ** 2 + (y - (size - radius - 1)) ** 2 <= radius ** 2
    if x >= size - radius and y >= size - radius:
        return (x - (size - radius - 1)) ** 2 + (y - (size - radius - 1)) ** 2 <= radius ** 2
    return True


def in_letter(x, y, s):
    # Левая наклонная нога
    if 0.27 * s <= y <= 0.73 * s:
        left = 0.27 * s + (0.73 * s - y) * 0.18
        if left <= x <= left + 0.10 * s:
            return True
    # Верхняя перекладина
    if 0.27 * s <= y <= 0.37 * s and 0.39 * s <= x <= 0.73 * s:
        return True
    # Правая стойка
    if 0.37 * s <= y <= 0.73 * s and 0.63 * s <= x <= 0.73 * s:
        return True
    return False


def pixel(x, y, s):
    if not rounded(x, y, s, int(s * 0.19)):
        return (0, 0, 0, 0)
    t = y / max(1, s - 1)
    bg = (lerp(11, 27, t), lerp(17, 36, t), lerp(32, 80, t), 255)
    if in_letter(x, y, s):
        u = (x + y) / (2 * s)
        return (lerp(103, 167, u), lerp(232, 139, u), lerp(249, 250, u), 255)
    # Лёгкое свечение вокруг буквы
    if 0.23 * s <= x <= 0.77 * s and 0.23 * s <= y <= 0.77 * s:
        return (bg[0] + 3, bg[1] + 5, bg[2] + 10, 255)
    return bg


def write_png(path, size):
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            row.extend(pixel(x, y, size))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for size in (192, 512):
        path = OUT / f"icon-{size}.png"
        write_png(path, size)
        print(f"записано: {path}")


if __name__ == "__main__":
    main()
