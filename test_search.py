import contextlib
import io
import json
import os
import unittest

import lira

BASE = os.path.dirname(os.path.abspath(__file__))


def lira_eval(expr):
    source = (
        'импорт "stdlib/search.lira" как п\n'
        f"изменяемое _тест_результат = {expr}\n"
    )
    env = lira.run_source(source, base_dir=BASE)
    return env.get("_тест_результат")


class SearchModuleTest(unittest.TestCase):
    def test_source_by_link(self):
        self.assertEqual(
            lira_eval('п.источник_по_ссылке("https://ru.wikipedia.org/wiki/Питон")'),
            "Википедия",
        )
        self.assertEqual(
            lira_eval('п.источник_по_ссылке("https://example.com/факт")'),
            "Веб",
        )

    def test_redirect_decoding(self):
        link = "https://duckduckgo.com/l/?uddg=https%3A%2F%2Fru.wikipedia.org%2Fwiki%2F%D0%9F%D0%B8%D1%82%D0%BE%D0%BD"
        self.assertEqual(
            lira_eval(f"п.ссылка_из_редиректа({json.dumps(link, ensure_ascii=False)})"),
            "https://ru.wikipedia.org/wiki/Питон",
        )

    def test_good_link(self):
        self.assertTrue(lira_eval('п.годная_ссылка("https://ru.wikipedia.org/wiki/Питон")'))
        self.assertFalse(lira_eval('п.годная_ссылка("")'))
        self.assertFalse(lira_eval('п.годная_ссылка("javascript:void(0)")'))

    def test_from_html_deduplicates_and_filters(self):
        html = (
            '<a href="https://ru.wikipedia.org/wiki/Питон">Питон</a>'
            '<a href="https://ru.wikipedia.org/wiki/Питон">Дубль</a>'
            '<a href="javascript:void(0)">Плохо</a>'
            '<a href="https://example.com/факт">Факт</a>'
        )
        result = lira_eval(f"п.из_html({json.dumps(html, ensure_ascii=False)}, 10)")
        self.assertEqual(
            result,
            [
                [1, "Питон", "https://ru.wikipedia.org/wiki/Питон", "", "Википедия"],
                [2, "Факт", "https://example.com/факт", "", "Веб"],
            ],
        )

    def test_offline_returns_error_not_crash(self):
        result = lira_eval(
            'п.поиск_по_адресу("http://127.0.0.1:9/?q={запрос}", "тест", 3)'
        )
        self.assertTrue(result.ok is False)
        self.assertIn("не удалось получить", result.error)

    def test_json_field_builtin(self):
        source = (
            r'д = json_разбор("{\"а\": [10, 20]}")' + "\n"
            r'изменяемое _тест_результат = [поле(д, "а"), поле(поле(д, "а"), 1)]' + "\n"
        )
        env = lira.run_source(source, base_dir=BASE)
        self.assertEqual(env.get("_тест_результат"), [[10, 20], 20])

    def test_examples_still_runs(self):
        with open(os.path.join(BASE, "examples.lira"), encoding="utf-8") as f:
            source = f.read()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            lira.run_source(source, base_dir=BASE)
        self.assertIn("Параллельно:", out.getvalue())

    @unittest.skipUnless(os.environ.get("LIRA_NET_TESTS") == "1", "сетевой тест отключён")
    def test_wikipedia_network(self):
        result = lira_eval('п.искать("Питон", 3)')
        self.assertTrue(result.ok)
        self.assertGreaterEqual(len(result.value), 1)
        self.assertTrue(result.value[0][2].startswith("https://ru.wikipedia.org/"))


if __name__ == "__main__":
    unittest.main()
