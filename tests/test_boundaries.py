"""Границы модулей (13.12.2026, п.9 списка улучшений): внутренности клиента GetGems и orchestrator
не трогаем снаружи — только публичные first_page / parse / marketplace_of / cursor_price,
ver_key / deserialize_listing / usd_sort_key. Поменяли внутреннее — снаружи ничего тихо не сломалось."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
RULES = [
    (re.compile(r"\._(parse_items|on_sale_page|iter_collections)\("), {"fetchers/getgems.py"}),
    # обращение в коде (вызов, индекс, атрибут), а не упоминание в комментарии
    (re.compile(r"\borchestrator\._[a-z]\w*(?=\s*[(\[]|\.\w)"), {"orchestrator.py"}),
    (re.compile(r"from (orchestrator|fetchers\.getgems|firstpage) import [^\n]*\b_[a-z]"), set()),
]


def test_no_reaching_into_private_parts():
    bad = []
    for path in ROOT.rglob("*.py"):
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(("venv/", "tests/")):
            continue
        text = path.read_text(encoding="utf-8")
        for rule, allowed in RULES:
            if rel in allowed:
                continue
            for m in rule.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                bad.append(f"{rel}:{line}: {m.group(0)}")
    assert not bad, "чужие внутренние функции:\n" + "\n".join(bad)
