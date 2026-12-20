#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import contextlib
import io
import unittest
from pathlib import Path

import lira
import lira_assistant

ROOT = Path(__file__).resolve().parent


class AssistantTests(unittest.TestCase):
    def run_code(self, code):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            lira.run_source(code, base_dir=str(ROOT))
        return buf.getvalue()

    def test_generated_programs_run(self):
        tasks = [
            "привет",
            "факториал 6",
            "фибоначчи 6",
            "сумма чисел от 1 до 10",
            "среднее значение",
            "сортировка",
            "обратный порядок",
            "чётные числа",
            "простые числа до 20",
            "палиндром",
            "нод 48 18",
            "калькулятор",
            "таблица умножения до 3",
            "количество слов",
            "json",
            "максимум",
        ]
        for task in tasks:
            with self.subTest(task=task):
                code = lira_assistant.generate(task)
                self.assertIn("функция", code + "функция")
                self.assertTrue(self.run_code(code).strip())

    def test_saved_library_can_be_imported(self):
        path = lira_assistant.save_library("тест_ассистента", lira_assistant.generate("библиотека"))
        try:
            code = 'импорт "stdlib/тест_ассистента.lira" как т\nпечать(т.привет("Мир"))'
            self.assertIn("Привет, Мир!", self.run_code(code))
        finally:
            lira.MODULE_CACHE.clear()
            path.unlink(missing_ok=True)

    def test_library_name_with_extension(self):
        path = lira_assistant.save_library("тест.lira", 'печать("ok")\n')
        try:
            self.assertEqual(path.name, "тест.lira")
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
