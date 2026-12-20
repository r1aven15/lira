#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Лира v2 — учебный язык, который читается как мысль.

Запуск:
    python3 lira.py программа.lira
    python3 lira.py                  # REPL
    python3 lira.py --infer файл     # вывод типов
    python3 lira.py --strict-types файл
    python3 lira.py --format файл    # форматтер
    python3 lira.py --lint файл      # линтер
"""

import sys, re, os, json, time, random, math, argparse
import html as html_module
import urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor

# ---------- Ошибки ----------
class LiraError(Exception):
    """Ошибка Лиры: строка, сообщение и подсказка."""
    def __init__(self, line=None, message="", hint=None):
        self.line, self.message, self.hint = line, message, hint
        self.source = self.file = None
        super().__init__(self.__str__())

    def __str__(self):
        text = (f"Строка {self.line}: " if self.line is not None else "") + self.message
        if self.hint:
            text += f" Подсказка: {self.hint}."
        return text


def format_error(error, src):
    text = f"Ошибка: {error}"
    lines = (error.source if error.source is not None else src).splitlines()
    if error.line and 1 <= error.line <= len(lines):
        line = lines[error.line - 1].rstrip()
        indent = len(line) - len(line.lstrip())
        text += f"\n  {error.line} | {line}\n  {' ' * len(str(error.line))} | {' ' * indent}^"
    return text

# ---------- Лексер ----------
KEYWORDS = {
    "функция", "если", "иначе", "пока", "для", "в", "возврат",
    "изменяемое", "и", "или", "не", "истина", "ложь", "пусто",
    "импорт", "как", "параллельно",
}

TOKEN_RE = re.compile(r"""
    (?P<COMMENT>\#[^\n]*)
  | (?P<STRING>"(?:\\.|[^"\\])*")
  | (?P<NUMBER>\d+(?:\.\d+)?)
  | (?P<NAME>[A-Za-zА-Яа-яЁё_][A-Za-zА-Яа-яЁё0-9_]*)
  | (?P<OP>\|>|->|==|!=|<=|>=|[-+*/%<>=()\[\],:.])
  | (?P<NEWLINE>\n)
  | (?P<WS>[ \t]+)
""", re.VERBOSE)


def unescape_string(text):
    body = text[1:-1]
    try:
        return body.encode("raw_unicode_escape").decode("unicode_escape")
    except UnicodeDecodeError:
        return body


class Token:
    def __init__(self, kind, value, line, col):
        self.kind, self.value, self.line, self.col = kind, value, line, col
    def __repr__(self):
        return f"{self.kind}({self.value!r})"


def lex(src):
    tokens, line, col, i = [], 1, 1, 0
    indent_stack = [0]
    at_line_start = True
    while i < len(src):
        if at_line_start:
            j = i
            while j < len(src) and src[j] in " \t":
                j += 1
            indent = j - i
            if j < len(src) and src[j] not in "\n#":
                if indent > indent_stack[-1]:
                    indent_stack.append(indent)
                    tokens.append(Token("INDENT", indent, line, col))
                else:
                    while indent < indent_stack[-1]:
                        indent_stack.pop()
                        tokens.append(Token("DEDENT", None, line, col))
            i = j
            col = indent + 1
            at_line_start = False
            continue
        m = TOKEN_RE.match(src, i)
        if not m:
            raise LiraError(line, f"непонятный символ {src[i]!r}", "проверь синтаксис")
        kind = m.lastgroup
        text = m.group()
        if kind in ("COMMENT", "WS"):
            pass
        elif kind == "NEWLINE":
            tokens.append(Token("NEWLINE", None, line, col))
            line += 1
            col = 1
            at_line_start = True
        elif kind == "NUMBER":
            val = float(text) if "." in text else int(text)
            tokens.append(Token("NUMBER", val, line, col))
        elif kind == "STRING":
            tokens.append(Token("STRING", unescape_string(text), line, col))
        elif kind == "NAME":
            tokens.append(Token("KW" if text in KEYWORDS else "NAME", text, line, col))
        elif kind == "OP":
            tokens.append(Token("OP", text, line, col))
        i = m.end()
        col += len(text)
    while len(indent_stack) > 1:
        indent_stack.pop()
        tokens.append(Token("DEDENT", None, line, col))
    tokens.append(Token("EOF", None, line, col))
    return tokens


# ---------- Парсер (AST) ----------
TYPE_ALIASES = {
    "число": "число", "строка": "строка", "логическое": "логическое",
    "bool": "логическое", "пусто": "пусто", "любой": "любой",
    "список": "список", "list": "список",
    "Результат": "Результат", "результат": "Результат",
    "МожетБыть": "МожетБыть", "может_быть": "МожетБыть",
    "функция": "функция", "модуль": "модуль",
}


def normalize_type_name(name):
    return TYPE_ALIASES.get(name, name)


class Parser:
    def __init__(self, tokens):
        self.t, self.i = tokens, 0
        self.lines = {}

    def mark(self, node, line):
        self.lines[id(node)] = line
        return node

    def cur(self):
        return self.t[self.i]

    def peek(self, k=1):
        j = self.i + k
        return self.t[j] if j < len(self.t) else self.t[-1]

    def eat(self, kind=None, val=None):
        tok = self.cur()
        if kind and tok.kind != kind:
            raise LiraError(tok.line, f"ожидалось {kind}, получено {tok.kind}", "проверь синтаксис")
        if val is not None and tok.value != val:
            raise LiraError(tok.line, f"ожидалось {val!r}, получено {tok.value!r}", "проверь синтаксис")
        self.i += 1
        return tok

    def skip_newlines(self):
        while self.cur().kind == "NEWLINE":
            self.i += 1

    def parse(self):
        stmts = self.parse_block()
        return ("program", stmts, self.lines)

    def parse_block(self):
        stmts = []
        self.skip_newlines()
        while self.cur().kind not in ("EOF", "DEDENT"):
            stmts.append(self.parse_stmt())
            self.skip_newlines()
        return stmts

    def end_stmt(self, node, line):
        if self.cur().kind == "NEWLINE":
            self.i += 1
        elif self.cur().kind in ("EOF", "DEDENT"):
            pass
        elif line is not None and self.cur().line > line:
            # выражение с блоком (например, параллельно) уже закончилось
            pass
        else:
            tok = self.cur()
            raise LiraError(tok.line, f"лишний токен {tok.value!r}",
                            "одна инструкция — одна строка; проверь скобки и операторы")

    def parse_stmt(self):
        tok = self.cur()
        if tok.kind == "KW" and tok.value == "функция":
            return self.parse_func()
        if tok.kind == "KW" and tok.value == "если":
            return self.parse_if()
        if tok.kind == "KW" and tok.value == "пока":
            return self.parse_while()
        if tok.kind == "KW" and tok.value == "для":
            return self.parse_for()
        if tok.kind == "KW" and tok.value == "возврат":
            self.eat()
            expr = self.parse_expr()
            self.end_stmt(expr, tok.line)
            return self.mark(("return", expr), tok.line)
        if tok.kind == "KW" and tok.value == "импорт":
            return self.parse_import()
        if tok.kind == "KW" and tok.value == "изменяемое":
            self.eat()
            name = self.eat("NAME").value
            vtype = None
            if self.cur().kind == "OP" and self.cur().value == ":":
                self.eat()
                vtype = self.parse_type()
            self.eat("OP", "=")
            expr = self.parse_expr()
            self.end_stmt(expr, tok.line)
            return self.mark(("assign", name, expr, True, vtype), tok.line)
        if tok.kind == "NAME" and self.peek().kind == "OP" and self.peek().value in ("=", ":"):
            name = self.eat("NAME").value
            vtype = None
            if self.cur().kind == "OP" and self.cur().value == ":":
                self.eat()
                vtype = self.parse_type()
            self.eat("OP", "=")
            expr = self.parse_expr()
            self.end_stmt(expr, tok.line)
            return self.mark(("assign", name, expr, False, vtype), tok.line)
        expr = self.parse_expr()
        self.end_stmt(expr, tok.line)
        return self.mark(("expr", expr), tok.line)

    def parse_import(self):
        tok = self.eat("KW", "импорт")
        path = self.eat("STRING").value
        alias = None
        if self.cur().kind == "KW" and self.cur().value == "как":
            self.eat()
            alias = self.eat("NAME").value
        self.end_stmt(None, tok.line)
        return self.mark(("import", path, alias), tok.line)

    def parse_func(self):
        tok = self.eat("KW", "функция")
        name = self.eat("NAME").value
        self.eat("OP", "(")
        params, ptypes = [], []
        if not (self.cur().kind == "OP" and self.cur().value == ")"):
            while True:
                params.append(self.eat("NAME").value)
                ptype = None
                if self.cur().kind == "OP" and self.cur().value == ":":
                    self.eat()
                    ptype = self.parse_type()
                ptypes.append(ptype)
                if self.cur().kind == "OP" and self.cur().value == ",":
                    self.eat()
                else:
                    break
        self.eat("OP", ")")
        ret = None
        if self.cur().kind == "OP" and self.cur().value == "->":
            self.eat()
            ret = self.parse_type()
        self.end_stmt(None, tok.line)
        body = self.parse_indented_block()
        return self.mark(("func", name, params, body, ptypes, ret), tok.line)

    def parse_type(self):
        tok = self.eat("NAME")
        base = normalize_type_name(tok.value)
        if base == "МожетБыть" and self.cur().kind == "NAME":
            inner = self.parse_type()
            return f"МожетБыть[{inner}]"
        if self.cur().kind == "OP" and self.cur().value == "[":
            self.eat()
            inner = self.parse_type()
            self.eat("OP", "]")
            return f"{base}[{inner}]"
        return base

    def parse_indented_block(self):
        self.skip_newlines()
        self.eat("INDENT")
        body = self.parse_block()
        self.eat("DEDENT")
        return body

    def parse_if(self):
        tok = self.eat("KW", "если")
        cond = self.parse_expr()
        self.end_stmt(None, tok.line)
        then = self.parse_indented_block()
        other = []
        self.skip_newlines()
        if self.cur().kind == "KW" and self.cur().value == "иначе":
            self.eat()
            self.end_stmt(None, tok.line)
            other = self.parse_indented_block()
        return self.mark(("if", cond, then, other), tok.line)

    def parse_while(self):
        tok = self.eat("KW", "пока")
        cond = self.parse_expr()
        self.end_stmt(None, tok.line)
        body = self.parse_indented_block()
        return self.mark(("while", cond, body), tok.line)

    def parse_for(self):
        tok = self.eat("KW", "для")
        var = self.eat("NAME").value
        self.eat("KW", "в")
        it = self.parse_expr()
        self.end_stmt(None, tok.line)
        body = self.parse_indented_block()
        return self.mark(("for", var, it, body), tok.line)

    # --- выражения (приоритеты) ---
    def parse_expr(self):
        return self.parse_or()

    def parse_or(self):
        left = self.parse_and()
        while self.cur().kind == "KW" and self.cur().value == "или":
            op = self.eat()
            left = self.mark(("binop", "или", left, self.parse_and()), op.line)
        return left

    def parse_and(self):
        left = self.parse_pipeline()
        while self.cur().kind == "KW" and self.cur().value == "и":
            op = self.eat()
            left = self.mark(("binop", "и", left, self.parse_pipeline()), op.line)
        return left

    def parse_pipeline(self):
        left = self.parse_not()
        while self.cur().kind == "OP" and self.cur().value == "|>":
            op = self.eat()
            right = self.parse_postfix()
            if right[0] not in ("var", "call", "attr"):
                raise LiraError(op.line, "после '|>' ожидается функция или её вызов",
                                "x |> имя_функции, x |> модуль.функция или x |> имя_функции(аргументы)")
            left = self.mark(("pipe", left, right, op.line), op.line)
        return left

    def parse_not(self):
        if self.cur().kind == "KW" and self.cur().value == "не":
            op = self.eat()
            return self.mark(("unop", "не", self.parse_not()), op.line)
        return self.parse_cmp()

    def parse_cmp(self):
        left = self.parse_add()
        while self.cur().kind == "OP" and self.cur().value in ("==", "!=", "<", ">", "<=", ">="):
            op = self.eat()
            left = self.mark(("binop", op.value, left, self.parse_add()), op.line)
        return left

    def parse_add(self):
        left = self.parse_mul()
        while self.cur().kind == "OP" and self.cur().value in ("+", "-"):
            op = self.eat()
            left = self.mark(("binop", op.value, left, self.parse_mul()), op.line)
        return left

    def parse_mul(self):
        left = self.parse_unary()
        while self.cur().kind == "OP" and self.cur().value in ("*", "/", "%"):
            op = self.eat()
            left = self.mark(("binop", op.value, left, self.parse_unary()), op.line)
        return left

    def parse_unary(self):
        if self.cur().kind == "OP" and self.cur().value == "-":
            op = self.eat()
            return self.mark(("unop", "-", self.parse_unary()), op.line)
        return self.parse_postfix()

    def parse_postfix(self):
        node = self.parse_atom()
        while True:
            tok = self.cur()
            if tok.kind == "OP" and tok.value == "(":
                self.eat()
                args = []
                if not (self.cur().kind == "OP" and self.cur().value == ")"):
                    while True:
                        args.append(self.parse_expr())
                        if self.cur().kind == "OP" and self.cur().value == ",":
                            self.eat()
                        else:
                            break
                self.eat("OP", ")")
                node = self.mark(("call", node, args), tok.line)
            elif tok.kind == "OP" and tok.value == "[":
                self.eat()
                idx = self.parse_expr()
                self.eat("OP", "]")
                node = self.mark(("index", node, idx), tok.line)
            elif tok.kind == "OP" and tok.value == ".":
                self.eat()
                name = self.eat("NAME").value
                node = self.mark(("attr", node, name), tok.line)
            else:
                break
        return node

    def parse_atom(self):
        tok = self.cur()
        if tok.kind == "NUMBER":
            self.eat()
            return self.mark(("num", tok.value), tok.line)
        if tok.kind == "STRING":
            self.eat()
            return self.mark(("str", tok.value), tok.line)
        if tok.kind == "KW" and tok.value == "истина":
            self.eat()
            return self.mark(("bool", True), tok.line)
        if tok.kind == "KW" and tok.value == "ложь":
            self.eat()
            return self.mark(("bool", False), tok.line)
        if tok.kind == "KW" and tok.value == "пусто":
            self.eat()
            return self.mark(("null", None), tok.line)
        if tok.kind == "KW" and tok.value == "параллельно":
            self.eat()
            self.end_stmt(None, tok.line)
            body = self.parse_indented_block()
            return self.mark(("parallel", body), tok.line)
        if tok.kind == "NAME":
            self.eat()
            return self.mark(("var", tok.value), tok.line)
        if tok.kind == "OP" and tok.value == "(":
            self.eat()
            e = self.parse_expr()
            self.eat("OP", ")")
            return e
        if tok.kind == "OP" and tok.value == "[":
            self.eat()
            items = []
            if not (self.cur().kind == "OP" and self.cur().value == "]"):
                while True:
                    items.append(self.parse_expr())
                    if self.cur().kind == "OP" and self.cur().value == ",":
                        self.eat()
                    else:
                        break
            self.eat("OP", "]")
            return self.mark(("list", items), tok.line)
        raise LiraError(tok.line, f"неожиданный токен {tok.value!r}", "проверь выражение")


def parse_source(src):
    return Parser(lex(src)).parse()
# ---------- Значения ----------
class Result:
    """Результат[Т]: успех(value) или ошибка(message)."""
    def __init__(self, ok, value=None, error=None):
        self.ok, self.value, self.error = ok, value, error
    def __bool__(self):
        return self.ok
    def __eq__(self, other):
        if not isinstance(other, Result):
            return NotImplemented
        if self.ok != other.ok:
            return False
        return self.value == other.value if self.ok else self.error == other.error
    def __hash__(self):
        try:
            return hash((self.ok, self.value, self.error))
        except TypeError:
            return hash((self.ok, repr(self.value), repr(self.error)))
    def __str__(self):
        return f"успех({self.value})" if self.ok else f"ошибка({self.error!r})"
    __repr__ = __str__


class Option:
    """МожетБыть[Т]: есть(value) или нет()."""
    def __init__(self, has, value=None):
        self.has, self.value = has, value
    def __bool__(self):
        return self.has
    def __eq__(self, other):
        if not isinstance(other, Option):
            return NotImplemented
        if self.has != other.has:
            return False
        return not self.has or self.value == other.value
    def __hash__(self):
        try:
            return hash((self.has, self.value))
        except TypeError:
            return hash((self.has, repr(self.value)))
    def __str__(self):
        return f"есть({self.value})" if self.has else "нет()"
    __repr__ = __str__


class Module:
    """Пространство имён импортированного модуля."""
    def __init__(self, name, env):
        self.name, self.env = name, env
    def get(self, attr):
        try:
            return self.env.get(attr)
        except NameError:
            raise LiraError(None, f"в модуле {self.name!r} нет имени {attr!r}",
                            "проверь имя функции или переменной") from None
    def __str__(self):
        return f"<модуль {self.name}>"
    __repr__ = __str__


def type_name_ru(v):
    if isinstance(v, bool): return "логическое"
    if isinstance(v, (int, float)): return "число"
    if isinstance(v, str): return "строка"
    if isinstance(v, list): return "список"
    if v is None: return "пусто"
    if isinstance(v, Result): return "Результат"
    if isinstance(v, Option): return "МожетБыть"
    if isinstance(v, Module): return "модуль"
    if callable(v): return "функция"
    return type(v).__name__


# ---------- Окружение ----------
class Env:
    def __init__(self, parent=None, lines=None, base_dir=None):
        self.vars, self.mutable = {}, set()
        self.parent = parent
        self.lines = lines if lines is not None else (parent.lines if parent else {})
        self.base_dir = base_dir if base_dir is not None else (parent.base_dir if parent else os.getcwd())

    def get(self, n):
        if n in self.vars:
            return self.vars[n]
        if self.parent:
            return self.parent.get(n)
        raise NameError(f"переменная {n!r} не определена")

    def set(self, n, v, mutable):
        if not mutable and n in self.vars and n not in self.mutable:
            raise NameError(f"{n!r} — константа, объяви через 'изменяемое {n} = ...'")
        self.vars[n] = v
        if mutable:
            self.mutable.add(n)

    def line_of(self, node):
        return self.lines.get(id(node))


class ReturnSignal(Exception):
    def __init__(self, v):
        self.v = v


def call_function(f, args, line, env=None):
    if not callable(f):
        raise LiraError(line, f"значение типа {type_name_ru(f)} не является функцией",
                        "проверь имя функции справа от вызова")
    params = getattr(f, "lira_params", None)
    if params is not None and len(args) != len(params):
        raise LiraError(line, f"функция {getattr(f, 'lira_name', '?')} ожидает {len(params)} арг., получено {len(args)}",
                        "проверь число аргументов")
    try:
        return f(*args)
    except LiraError:
        raise
    except TypeError as e:
        raise LiraError(line, f"ошибка вызова функции: {e}", "проверь число и типы аргументов") from None


# ---------- Выполнение ----------
def run(node, env):
    try:
        return _run(node, env)
    except ReturnSignal:
        raise
    except LiraError as e:
        if e.line is None:
            e.line = env.line_of(node)
        raise
    except NameError as e:
        raise LiraError(env.line_of(node), str(e), "проверь имя переменной") from None
    except ZeroDivisionError:
        raise LiraError(env.line_of(node), "деление на ноль", "проверь делитель") from None
    except Exception as e:
        raise LiraError(env.line_of(node), f"ошибка выполнения: {e}", "проверь типы и значения") from None


def _run(node, env):
    k = node[0]
    if k == "program":
        result = None
        for s in node[1]:
            result = run(s, env)
        return result
    if k == "expr":
        return eval(node[1], env)
    if k == "assign":
        _, name, expr, mutable, vtype = node
        env.set(name, eval(expr, env), mutable)
        return None
    if k == "return":
        raise ReturnSignal(eval(node[1], env))
    if k == "if":
        _, cond, then, other = node
        branch = then if eval(cond, env) else other
        result = None
        for s in branch:
            result = run(s, env)
        return result
    if k == "while":
        _, cond, body = node
        while eval(cond, env):
            for s in body:
                run(s, env)
        return None
    if k == "for":
        _, var, it, body = node
        for v in eval(it, env):
            env.set(var, v, True)
            for s in body:
                run(s, env)
        return None
    if k == "func":
        _, name, params, body, ptypes, ret = node
        def f(*args):
            if len(args) != len(params):
                raise LiraError(None, f"функция {name} ожидает {len(params)} арг., получено {len(args)}",
                                "проверь число аргументов")
            local = Env(env)
            for p, a in zip(params, args):
                local.set(p, a, True)
            result = None
            try:
                for s in body:
                    result = run(s, local)
            except ReturnSignal as r:
                return r.v
            return result
        f.lira_name, f.lira_params = name, params
        env.set(name, f, False)
        return None
    if k == "import":
        _, path, alias = node
        module = load_module(path, env, env.line_of(node))
        env.set(alias or module.name, module, False)
        return None
    raise LiraError(env.line_of(node), f"неизвестный узел {k}", "сообщи об ошибке в интерпретаторе")


def eval(node, env):
    try:
        return _eval(node, env)
    except ReturnSignal:
        raise
    except LiraError as e:
        if e.line is None:
            e.line = env.line_of(node)
        raise
    except NameError as e:
        raise LiraError(env.line_of(node), str(e), "проверь имя переменной") from None
    except ZeroDivisionError:
        raise LiraError(env.line_of(node), "деление на ноль", "проверь делитель") from None
    except IndexError:
        raise LiraError(env.line_of(node), "индекс вне границ", "проверь длину списка или строки") from None
    except KeyError as e:
        raise LiraError(env.line_of(node), f"нет ключа {e}", "проверь ключ") from None
    except TypeError as e:
        raise LiraError(env.line_of(node), f"несовместимые типы: {e}", "проверь типы операндов") from None
    except ValueError as e:
        raise LiraError(env.line_of(node), f"неверное значение: {e}", "проверь аргументы") from None
    except AttributeError as e:
        raise LiraError(env.line_of(node), f"нет такого поля: {e}", "проверь имя поля") from None
    except OSError as e:
        raise LiraError(env.line_of(node), f"ошибка ввода-вывода: {e}", "проверь путь или сеть") from None


def _eval(node, env):
    k = node[0]
    if k == "num":
        return node[1]
    if k == "str":
        return node[1]
    if k == "bool":
        return node[1]
    if k == "null":
        return None
    if k == "var":
        return env.get(node[1])
    if k == "list":
        return [eval(x, env) for x in node[1]]
    if k == "unop":
        op, v = node[1], eval(node[2], env)
        if op == "-":
            return -v
        if op == "не":
            return not v
    if k == "binop":
        op = node[1]
        if op == "и":
            return eval(node[2], env) and eval(node[3], env)
        if op == "или":
            return eval(node[2], env) or eval(node[3], env)
        a, b = eval(node[2], env), eval(node[3], env)
        if op == "+":
            if isinstance(a, str) or isinstance(b, str):
                return str(a) + str(b)
            return a + b
        if op == "-": return a - b
        if op == "*": return a * b
        if op == "/": return a / b
        if op == "%": return a % b
        if op == "==": return a == b
        if op == "!=": return a != b
        if op == "<": return a < b
        if op == ">": return a > b
        if op == "<=": return a <= b
        if op == ">=": return a >= b
    if k == "pipe":
        _, left_node, right_node, line = node
        value = eval(left_node, env)
        if right_node[0] == "call":
            f = eval(right_node[1], env)
            args = [value] + [eval(a, env) for a in right_node[2]]
        else:
            f = eval(right_node, env)
            args = [value]
        return call_function(f, args, line, env)
    if k == "call":
        f = eval(node[1], env)
        args = [eval(a, env) for a in node[2]]
        return call_function(f, args, env.line_of(node), env)
    if k == "index":
        obj = eval(node[1], env)
        idx = eval(node[2], env)
        if not isinstance(idx, int) or isinstance(idx, bool):
            raise LiraError(env.line_of(node), f"индекс должен быть целым числом, получено {type_name_ru(idx)}",
                            "используй целое число")
        try:
            return obj[idx]
        except IndexError:
            limit = len(obj) - 1 if hasattr(obj, "__len__") else "?"
            raise LiraError(env.line_of(node), f"индекс {idx} вне границ",
                            f"допустимый диапазон: 0..{limit}") from None
    if k == "attr":
        obj = eval(node[1], env)
        if isinstance(obj, Module):
            return obj.get(node[2])
        raise LiraError(env.line_of(node), f"у значения типа {type_name_ru(obj)} нет поля {node[2]!r}",
                        "поля есть только у модулей")
    if k == "parallel":
        body = node[1]
        tasks = []
        for s in body:
            if s[0] != "expr":
                raise LiraError(env.line_of(s), "в параллельно допустимы только выражения",
                                "убери присваивания и определения функций из блока")
            tasks.append(s[1])
        if not tasks:
            return []
        if sys.platform == "emscripten":
            return [eval(t, env) for t in tasks]
        try:
            pool = ThreadPoolExecutor(max_workers=min(8, len(tasks)))
        except RuntimeError:
            return [eval(t, env) for t in tasks]
        try:
            futures = [pool.submit(eval, t, env) for t in tasks]
            results = []
            for i, future in enumerate(futures, 1):
                try:
                    results.append(future.result())
                except LiraError as e:
                    if "элемент" not in (e.hint or ""):
                        e.hint = (e.hint + "; " if e.hint else "") + f"элемент {i} блока параллельно"
                    raise
            return results
        finally:
            pool.shutdown(wait=True)
    raise LiraError(env.line_of(node), f"неизвестное выражение {k}", "сообщи об ошибке в интерпретаторе")


# ---------- Модули ----------
MODULE_CACHE = {}
MODULE_LOADING = []


def module_default_name(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    name = re.sub(r"[^A-Za-zА-Яа-яЁё0-9_]", "_", stem)
    if not name or name[0].isdigit():
        name = "_" + name
    return name


def load_module(path, parent_env, line):
    base = parent_env.base_dir
    full = path if os.path.isabs(path) else os.path.normpath(os.path.join(base, path))
    if not os.path.exists(full) and not full.endswith(".lira"):
        candidate = full + ".lira"
        if os.path.exists(candidate):
            full = candidate
    if not os.path.exists(full):
        raise LiraError(line, f"модуль не найден: {path}", f"проверь путь относительно {base}")
    key = os.path.realpath(full)
    if key in MODULE_LOADING:
        chain = " -> ".join(module_default_name(p) for p in MODULE_LOADING + [key])
        raise LiraError(line, f"циклический импорт: {chain}",
                        "разорви цикл: вынеси общее в третий модуль")
    if key in MODULE_CACHE:
        return MODULE_CACHE[key]
    try:
        with open(key, encoding="utf-8") as f:
            src = f.read()
    except OSError as e:
        raise LiraError(line, f"не удалось прочитать модуль {path}: {e}", "проверь права на файл") from None
    MODULE_LOADING.append(key)
    try:
        try:
            ast = parse_source(src)
        except LiraError as e:
            e.source, e.file = src, key
            e.hint = (e.hint + "; " if e.hint else "") + f"ошибка в модуле {module_default_name(key)}"
            raise
        menv = Env(lines=ast[2], base_dir=os.path.dirname(key))
        make_builtins(menv)
        module = Module(module_default_name(key), menv)
        MODULE_CACHE[key] = module
        try:
            run(ast, menv)
        except LiraError as e:
            if e.source is None:
                e.source, e.file = src, key
            if "ошибка в модуле" not in (e.hint or "") and not e.message.startswith("циклический импорт"):
                e.hint = (e.hint + "; " if e.hint else "") + f"ошибка в модуле {module_default_name(key)}"
            raise
        return module
    except Exception:
        MODULE_CACHE.pop(key, None)
        raise
    finally:
        MODULE_LOADING.remove(key)


def run_source(src, base_dir=None, env=None):
    ast = parse_source(src)
    if env is None:
        env = Env(lines=ast[2], base_dir=base_dir or os.getcwd())
        make_builtins(env)
    else:
        env.lines.update(ast[2])
        if base_dir:
            env.base_dir = base_dir
    try:
        run(ast, env)
    except ReturnSignal:
        pass
    return env


# ---------- Встроенные функции ----------
def _печать(*args):
    print(*args)


def _длина(x):
    return len(x)


def _тип(x):
    return type_name_ru(x)


def _строка(x):
    return str(x)


def _число(x):
    if isinstance(x, bool):
        return 1 if x else 0
    if isinstance(x, (int, float)):
        return x
    if isinstance(x, str):
        s = x.strip()
        try:
            return int(s) if re.fullmatch(r"[+-]?\d+", s) else float(s)
        except ValueError:
            raise LiraError(None, f"не удалось превратить {x!r} в число", "используй число(...)") from None
    raise LiraError(None, f"не удалось превратить {type_name_ru(x)} в число", "используй число(...)")


def _логическое(x):
    return bool(x)


def _диапазон(*args):
    try:
        if len(args) == 1:
            return list(range(int(args[0])))
        if len(args) == 2:
            return list(range(int(args[0]), int(args[1])))
        if len(args) == 3:
            return list(range(int(args[0]), int(args[1]), int(args[2])))
    except (TypeError, ValueError):
        raise LiraError(None, "диапазон ожидает целые числа", "диапазон(5), диапазон(1, 5) или диапазон(1, 10, 2)") from None
    raise LiraError(None, "диапазон ожидает 1, 2 или 3 аргумента", "диапазон(5), диапазон(1, 5) или диапазон(1, 10, 2)")


def _сумма(lst):
    return sum(lst)


def _абс(x):
    try:
        return abs(x)
    except TypeError:
        raise LiraError(None, "абс ожидает число", "пример: абс(-5)") from None


def _округлить(x, digits=0):
    try:
        digits = int(digits)
        return round(float(x)) if digits == 0 else round(float(x), digits)
    except (TypeError, ValueError):
        raise LiraError(None, "округлить ожидает число и число знаков",
                        "пример: округлить(3.14159, 2)") from None


def _степень(x, y):
    try:
        result = x ** y
    except TypeError:
        raise LiraError(None, "степень ожидает два числа", "пример: степень(2, 10)") from None
    if isinstance(result, complex):
        raise LiraError(None, "степень дала комплексное число",
                        "проверь основание и показатель")
    return result


def _корень(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        raise LiraError(None, "корень ожидает число", "пример: корень(81)") from None
    if x < 0:
        raise LiraError(None, "корень из отрицательного числа", "проверь знак аргумента")
    return math.sqrt(x)


def _случайный_выбор(lst):
    if not lst:
        raise LiraError(None, "случайный_выбор не работает с пустым списком",
                        "проверь длину списка")
    return random.choice(lst)


def _мин(lst):
    if not lst:
        raise LiraError(None, "мин() не работает с пустым списком", "проверь длину списка")
    return min(lst)


def _макс(lst):
    if not lst:
        raise LiraError(None, "макс() не работает с пустым списком", "проверь длину списка")
    return max(lst)


def _сортировать(lst):
    return sorted(lst)


def _обратить(x):
    return x[::-1]


def _добавить(lst, x):
    lst.append(x)
    return lst


def _вставить(lst, i, x):
    lst.insert(int(i), x)
    return lst


def _удалить(lst, i):
    del lst[int(i)]
    return lst


def _отобразить(lst, f):
    return [call_function(f, [x], None) for x in lst]


def _фильтр(lst, f):
    return [x for x in lst if call_function(f, [x], None)]


def _свернуть(lst, init, f):
    acc = init
    for x in lst:
        acc = call_function(f, [acc, x], None)
    return acc


def _разбить(s, sep=None):
    return str(s).split() if sep is None else str(s).split(str(sep))


def _соединить(lst, sep=""):
    return str(sep).join(str(x) for x in lst)


def _обрезать(s):
    return str(s).strip()


def _верх(s):
    return str(s).upper()


def _низ(s):
    return str(s).lower()


def _содержит(container, item):
    return item in container


def _заменить(s, old, new):
    return str(s).replace(str(old), str(new))


def _найти(s, sub):
    return str(s).find(str(sub))


def _первый(lst):
    if not lst:
        raise LiraError(None, "первый() не работает с пустым списком", "проверь длину списка")
    return lst[0]


def _последний(lst):
    if not lst:
        raise LiraError(None, "последний() не работает с пустым списком", "проверь длину списка")
    return lst[-1]


def _json_строка(x):
    return json.dumps(x, ensure_ascii=False)


def _json_разбор(s):
    return json.loads(s)


def _json_попытка(s):
    try:
        return Result(True, value=json.loads(str(s)))
    except Exception as e:
        return Result(False, error=f"не удалось разобрать JSON: {e}")


def _поле(obj, key):
    if isinstance(obj, dict):
        return obj.get(str(key))
    if isinstance(obj, list):
        try:
            index = int(key)
        except (TypeError, ValueError):
            raise LiraError(None, f"поле() ожидает целый индекс для списка, получено {key!r}",
                            "используй число") from None
        if 0 <= index < len(obj):
            return obj[index]
        raise LiraError(None, f"поле(): индекс {index} вне границ", f"допустимо 0..{len(obj) - 1}")
    raise LiraError(None, f"поле() не работает с типом {type_name_ru(obj)}",
                    "поле нужно для JSON-объектов и списков")


def _json_путь(obj, path):
    current = obj
    for part in str(path).split("."):
        if part == "":
            continue
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list):
            try:
                index = int(part)
            except (TypeError, ValueError):
                return None
            if not 0 <= index < len(current):
                return None
            current = current[index]
        else:
            return None
        if current is None:
            return None
    return current


def _файл_есть(path):
    return os.path.exists(str(path))


def _файл_читать(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _файл_писать(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(text))
    return None


def _сохранить(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return None


def _загрузить(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _байты(s):
    return len(str(s).encode("utf-8"))


def _http_получить(url, timeout=10):
    url = str(url)
    if not (url.startswith("http://") or url.startswith("https://")):
        raise LiraError(None, "URL должен начинаться с http:// или https://", "проверь адрес")
    req = urllib.request.Request(url, headers={"User-Agent": "Lira/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
            raw = resp.read(2_000_000)
            charset = resp.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, errors="replace")
    except Exception as e:
        raise LiraError(None, f"не удалось получить {url}: {e}", "проверь адрес и сеть") from None


def _http_попытка(url, timeout=10):
    try:
        return Result(True, value=_http_получить(url, timeout))
    except LiraError as e:
        return Result(False, error=str(e))


def _html_текст(s):
    text = re.sub(r"(?is)<(script|style)\b.*?>.*?</\1>", " ", str(s))
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html_module.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _html_ссылки(s, base=""):
    result = []
    for match in re.finditer(r"(?is)<a\b([^>]*)>(.*?)</a>", str(s)):
        attrs, body = match.group(1), match.group(2)
        href_match = re.search(r"""(?is)href\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", attrs)
        if not href_match:
            continue
        href = next((g for g in href_match.groups() if g is not None), "")
        href = html_module.unescape(href.strip())
        if href.startswith("//"):
            href = "https:" + href
        elif href.startswith("/") and base:
            href = urllib.parse.urljoin(str(base), href)
        title = re.sub(r"(?s)<[^>]+>", " ", body)
        title = html_module.unescape(re.sub(r"\s+", " ", title)).strip()
        result.append([href, title])
    return result


def _url_кодировать(s):
    return urllib.parse.quote_plus(str(s))


def _url_путь(s):
    return urllib.parse.quote(str(s), safe="")


def _url_параметр(url, name):
    query = urllib.parse.parse_qs(urllib.parse.urlparse(str(url)).query)
    values = query.get(str(name))
    return values[0] if values else ""


def _слова(text):
    return re.findall(r"[A-Za-zА-Яа-яЁё0-9]+", str(text).lower())


_STEM_SUFFIXES = (
    "ется", "ются", "ится", "ятся", "ться", "ешь", "ишь", "ете", "ите",
    "иями", "ями", "ами", "ыми", "ими", "ого", "ему", "ому", "его",
    "ах", "ях", "ов", "ев", "ий", "ый", "ая", "ое", "ые", "ие",
    "ой", "ей", "ую", "юю", "ом", "ем", "ам", "ям", "ет", "ут",
    "ют", "ит", "ат", "ят", "ы", "и", "а", "я", "о", "е", "у", "ю", "ь",
)


def _stem(word):
    for suffix in _STEM_SUFFIXES:
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[:-len(suffix)]
    return word


def _основы(text):
    return [_stem(w) for w in _слова(text)]


def _частоты(text):
    counts = {}
    for word in _основы(text):
        counts[word] = counts.get(word, 0) + 1
    return counts


def _коды(text):
    counts = _частоты(text)
    return [[w, c] for w, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def _похожесть(a, b):
    ca, cb = _частоты(a), _частоты(b)
    if not ca or not cb:
        return 0.0
    dot = sum(v * cb.get(k, 0) for k, v in ca.items())
    na = sum(v * v for v in ca.values()) ** 0.5
    nb = sum(v * v for v in cb.values()) ** 0.5
    return 0.0 if na == 0 or nb == 0 else dot / (na * nb)


def _совпадение(a, b):
    qa, tb = set(_основы(a)), set(_основы(b))
    common = qa & tb
    if not common:
        return 0.0
    total = sum(len(w) for w in qa)
    return sum(len(w) for w in common) / total if total else 0.0


def _успех(x):
    return Result(True, value=x)


def _ошибка(msg):
    return Result(False, error=str(msg))


def _ensure_result(r):
    if not isinstance(r, Result):
        raise LiraError(None, f"ожидался Результат, получено {type_name_ru(r)}", "используй успех(...) или ошибка(...)")


def _это_успех(r):
    _ensure_result(r)
    return r.ok


def _это_ошибка(r):
    _ensure_result(r)
    return not r.ok


def _значение(r):
    _ensure_result(r)
    if not r.ok:
        raise LiraError(None, f"Результат содержит ошибку: {r.error}", "обработай через при_ошибке или проверь это_успех")
    return r.value


def _текст_ошибки(r):
    _ensure_result(r)
    return "" if r.ok else str(r.error)


def _при_успехе(r, f):
    _ensure_result(r)
    return call_function(f, [r.value], None) if r.ok else r


def _при_ошибке(r, f):
    _ensure_result(r)
    return r if r.ok else call_function(f, [r.error], None)


def _есть(x):
    return Option(True, x)


def _нет():
    return Option(False, None)


def _ensure_option(o):
    if not isinstance(o, Option):
        raise LiraError(None, f"ожидалось МожетБыть, получено {type_name_ru(o)}", "используй есть(...) или нет()")


def _это_есть(o):
    _ensure_option(o)
    return o.has


def _это_нет(o):
    _ensure_option(o)
    return not o.has


def _значение_или(o, default):
    _ensure_option(o)
    return o.value if o.has else default


def _при_есть(o, f):
    _ensure_option(o)
    return call_function(f, [o.value], None) if o.has else o


def _при_нет(o, f):
    _ensure_option(o)
    return o if o.has else call_function(f, [], None)


def _развернуть(o):
    _ensure_option(o)
    if not o.has:
        raise LiraError(None, "ожидалось значение, а получено нет()", "проверь через это_есть или значение_или")
    return o.value


def _безопасно(x):
    if isinstance(x, Option):
        return x
    return Option(False, None) if x is None else Option(True, x)


def _время():
    return time.time()


def _случайный():
    return random.random()


def _пауза(sec):
    time.sleep(float(sec))
    return None


def _ввод(prompt=""):
    return input(str(prompt))


def make_builtins(env):
    builtins = {
        "печать": _печать, "длина": _длина, "тип": _тип, "строка": _строка,
        "число": _число, "логическое": _логическое, "диапазон": _диапазон,
        "сумма": _сумма, "абс": _абс, "округлить": _округлить,
        "степень": _степень, "корень": _корень, "случайный_выбор": _случайный_выбор,
        "мин": _мин, "макс": _макс, "сортировать": _сортировать,
        "обратить": _обратить, "добавить": _добавить, "вставить": _вставить,
        "удалить": _удалить, "отобразить": _отобразить, "фильтр": _фильтр,
        "свернуть": _свернуть, "разбить": _разбить, "соединить": _соединить,
        "обрезать": _обрезать, "верх": _верх, "низ": _низ,
        "содержит": _содержит, "заменить": _заменить, "найти": _найти,
        "первый": _первый, "последний": _последний,
        "json_строка": _json_строка, "json_разбор": _json_разбор,
        "json_попытка": _json_попытка, "поле": _поле, "json_путь": _json_путь,
        "файл_есть": _файл_есть, "файл_читать": _файл_читать, "файл_писать": _файл_писать,
        "сохранить": _сохранить, "загрузить": _загрузить, "байты": _байты,
        "http_получить": _http_получить, "http_попытка": _http_попытка,
        "html_текст": _html_текст, "html_ссылки": _html_ссылки,
        "url_кодировать": _url_кодировать, "url_путь": _url_путь, "url_параметр": _url_параметр,
        "слова": _слова, "основы": _основы, "коды": _коды,
        "похожесть": _похожесть, "совпадение": _совпадение,
        "успех": _успех, "ошибка": _ошибка, "это_успех": _это_успех,
        "это_ошибка": _это_ошибка, "значение": _значение,
        "текст_ошибки": _текст_ошибки, "при_успехе": _при_успехе,
        "при_ошибке": _при_ошибке, "есть": _есть, "нет": _нет,
        "это_есть": _это_есть, "это_нет": _это_нет,
        "значение_или": _значение_или, "при_есть": _при_есть,
        "при_нет": _при_нет, "развернуть": _развернуть, "безопасно": _безопасно,
        "время": _время, "случайный": _случайный, "пауза": _пауза, "ввод": _ввод,
    }
    for name, fn in builtins.items():
        env.set(name, fn, False)


BUILTIN_RETURN = {
    "печать": "пусто", "длина": "число", "тип": "строка", "строка": "строка",
    "число": "число", "логическое": "логическое", "диапазон": "список[число]",
    "сумма": "число", "абс": "число", "округлить": "число", "степень": "число",
    "корень": "число", "случайный_выбор": "любой",
    "мин": "любой", "макс": "любой", "сортировать": "список[любой]",
    "обратить": "список[любой]", "добавить": "список[любой]", "вставить": "список[любой]",
    "удалить": "список[любой]", "отобразить": "список[любой]", "фильтр": "список[любой]",
    "свернуть": "любой", "разбить": "список[строка]", "соединить": "строка",
    "обрезать": "строка", "верх": "строка", "низ": "строка", "содержит": "логическое",
    "заменить": "строка", "найти": "число", "первый": "любой", "последний": "любой",
    "json_строка": "строка", "json_разбор": "любой", "json_попытка": "Результат[любой]",
    "поле": "любой", "json_путь": "любой", "файл_есть": "логическое",
    "файл_читать": "строка", "файл_писать": "пусто", "сохранить": "пусто",
    "загрузить": "любой", "байты": "число",
    "http_получить": "строка", "http_попытка": "Результат[строка]",
    "html_текст": "строка", "html_ссылки": "список[список[строка]]",
    "url_кодировать": "строка", "url_путь": "строка", "url_параметр": "строка",
    "слова": "список[строка]",
    "основы": "список[строка]", "коды": "список[список[любой]]",
    "похожесть": "число", "совпадение": "число",
    "успех": "Результат[любой]", "ошибка": "Результат[любой]",
    "это_успех": "логическое", "это_ошибка": "логическое", "значение": "любой",
    "текст_ошибки": "строка", "при_успехе": "любой", "при_ошибке": "любой",
    "есть": "МожетБыть[любой]", "нет": "МожетБыть[любой]",
    "это_есть": "логическое", "это_нет": "логическое", "значение_или": "любой",
    "при_есть": "любой", "при_нет": "любой", "развернуть": "любой",
    "безопасно": "МожетБыть[любой]", "время": "число", "случайный": "число",
    "пауза": "пусто", "ввод": "строка",
}
BUILTIN_NAMES = set(BUILTIN_RETURN)


# ---------- Вывод типов ----------
def t_join(a, b):
    if a == b:
        return a
    if a in (None, "любой"):
        return b or "любой"
    if b in (None, "любой"):
        return a
    if a == "пусто":
        return b
    if b == "пусто":
        return a
    if a.startswith("список[") and b.startswith("список["):
        return "список[" + t_join(a[7:-1], b[7:-1]) + "]"
    return "любой"


def t_inner(t, wrapper):
    prefix = wrapper + "["
    return t[len(prefix):-1] if t.startswith(prefix) and t.endswith("]") else None


def t_compatible(ann, inferred):
    if ann is None or inferred is None:
        return True
    if ann in ("любой", "модуль", "Результат", "МожетБыть"):
        return True
    if inferred in ("любой", "модуль", "Результат", "МожетБыть"):
        return True
    if ann == inferred:
        return True
    if ann.startswith("список[") and inferred.startswith("список["):
        return t_compatible(ann[7:-1], inferred[7:-1])
    if ann.startswith("Результат[") and inferred.startswith("Результат["):
        return t_compatible(ann[10:-1], inferred[10:-1])
    if ann.startswith("МожетБыть[") and inferred.startswith("МожетБыть["):
        return t_compatible(ann[10:-1], inferred[10:-1])
    return False


class TypeInferencer:
    def __init__(self, ast):
        self.ast = ast
        self.lines = ast[2]
        self.funcs = {}
        self.globals = {}
        self.diagnostics = []
        self._current_returns = None
        self._collect(ast[1])

    def _collect(self, stmts):
        for stmt in stmts:
            if stmt[0] == "func":
                _, name, params, body, ptypes, ret = stmt
                ptypes = list(ptypes or [])
                while len(ptypes) < len(params):
                    ptypes.append(None)
                self.funcs[name] = {
                    "params": params, "ptypes": ptypes,
                    "ret_ann": ret, "ret": ret or "любой", "node": stmt,
                }

    def run(self):
        self._infer_functions()
        self._infer_top()
        return self

    def _infer_functions(self):
        for _ in range(4):
            for name, sig in self.funcs.items():
                local = {p: (t or "любой") for p, t in zip(sig["params"], sig["ptypes"])}
                self._current_returns = []
                last = self._infer_block(sig["node"][3], local)
                if self._current_returns:
                    ret = "любой"
                    for t in self._current_returns:
                        ret = t_join(ret, t)
                else:
                    ret = last
                if sig["ret_ann"] is None:
                    sig["ret"] = t_join(sig["ret"], ret)
                else:
                    sig["ret"] = sig["ret_ann"]
                    if not t_compatible(sig["ret_ann"], ret):
                        self._diag(sig["node"], f"функция {name} объявлена как {sig['ret_ann']}, а возвращает {ret}")
        self._current_returns = None

    def _infer_top(self):
        self._current_returns = None
        for stmt in self.ast[1]:
            self._infer_stmt(stmt, self.globals)

    def _infer_block(self, stmts, env_types):
        result = "пусто"
        for stmt in stmts:
            result = self._infer_stmt(stmt, env_types)
        return result

    def _infer_stmt(self, node, env_types):
        k = node[0]
        if k == "assign":
            _, name, expr, mutable, vtype = node
            t = self._infer_expr(expr, env_types)
            if vtype is not None and not t_compatible(vtype, t):
                self._diag(node, f"'{name}' объявлена как {vtype}, а значение имеет тип {t}")
            env_types[name] = vtype or t
            return t
        if k == "func":
            _, name, params, body, ptypes, ret = node
            env_types[name] = "функция"
            return "функция"
        if k == "if":
            _, cond, then, other = node
            self._infer_expr(cond, env_types)
            t1 = self._infer_block(then, dict(env_types))
            t2 = self._infer_block(other, dict(env_types))
            return t_join(t1, t2)
        if k == "while":
            _, cond, body = node
            self._infer_expr(cond, env_types)
            self._infer_block(body, dict(env_types))
            return "пусто"
        if k == "for":
            _, var, it, body = node
            t = self._infer_expr(it, env_types)
            inner = t[7:-1] if t.startswith("список[") else "любой"
            local = dict(env_types)
            local[var] = inner
            self._infer_block(body, local)
            return "пусто"
        if k == "return":
            t = self._infer_expr(node[1], env_types)
            if self._current_returns is not None:
                self._current_returns.append(t)
            return t
        if k == "expr":
            return self._infer_expr(node[1], env_types)
        if k == "import":
            _, path, alias = node
            env_types[alias or module_default_name(path)] = "модуль"
            return "модуль"
        return "любой"

    def _infer_expr(self, node, env_types):
        k = node[0]
        if k == "num":
            return "число"
        if k == "str":
            return "строка"
        if k == "bool":
            return "логическое"
        if k == "null":
            return "пусто"
        if k == "list":
            t = "любой"
            for x in node[1]:
                t = t_join(t, self._infer_expr(x, env_types))
            return f"список[{t}]"
        if k == "var":
            name = node[1]
            if name in env_types:
                return env_types[name]
            if name in self.globals:
                return self.globals[name]
            if name in self.funcs or name in BUILTIN_RETURN:
                return "функция"
            return "любой"
        if k == "unop":
            return "число" if node[1] == "-" else "логическое"
        if k == "binop":
            op = node[1]
            if op in ("==", "!=", "<", ">", "<=", ">=", "и", "или"):
                return "логическое"
            a = self._infer_expr(node[2], env_types)
            b = self._infer_expr(node[3], env_types)
            if op == "+":
                if a == "строка" or b == "строка":
                    return "строка"
                if a.startswith("список[") and b.startswith("список["):
                    return t_join(a, b)
                return "число"
            return "число"
        if k == "call":
            return self._infer_call(node[1], node[2], env_types)
        if k == "pipe":
            _, left, right, line = node
            self._infer_expr(left, env_types)
            if right[0] == "call":
                return self._infer_call(right[1], [left] + right[2], env_types)
            return self._infer_call(right, [left], env_types)
        if k == "index":
            t = self._infer_expr(node[1], env_types)
            if t.startswith("список["):
                return t[7:-1]
            if t == "строка":
                return "строка"
            return "любой"
        if k == "attr":
            return "любой"
        if k == "parallel":
            t = "любой"
            for s in node[1]:
                if s[0] == "expr":
                    t = t_join(t, self._infer_expr(s[1], env_types))
            return f"список[{t}]"
        return "любой"

    def _infer_call(self, callee, args, env_types):
        arg_types = [self._infer_expr(a, env_types) for a in args]
        if callee[0] == "var":
            name = callee[1]
            if name == "успех" and arg_types:
                return f"Результат[{arg_types[0]}]"
            if name == "ошибка":
                return "Результат[любой]"
            if name == "есть" and arg_types:
                return f"МожетБыть[{arg_types[0]}]"
            if name == "нет":
                return "МожетБыть[любой]"
            if name in ("значение", "развернуть") and arg_types:
                wrapper = "Результат" if name == "значение" else "МожетБыть"
                return t_inner(arg_types[0], wrapper) or "любой"
            if name == "значение_или" and len(arg_types) >= 2:
                inner = t_inner(arg_types[0], "МожетБыть")
                return t_join(inner, arg_types[1]) if inner else "любой"
            if name in self.funcs:
                sig = self.funcs[name]
                for i, (ann, got) in enumerate(zip(sig["ptypes"], arg_types)):
                    if ann is not None and not t_compatible(ann, got):
                        self._diag(callee, f"аргумент {i + 1} функции {name} объявлен как {ann}, а получен {got}")
                return sig["ret"]
            if name in BUILTIN_RETURN:
                return BUILTIN_RETURN[name]
        return "любой"

    def _diag(self, node, message):
        item = (self.lines.get(id(node)), message)
        if item not in self.diagnostics:
            self.diagnostics.append(item)

    def report(self):
        out = []
        for name, sig in self.funcs.items():
            params = ", ".join(f"{p}: {t or 'любой'}" for p, t in zip(sig["params"], sig["ptypes"]))
            out.append(f"функция {name}({params}) -> {sig['ret']}")
        for name, t in self.globals.items():
            out.append(f"{name}: {t}")
        return "\n".join(out) if out else "Типы не обнаружены."


# ---------- Форматтер ----------
def _split_comment(line):
    in_string = False
    escaped = False
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_string:
            escaped = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if ch == "#" and not in_string:
            return line[:i], line[i:]
    return line, ""


def _normalize_code(code):
    indent = code[:len(code) - len(code.lstrip())]
    body = code[len(indent):]
    parts = re.split(r'("(?:\\.|[^"\\])*")', body)
    for i in range(0, len(parts), 2):
        seg = parts[i]
        seg = re.sub(r"\s*\|\>\s*", " |> ", seg)
        seg = re.sub(r"\s*->\s*", " -> ", seg)
        seg = re.sub(r"\s*:\s*", ": ", seg)
        seg = re.sub(r"(?<![=!<>])\s*=\s*(?!=)", " = ", seg)
        seg = re.sub(r"\s*(==|!=|<=|>=)\s*", r" \1 ", seg)
        seg = re.sub(r"(?<=[\w\)\]])\s*([+*/%<>])(?!=)\s*", r" \1 ", seg)
        seg = re.sub(r"(?<=[\w\)\]])\s*-(?!>)\s*", " - ", seg)
        seg = re.sub(r"\(\s*", "(", seg)
        seg = re.sub(r"\s*\)", ")", seg)
        seg = re.sub(r"\[\s*", "[", seg)
        seg = re.sub(r"\s*\]", "]", seg)
        seg = re.sub(r",\s*", ", ", seg)
        seg = re.sub(r"[ \t]{2,}", " ", seg)
        parts[i] = seg
    return indent + "".join(parts).rstrip()


def format_source(src):
    lines = src.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out, blanks = [], 0
    for raw in lines:
        line = raw.expandtabs(4).rstrip()
        if not line.strip():
            blanks += 1
            if blanks <= 2:
                out.append("")
            continue
        blanks = 0
        code, comment = _split_comment(line)
        code = _normalize_code(code)
        if comment:
            out.append((code.rstrip() + "  " + comment) if code.strip() else (code + comment))
        else:
            out.append(code)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n"


# ---------- Линтер ----------
def lint_source(src):
    warnings = []
    try:
        tokens = lex(src)
    except LiraError as e:
        return [(e.line, e.message)]

    names = [t for t in tokens if t.kind == "NAME"]
    counts = {}
    for t in names:
        counts[t.value] = counts.get(t.value, 0) + 1

    declared = {}
    imports = {}
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.kind == "KW" and t.value == "импорт":
            if i + 1 < len(tokens) and tokens[i + 1].kind == "STRING":
                path = tokens[i + 1].value
                alias = None
                if (i + 3 < len(tokens) and tokens[i + 2].kind == "KW"
                        and tokens[i + 2].value == "как" and tokens[i + 3].kind == "NAME"):
                    alias = tokens[i + 3].value
                imports[alias or module_default_name(path)] = t.line
        elif t.kind == "KW" and t.value == "функция":
            if i + 1 < len(tokens) and tokens[i + 1].kind == "NAME":
                declared[tokens[i + 1].value] = tokens[i + 1].line
            j = i + 2
            while j < len(tokens) and not (tokens[j].kind == "OP" and tokens[j].value == "("):
                j += 1
            j += 1
            while j < len(tokens) and not (tokens[j].kind == "OP" and tokens[j].value == ")"):
                prev = tokens[j - 1] if j > 0 else None
                if (tokens[j].kind == "NAME" and prev is not None
                        and prev.kind == "OP" and prev.value in ("(", ",")):
                    declared[tokens[j].value] = tokens[j].line
                j += 1
        elif t.kind == "KW" and t.value == "изменяемое":
            if i + 1 < len(tokens) and tokens[i + 1].kind == "NAME":
                declared[tokens[i + 1].value] = tokens[i + 1].line
        elif t.kind == "KW" and t.value == "для":
            if i + 1 < len(tokens) and tokens[i + 1].kind == "NAME":
                declared[tokens[i + 1].value] = tokens[i + 1].line
        elif t.kind == "NAME" and i + 1 < len(tokens) and tokens[i + 1].kind == "OP" and tokens[i + 1].value in ("=", ":"):
            declared[t.value] = t.line
        i += 1

    for name, line in declared.items():
        if counts.get(name, 0) <= 1:
            warnings.append((line, f"'{name}' объявлено, но не используется"))
        if name in BUILTIN_NAMES:
            warnings.append((line, f"'{name}' перекрывает встроенную функцию"))

    for name, line in imports.items():
        if counts.get(name, 0) <= 1:
            warnings.append((line, f"модуль '{name}' импортирован, но не используется"))

    for t in tokens:
        if t.kind == "KW" and t.value == "пусто":
            warnings.append((t.line, "пусто может привести к ошибке; используй есть(...)/нет()"))

    for idx, line in enumerate(src.splitlines(), 1):
        if len(line) > 100:
            warnings.append((idx, f"длинная строка ({len(line)} > 100)"))

    seen, result = set(), []
    for item in sorted(warnings, key=lambda x: (x[0] if x[0] is not None else 0, x[1])):
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


# ---------- REPL и запуск ----------
def repl():
    print("Лира REPL v2. Пустая строка — выход.")
    env = Env(base_dir=os.getcwd())
    make_builtins(env)
    buf = ""
    while True:
        try:
            line = input("лира> " if not buf else "...   ")
        except EOFError:
            print()
            break
        if not line.strip() and not buf:
            break
        buf += line + "\n"
        try:
            ast = parse_source(buf)
            env.lines.update(ast[2])
            run(ast, env)
            buf = ""
        except LiraError as e:
            msg = str(e)
            if "EOF" in msg or "ожидалось INDENT" in msg:
                continue
            print(format_error(e, buf))
            buf = ""
        except Exception as e:
            print("Ошибка:", e)
            buf = ""


def main(argv=None):
    parser = argparse.ArgumentParser(prog="lira", description="Лира v2 — учебный язык")
    parser.add_argument("file", nargs="?", help="файл .lira")
    parser.add_argument("--infer", action="store_true", help="показать выведенные типы")
    parser.add_argument("--strict-types", action="store_true", help="запустить с проверкой типов")
    parser.add_argument("--format", action="store_true", help="отформатировать файл")
    parser.add_argument("--write", action="store_true", help="записать формат обратно в файл")
    parser.add_argument("--lint", action="store_true", help="проверить файл линтером")
    parser.add_argument("--version", action="version", version="Лира 2.0")
    args = parser.parse_args(argv)

    if not args.file:
        repl()
        return

    try:
        with open(args.file, encoding="utf-8") as f:
            src = f.read()
    except OSError as e:
        print(f"Ошибка: не удалось прочитать {args.file}: {e}", file=sys.stderr)
        sys.exit(1)

    if args.format:
        formatted = format_source(src)
        if args.write:
            with open(args.file, "w", encoding="utf-8") as f:
                f.write(formatted)
        else:
            print(formatted, end="")
        return

    if args.lint:
        warnings = lint_source(src)
        for line, msg in warnings:
            print(f"Строка {line}: предупреждение: {msg}.")
        sys.exit(1 if warnings else 0)

    if args.infer or args.strict_types:
        try:
            ast = parse_source(src)
        except LiraError as e:
            print(format_error(e, src), file=sys.stderr)
            sys.exit(1)
        inf = TypeInferencer(ast).run()
        print(inf.report())
        for line, msg in inf.diagnostics:
            print(f"Строка {line}: ошибка типов: {msg}.")
        if args.strict_types and inf.diagnostics:
            sys.exit(1)
        if args.infer:
            return

    try:
        run_source(src, base_dir=os.path.dirname(os.path.abspath(args.file)))
    except LiraError as e:
        print(format_error(e, src), file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Внутренняя ошибка: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
