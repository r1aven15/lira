#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Собирает docs/assets.js из исходников Лиры для браузерной версии."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = {
    "lira": ROOT / "lira.py",
    "examples": ROOT / "examples.lira",
    "aiDemo": ROOT / "ai_demo.lira",
    "aiModule": ROOT / "stdlib" / "ai.lira",
    "searchModule": ROOT / "stdlib" / "search.lira",
    "mathModule": ROOT / "stdlib" / "матем.lira",
    "knowledgeModule": ROOT / "stdlib" / "знания.lira",
    "chatModule": ROOT / "stdlib" / "чат.lira",
    "assistant": ROOT / "lira_assistant.py",
}


def main():
    data = {name: path.read_text(encoding="utf-8") for name, path in ASSETS.items()}
    memory = ROOT / "ai_memory.json"
    data["memory"] = memory.read_text(encoding="utf-8") if memory.exists() else "[]"
    js = "window.LIRA_ASSETS = " + json.dumps(data, ensure_ascii=False) + ";\n"
    js = js.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("</", "<\\/")
    out = ROOT / "docs" / "assets.js"
    out.write_text(js, encoding="utf-8")
    print(f"записано: {out} ({len(js.encode('utf-8'))} байт)")


if __name__ == "__main__":
    main()
