#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Запускает учителя Лиры. Просто запусти этот файл."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)

lira = os.path.join(ROOT, "lira.py")
program = os.path.join(ROOT, "учитель.lira")

if not os.path.exists(lira):
    print("Не найден lira.py. Скачай весь репозиторий, а не один файл.")
    sys.exit(1)

raise SystemExit(subprocess.call([sys.executable, lira, program]))
