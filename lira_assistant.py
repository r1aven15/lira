#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Лира-ассистент: собирает код Лиры по описанию задачи.

Это не нейросеть, а набор проверенных шаблонов. Он понимает частые
учебные задачи и честно говорит, когда шаблона нет.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STDLIB = ROOT / "stdlib"

TEMPLATES = [
    ("привет", "Привет, мир"),
    ("факториал", "Факториал числа"),
    ("фибоначчи", "Числа Фибоначчи"),
    ("сумма диапазона", "Сумма чисел от A до B"),
    ("сумма списка", "Сумма списка"),
    ("среднее", "Среднее значение"),
    ("сортировка", "Сортировка списка"),
    ("обратный порядок", "Обратный порядок"),
    ("чётные", "Только чётные числа"),
    ("простые", "Простые числа"),
    ("палиндром", "Проверка палиндрома"),
    ("нод", "НОД двух чисел"),
    ("калькулятор", "Калькулятор"),
    ("таблица умножения", "Таблица умножения"),
    ("слова", "Количество слов"),
    ("json", "Разбор JSON"),
    ("файл", "Запись и чтение файла"),
    ("http", "Загрузка страницы"),
    ("максимум", "Максимум и минимум"),
    ("библиотека", "Заготовка библиотеки"),
]


def normalize(task: str) -> str:
    return " ".join(str(task).lower().replace("ё", "е").split())


def numbers(task: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", task)]


def one_number(task: str, default: int) -> int:
    nums = numbers(task)
    return nums[0] if nums else default


def _header(task: str) -> str:
    return f"# Задача: {task.strip()}\n# Сгенерировано Лира-ассистентом.\n\n"


def _hello(task: str) -> str:
    return _header(task) + 'печать("Привет, мир!")\n'


def _factorial(task: str) -> str:
    n = one_number(task, 5)
    return _header(task) + f'''функция факториал(n)
    если n <= 1
        1
    иначе
        n * факториал(n - 1)

печать("{n}! =", факториал({n}))
'''


def _fibonacci(task: str) -> str:
    n = one_number(task, 10)
    return _header(task) + f'''функция фибоначчи(n)
    если n <= 1
        n
    иначе
        фибоначчи(n - 1) + фибоначчи(n - 2)

для i в диапазон({n})
    печать(фибоначчи(i))
'''


def _sum_range(task: str) -> str:
    m = re.search(r"от\s+(\d+)\s+до\s+(\d+)", normalize(task))
    if m:
        start, end = int(m.group(1)), int(m.group(2))
    else:
        nums = numbers(task)
        if len(nums) >= 2:
            start, end = nums[0], nums[1]
        else:
            start, end = 1, one_number(task, 10)
    return _header(task) + f'''функция сумма_диапазона(начало, конец)
    изменяемое итог = 0
    для i в диапазон(начало, конец + 1)
        итог = итог + i
    итог

печать("Сумма от {start} до {end} =", сумма_диапазона({start}, {end}))
'''


def _sum_list(task: str) -> str:
    return _header(task) + '''числа = [4, 8, 15, 16, 23, 42]
печать("Сумма:", сумма(числа))
'''


def _average(task: str) -> str:
    return _header(task) + '''функция среднее(числа)
    если длина(числа) == 0
        0
    иначе
        сумма(числа) / длина(числа)

печать("Среднее:", среднее([4, 8, 15, 16, 23, 42]))
'''


def _sort(task: str) -> str:
    return _header(task) + '''числа = [5, 2, 9, 1, 7]
печать("Было:", числа)
печать("Стало:", сортировать(числа))
'''


def _reverse(task: str) -> str:
    return _header(task) + '''печать("Строка:", обратить("Лира"))
печать("Список:", обратить([1, 2, 3, 4]))
'''


def _even(task: str) -> str:
    return _header(task) + '''функция чётное(x)
    x % 2 == 0

числа = [1, 2, 3, 4, 5, 6, 7, 8]
печать("Чётные:", фильтр(числа, чётное))
'''


def _prime(task: str) -> str:
    n = one_number(task, 30)
    return _header(task) + f'''функция простое(n)
    если n < 2
        ложь
    иначе
        изменяемое i = 2
        изменяемое ok = истина
        пока i * i <= n
            если n % i == 0
                ok = ложь
            i = i + 1
        ok

для n в диапазон(2, {n + 1})
    если простое(n)
        печать(n)
'''


def _palindrome(task: str) -> str:
    return _header(task) + '''функция палиндром(текст)
    текст == обратить(текст)

печать("шалаш:", палиндром("шалаш"))
печать("Лира:", палиндром("Лира"))
'''


def _gcd(task: str) -> str:
    nums = numbers(task)
    a, b = (nums[0], nums[1]) if len(nums) >= 2 else (48, 18)
    return _header(task) + f'''функция нод(a, b)
    пока b != 0
        изменяемое t = b
        b = a % b
        a = t
    a

печать("НОД({a}, {b}) =", нод({a}, {b}))
'''


def _calculator(task: str) -> str:
    return _header(task) + '''функция калькулятор(a, b, операция)
    если операция == "+"
        a + b
    иначе
        если операция == "-"
            a - b
        иначе
            если операция == "*"
                a * b
            иначе
                если операция == "/"
                    если b == 0
                        "делить на ноль нельзя"
                    иначе
                        a / b
                иначе
                    "неизвестная операция"

печать("6 + 3 =", калькулятор(6, 3, "+"))
печать("6 * 3 =", калькулятор(6, 3, "*"))
'''


def _table(task: str) -> str:
    n = one_number(task, 9)
    return _header(task) + f'''для i в диапазон(1, {n + 1})
    для j в диапазон(1, {n + 1})
        печать(i, "x", j, "=", i * j)
'''


def _words(task: str) -> str:
    return _header(task) + '''текст = "Лира — учебный язык"
печать("Слов:", длина(слова(текст)))
'''


def _json(task: str) -> str:
    return _header(task) + '''данные = ["Лира", 2026]
текст = json_строка(данные)
печать("JSON:", текст)
печать("Разбор:", json_разбор(текст))
'''


def _file(task: str) -> str:
    return _header(task) + '''файл_писать("заметка.txt", "Привет, Лира!")
печать(файл_читать("заметка.txt"))
'''


def _http(task: str) -> str:
    return _header(task) + '''текст = http_получить("https://example.com")
печать("Символов:", длина(текст))
'''


def _maxmin(task: str) -> str:
    return _header(task) + '''числа = [5, 2, 9, 1]
печать("Максимум:", макс(числа))
печать("Минимум:", мин(числа))
'''


def _library(task: str) -> str:
    return _header(task) + '''функция привет(имя)
    "Привет, " + имя + "!"

функция сумма_списка(числа)
    сумма(числа)

функция среднее_списка(числа)
    если длина(числа) == 0
        0
    иначе
        сумма(числа) / длина(числа)
'''


def _fallback(task: str) -> str:
    return _header(task) + '''# Готового шаблона нет. Это каркас для твоей задачи.
# Опиши задачу точнее: "сумма", "факториал", "сортировка",
# "фибоначчи", "калькулятор", "таблица умножения", "библиотека".

функция решение(x)
    x

печать("Результат:", решение(1))
'''


RULES = [
    ((("привет", "hello"),), _hello),
    ((("факториал",),), _factorial),
    ((("фибоначчи", "фибонач"),), _fibonacci),
    ((("сумм",), ("от",), ("до",)), _sum_range),
    ((("сумм",), ("спис",)), _sum_list),
    ((("сумм",),), _sum_list),
    ((("средн",),), _average),
    ((("сорт",),), _sort),
    ((("обрат", "перевер"),), _reverse),
    ((("четн", "чётн"),), _even),
    ((("прост",),), _prime),
    ((("палиндром",),), _palindrome),
    ((("нод", "gcd"),), _gcd),
    ((("калькулятор", "арифмет"),), _calculator),
    ((("таблиц",), ("умнож",)), _table),
    ((("слов",),), _words),
    ((("json", "джейсон"),), _json),
    ((("файл", "запис", "чита"),), _file),
    ((("http", "сайт", "url", "интернет"),), _http),
    ((("максим", "минимум", "макс", "мин"),), _maxmin),
    ((("библиотек", "модул"),), _library),
]

def generate(task: str) -> str:
    """Возвращает код Лиры для задачи."""
    text = normalize(task)
    for groups, maker in RULES:
        if all(any(word in text for word in group) for group in groups):
            return maker(task)
    return _fallback(task)


def save_library(name: str, code: str) -> Path:
    """Сохраняет код как модуль stdlib/имя.lira."""
    raw = str(name).strip()
    if raw.lower().endswith(".lira"):
        raw = raw[:-5]
    safe = re.sub(r"[^0-9A-Za-zА-Яа-яЁё_]+", "_", raw).strip("_")
    if not safe:
        safe = "моя_библиотека"
    STDLIB.mkdir(parents=True, exist_ok=True)
    path = STDLIB / f"{safe}.lira"
    path.write_text(code, encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Лира-ассистент: код по задаче")
    parser.add_argument("task", nargs="*", help="описание задачи")
    parser.add_argument("--save", metavar="ИМЯ", help="сохранить как stdlib/ИМЯ.lira")
    parser.add_argument("--run", action="store_true", help="сразу выполнить код")
    parser.add_argument("--list", action="store_true", help="показать шаблоны")
    args = parser.parse_args(argv)

    if args.list:
        for _, title in TEMPLATES:
            print("-", title)
        return 0

    task = " ".join(args.task).strip()
    if not task:
        try:
            task = input("Задача: ").strip()
        except EOFError:
            task = ""
    if not task:
        print("Нужна задача. Пример: python lira_assistant.py \"сумма от 1 до 100\"")
        return 2

    code = generate(task)
    if args.save:
        path = save_library(args.save, code)
        print(f"сохранено: {path}")
    print(code)
    if args.run:
        import lira
        lira.run_source(code, base_dir=str(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
