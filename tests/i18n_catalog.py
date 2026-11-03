"""Los textos que hay que traducir: los que el código marca con _(), N_() o plural() en los .py y
en las dos páginas, y lo fijo del HTML de las páginas. Lo usa test_i18n.py."""
from __future__ import annotations

import ast
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ("settings.html", "dashboard_template.html")
LETTERS = re.compile(r"[A-Za-zÁÉÍÓÚáéíóúÑñ¿¡]{2,}")


def python_texts() -> dict[str, str]:
    """{texto: dónde} de los .py de la app."""
    found: dict[str, str] = {}
    for path in sorted(ROOT.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None)
            args = (node.args[:1] if name in ("_", "N_", "tr")
                    else node.args[1:3] if name == "plural" else [])
            for arg in args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.setdefault(arg.value, f"{path.name}:{node.lineno}")
    return found


_JS_STRING = r'"((?:[^"\\\n]|\\.)*)"'
_JS_CALL = re.compile(r'(?<![\w.])N?_\(\s*' + _JS_STRING)
_JS_PLURAL = re.compile(r'(?<![\w.])plural\([^,()]+(?:\([^()]*\))?[^,()]*,\s*' + _JS_STRING
                        + r',\s*' + _JS_STRING)
_DATA_I18N = re.compile(r'data-i18n(?:-[a-z-]+)?="([^"]*)"')


def _js_unescape(text: str) -> str:
    return text.encode("utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8")


class _StaticText(HTMLParser):
    """Textos y aria-label/title del HTML fijo (sin <script> ni <style>)."""

    def __init__(self) -> None:
        super().__init__()
        self.texts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        for name, value in attrs:
            if name in ("aria-label", "title", "placeholder") and value and LETTERS.search(value):
                self.texts.append(value)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip -= 1

    def handle_data(self, data):
        text = data.strip()
        if not self._skip and text and LETTERS.search(text) and text != "Spotify Coordinator":
            self.texts.append(text)


def page_texts() -> dict[str, str]:
    found: dict[str, str] = {}
    for name in PAGES:
        text = (ROOT / name).read_text(encoding="utf-8")
        script = text[text.index("<script>"):]
        for m in _JS_CALL.finditer(script):
            found.setdefault(_js_unescape(m.group(1)), name)
        for m in _JS_PLURAL.finditer(script):
            for group in (1, 2):
                found.setdefault(_js_unescape(m.group(group)), name)
        for m in _DATA_I18N.finditer(text):
            found.setdefault(m.group(1), name)
        parser = _StaticText()
        parser.feed(text)
        for item in parser.texts:
            found.setdefault(item, name)
    return found


def all_texts() -> dict[str, str]:
    return {**page_texts(), **python_texts()}


def placeholders(text: str) -> set[str]:
    return set(re.findall(r"\{(\w*)\}", text))
