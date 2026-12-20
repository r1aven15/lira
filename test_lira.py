#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import lira

ROOT = Path(__file__).resolve().parent


def run_capture(src, base_dir=None):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        lira.run_source(src, base_dir=base_dir or str(ROOT))
    return buf.getvalue()


class LiraTest(unittest.TestCase):
    def setUp(self):
        lira.MODULE_CACHE.clear()

    def test_arithmetic_and_implicit_return(self):
        src = """
функция квадрат(x)
    x * x
печать(квадрат(7))
"""
        self.assertEqual(run_capture(src).strip(), "49")

    def test_numeric_stdlib(self):
        src = """
печать(абс(-5), округлить(3.14159, 2), степень(2, 10), корень(81))
печать(случайный_выбор([7]))
"""
        self.assertEqual(run_capture(src).strip().splitlines(), ["5 3.14 1024 9.0", "7"])
        with self.assertRaises(lira.LiraError) as cm:
            run_capture("корень(-1)\n")
        self.assertIn("отрицательного", cm.exception.message)
        self.assertIn("знак", cm.exception.hint)

    def test_factorial(self):
        src = """
функция факториал(n)
    если n <= 1
        1
    иначе
        n * факториал(n - 1)
печать(факториал(5))
"""
        self.assertEqual(run_capture(src).strip(), "120")

    def test_mutable_variable(self):
        src = """
изменяемое x = 0
для n в [1, 2, 3]
    x = x + n
печать(x)
"""
        self.assertEqual(run_capture(src).strip(), "6")

    def test_constant_reassignment_errors(self):
        with self.assertRaises(lira.LiraError) as cm:
            run_capture("x = 1\nx = 2\n")
        self.assertIn("константа", str(cm.exception))

    def test_pipeline(self):
        src = """
функция удвоить(x)
    x * 2
функция прибавить(x, y)
    x + y
печать(5 |> удвоить |> прибавить(1))
"""
        self.assertEqual(run_capture(src).strip(), "11")

    def test_pipeline_precedence_and_associativity(self):
        src = """
функция удвоить(x)
    x * 2
функция минус(x, y)
    x - y
печать(2 + 3 |> удвоить)
печать(10 |> минус(3) |> минус(1))
"""
        self.assertEqual(run_capture(src).strip().splitlines(), ["10", "6"])

    def test_pipeline_into_module_function(self):
        src = """
импорт "stdlib/матем.lira" как матем
печать(5 |> матем.удвоить)
печать(5 |> матем.удвоить |> матем.удвоить)
"""
        self.assertEqual(run_capture(src).strip().splitlines(), ["10", "20"])

    def test_pipeline_bad_right_side_has_line_and_hint(self):
        with self.assertRaises(lira.LiraError) as cm:
            run_capture("x = 5\nпечать(x |> 3)\n")
        self.assertEqual(cm.exception.line, 2)
        self.assertIn("после '|>'", str(cm.exception))
        self.assertIn("модуль.функция", str(cm.exception))

    def test_result(self):
        src = """
функция удвоить(x)
    x * 2
функция показать(e)
    "ERR:" + e
печать(успех(10) |> при_успехе(удвоить))
печать(ошибка("bad") |> при_ошибке(показать))
"""
        self.assertEqual(run_capture(src).strip().splitlines(), ["20", "ERR:bad"])

    def test_result_equality_and_combinator_chaining(self):
        src = """
функция шаг(x)
    успех(x * 2)
функция показать(e)
    "ERR:" + e
r = успех(21)
печать(r |> при_успехе(шаг) |> при_ошибке(показать))
e = ошибка("bad")
печать(e |> при_успехе(шаг) |> при_ошибке(показать))
печать(успех(1) == успех(1))
печать(ошибка("x") == ошибка("x"))
печать(успех(1) == ошибка("x"))
печать(успех([1, 2]) == успех([1, 2]))
"""
        self.assertEqual(
            run_capture(src).strip().splitlines(),
            ["успех(42)", "ERR:bad", "True", "True", "False", "True"],
        )

    def test_option(self):
        src = """
функция удвоить(x)
    x * 2
печать(есть(5) |> при_есть(удвоить))
печать(нет() |> значение_или(0))
печать(безопасно(пусто))
"""
        self.assertEqual(run_capture(src).strip().splitlines(), ["10", "0", "нет()"])

    def test_option_equality_chaining_and_safe_idempotence(self):
        src = """
функция шаг(x)
    есть(x + 1)
функция запас()
    есть(0)
о = есть(5)
печать(о |> при_есть(шаг) |> при_нет(запас))
печать(нет() |> при_есть(шаг) |> при_нет(запас))
печать(есть(1) == есть(1))
печать(нет() == нет())
печать(есть(1) == нет())
печать(есть([1]) == есть([1]))
печать(безопасно(есть(5)))
печать(безопасно(нет()))
"""
        self.assertEqual(
            run_capture(src).strip().splitlines(),
            ["есть(6)", "есть(0)", "True", "True", "False", "True", "есть(5)", "нет()"],
        )

    def test_indexing(self):
        src = 'печать([10, 20, 30][1], "Лира"[0])\n'
        self.assertEqual(run_capture(src).strip(), "20 Л")

    def test_parallel(self):
        src = """
функция квадрат(x)
    пауза(0.01)
    x * x
резы = параллельно
    квадрат(2)
    квадрат(3)
печать(резы)
"""
        self.assertEqual(run_capture(src).strip(), "[4, 9]")

    def test_parallel_error_names_item(self):
        src = """
функция плохо()
    1 / 0
резы = параллельно
    плохо()
    плохо()
"""
        with self.assertRaises(lira.LiraError) as cm:
            run_capture(src)
        self.assertEqual(cm.exception.line, 3)
        self.assertIn("элемент 1 блока параллельно", cm.exception.hint)

    def test_parallel_keeps_source_order(self):
        src = """
функция задержка(x)
    пауза(0.01 * x)
    x
резы = параллельно
    задержка(2)
    задержка(1)
печать(резы)
"""
        self.assertEqual(run_capture(src).strip(), "[2, 1]")

    def test_import_module(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "mod.lira").write_text(
                "функция удвоить(x)\n    x * 2\nконстанта = 42\n",
                encoding="utf-8",
            )
            src = 'импорт "mod.lira" как м\nпечать(м.удвоить(5), м.константа)\n'
            self.assertEqual(run_capture(src, base_dir=d).strip(), "10 42")

    def test_circular_import_error(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.lira").write_text('импорт "b.lira" как b\n', encoding="utf-8")
            Path(d, "b.lira").write_text('импорт "a.lira" как a\n', encoding="utf-8")
            with self.assertRaises(lira.LiraError) as cm:
                run_capture('импорт "a.lira" как a\n', base_dir=d)
        self.assertIn("циклический импорт: a -> b -> a", cm.exception.message)
        self.assertIn("разорви цикл", cm.exception.hint)

    def test_module_error_names_module_and_recovers(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "bad.lira").write_text("x = 1\ny = 1 / 0\n", encoding="utf-8")
            with self.assertRaises(lira.LiraError) as cm:
                run_capture('импорт "bad.lira" как м\n', base_dir=d)
            self.assertIn("ошибка в модуле bad", cm.exception.hint)
            text = lira.format_error(cm.exception, 'импорт "bad.lira" как м\n')
            self.assertIn("2 | y = 1 / 0", text)

            Path(d, "bad.lira").write_text("x = 42\n", encoding="utf-8")
            out = run_capture('импорт "bad.lira" как м\nпечать(м.x)\n', base_dir=d)
        self.assertEqual(out.strip(), "42")

    def test_type_inference_and_strict(self):
        src = 'функция f(x: число) -> число\n    "строка"\n'
        ast = lira.parse_source(src)
        inf = lira.TypeInferencer(ast).run()
        self.assertTrue(any("возвращает" in msg for _, msg in inf.diagnostics))
        self.assertIn("функция f(x: число) -> число", inf.report())

    def test_inference_result_and_option(self):
        src = "r = успех(5)\no = есть(\"x\")\n"
        inf = lira.TypeInferencer(lira.parse_source(src)).run()
        self.assertIn("r: Результат[число]", inf.report())
        self.assertIn("o: МожетБыть[строка]", inf.report())

    def test_inference_unwrap_and_result_builtins(self):
        src = """
r = успех(5)
x = значение(r)
o = есть("x")
y = развернуть(o)
z = значение_или(o, "d")
j = json_попытка("{}")
h = http_попытка("https://example.com")
"""
        inf = lira.TypeInferencer(lira.parse_source(src)).run()
        report = inf.report()
        self.assertIn("x: число", report)
        self.assertIn("y: строка", report)
        self.assertIn("z: строка", report)
        self.assertIn("j: Результат[любой]", report)
        self.assertIn("h: Результат[строка]", report)
        self.assertEqual(inf.diagnostics, [])

    def test_formatter(self):
        src = "x\t=\t1\nпечать(  x|>строка )\n"
        out = lira.format_source(src)
        self.assertIn(" |> ", out)
        self.assertTrue(out.endswith("\n"))

        src = 'x=1+2*3\nесли x<=10 и x>2\n    печать("a#b")\n'
        out = lira.format_source(src)
        self.assertIn("x = 1 + 2 * 3", out)
        self.assertIn("x <= 10", out)
        self.assertIn("x > 2", out)
        self.assertIn('"a#b"', out)

        out = lira.format_source("функция f(x: число)->число\n    x\n")
        self.assertIn(" -> ", out)
        self.assertNotIn("- >", out)

    def test_linter(self):
        warnings = lira.lint_source("x = 5\n")
        self.assertTrue(any("не используется" in msg for _, msg in warnings))

        warnings = lira.lint_source('импорт "stdlib/матем.lira" как м\n')
        self.assertTrue(any("модуль 'м'" in msg and "не используется" in msg for _, msg in warnings))

        warnings = lira.lint_source('импорт "stdlib/матем.lira" как м\nпечать(м.удвоить(5))\n')
        self.assertFalse(any("модуль 'м'" in msg for _, msg in warnings))
        warnings = lira.lint_source("печать(пусто)\n")
        self.assertTrue(any("пусто" in msg for _, msg in warnings))

    def test_line_aware_errors(self):
        with self.assertRaises(lira.LiraError) as cm:
            run_capture("x = 1\ny = 1 / 0\n")
        text = str(cm.exception)
        self.assertIn("Строка 2", text)
        self.assertIn("деление на ноль", text)

    def test_errors_have_line_and_hint(self):
        cases = [
            ("x = 1 / 0\n", 1, "деление на ноль", "делитель"),
            ("печать(нет_такой)\n", 1, "не определена", "имя переменной"),
            ("x = [1]\nпечать(x[5])\n", 2, "вне границ", "диапазон"),
            ("функция f(x)\n    x\nf()\n", 3, "ожидает 1", "число аргументов"),
            ('r = ошибка("bad")\nзначение(r)\n', 2, "содержит ошибку", "при_ошибке"),
            ("о = нет()\nразвернуть(о)\n", 2, "ожидалось значение", "это_есть"),
        ]
        for src, line, message, hint in cases:
            with self.assertRaises(lira.LiraError) as cm:
                run_capture(src)
            self.assertEqual(cm.exception.line, line, src)
            self.assertIn(message, cm.exception.message, src)
            self.assertIn(hint, cm.exception.hint, src)

    def test_format_error_shows_source_line(self):
        error = lira.LiraError(2, "деление на ноль", "проверь делитель")
        text = lira.format_error(error, "x = 1\n  y = 1 / 0\n")
        self.assertIn("2 |   y = 1 / 0", text)
        self.assertIn("|   ^", text)
        self.assertIn("Подсказка", text)

    def test_web_app_has_coding_guide(self):
        html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Инструкция по кодингу", html)
        self.assertIn('id="guide-panel"', html)
        self.assertIn('id="guide-example"', html)
        marker = "const GUIDE_SNIPPET = `"
        start = html.index(marker) + len(marker)
        code = html[start:html.index("`;", start)]
        self.assertEqual(
            run_capture(code).strip().splitlines(),
            ["Сумма: 6", "Квадрат: 25", "Результат: 441"],
        )

    def test_formatter_idempotent_and_examples_still_run(self):
        src = (ROOT / "examples.lira").read_text(encoding="utf-8")
        once = lira.format_source(src)
        self.assertEqual(once, lira.format_source(once))
        out = run_capture(once, base_dir=str(ROOT))
        self.assertIn("Параллельно: [4, 9]", out)
        self.assertIn("Цепочка опций: есть(6)", out)

    def test_ai_stemming_and_overlap(self):
        src = """
печать(совпадение("Как работает пайплайн?", "Пайплайны передают значение."))
печать(совпадение("Как работает пайплайн?", "Лира — учебный язык."))
печать(основы("Пайплайны читаются"))
"""
        out = run_capture(src).strip().splitlines()
        self.assertGreater(float(out[0]), float(out[1]))
        self.assertIn("пайплайн", out[2])

    def test_ai_module_answer(self):
        src = """
импорт "stdlib/ai.lira" как ии
изменяемое база = ии.запомнить(ии.новый(), "Пайплайны передают значение слева.", "Пайплайн — это |>.")
база = ии.запомнить(база, "Лира — учебный язык.", "Лира — это язык.")
печать(ии.ответ(база, "Что такое пайплайн?"))
печать(ии.ответ(база, "Что такое квантовая хромодинамика?"))
"""
        self.assertEqual(run_capture(src).strip().splitlines(), ["Пайплайн — это |>.", "Не знаю."])

    def test_ai_learn_text(self):
        src = """
импорт "stdlib/ai.lira" как ии
база = ии.выучить_текст(ии.новый(), "Лира хранит память в JSON. Лира умеет искать по тексту.")
печать(ии.ответ(база, "Где Лира хранит память?"))
печать(ии.размер(база))
"""
        self.assertEqual(run_capture(src).strip().splitlines(), ["Лира хранит память в JSON", "2"])

    def test_input_builtin(self):
        src = 'имя = ввод("имя? ")\nпечать("Привет, " + имя)\n'
        with patch("builtins.input", return_value="Мир"):
            out = run_capture(src)
        self.assertIn("Привет, Мир", out)

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "mem.json")
            src = f'''
сохранить("{path}", [["а", 1], ["б", 2]])
данные = загрузить("{path}")
печать(данные[1][0], данные[1][1])
'''
            self.assertEqual(run_capture(src).strip(), "б 2")

    def test_json_path(self):
        src = """
данные = json_разбор("{\\"query\\": {\\"pages\\": [{\\"extract\\": \\"Лира\\"}]}}")
печать(json_путь(данные, "query.pages.0.extract"))
печать(тип(json_путь(данные, "query.pages.5.extract")))
печать(тип(json_путь(данные, "нет.такого")))
"""
        self.assertEqual(run_capture(src).strip().splitlines(), ["Лира", "пусто", "пусто"])

    def test_examples_run(self):
        src = (ROOT / "examples.lira").read_text(encoding="utf-8")
        out = run_capture(src, base_dir=str(ROOT))
        self.assertIn("Параллельно: [4, 9]", out)
        self.assertIn("Результат: 42", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
