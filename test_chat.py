#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import contextlib
import io
import unittest
from pathlib import Path

import lira

ROOT = Path(__file__).resolve().parent


def run_capture(src, base_dir=None):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        lira.run_source(src, base_dir=base_dir or str(ROOT))
    return buf.getvalue()


class ChatTest(unittest.TestCase):
    def setUp(self):
        lira.MODULE_CACHE.clear()

    def test_help_without_network(self):
        out = run_capture('''
импорт "stdlib/чат.lira" как ч
печать(ч.ответ("помощь", []))
''')
        self.assertIn("5 фактов о Москве", out)
        self.assertIn("напиши код", out)

    def test_memory_wins_over_wikipedia(self):
        out = run_capture('''
импорт "stdlib/чат.lira" как ч
импорт "stdlib/ai.lira" как ии
база = ии.запомнить(ии.новый(), "Что такое Лира?", "Лира — учебный язык.")
печать(ч.ответ("что такое Лира?", база))
''')
        self.assertEqual(out.strip(), "Лира — учебный язык.")

    def test_memory_matches_question_with_prefix(self):
        out = run_capture('''
импорт "stdlib/чат.lira" как ч
импорт "stdlib/ai.lira" как ии
база = ии.запомнить(ии.новый(), "столица Лиры", "Москва")
печать(ч.ответ("что такое столица Лиры?", база))
''')
        self.assertEqual(out.strip(), "Москва")

    def test_city_normalization(self):
        out = run_capture('''
импорт "stdlib/знания.lira" как з
печать(з._город_именительный("Москве"))
печать(з._город_именительный("Лондоне"))
печать(з._город_именительный("Казани"))
''')
        self.assertEqual(out.strip().splitlines(), ["Москва", "Лондон", "Казань"])

    def test_chat_demo_runs(self):
        src = (ROOT / "chat_demo.lira").read_text(encoding="utf-8")
        out = run_capture(src)
        self.assertIn("5 фактов о Москве", out)
        self.assertIn("Лира — учебный язык.", out)

    def test_knowledge_module_imports(self):
        out = run_capture('''
импорт "stdlib/знания.lira" как з
печать("ок")
''')
        self.assertEqual(out.strip(), "ок")


if __name__ == "__main__":
    unittest.main(verbosity=2)
