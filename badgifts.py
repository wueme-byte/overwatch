"""Сломанные подарки — дюпы и т. п. (13.12.2026, владелец: Myth Mask #2825 — дюп, баганый).

Их лоты не показываем и нигде не считаем: ни в выдаче, ни во флоре, ни в инструментах.
Такой лот висит дешевле флора часами (купить по-настоящему нельзя) и иначе срабатывал
бы у Under model и Arbitrage как «находка». Новый дюп — дописать его имя сюда.
"""
BROKEN = frozenset({
    "Myth Mask #2825",
})


def ok(lot) -> bool:
    """Лот не из списка сломанных."""
    return lot.name not in BROKEN


def clean(lots: list) -> list:
    return [lot for lot in lots if lot.name not in BROKEN] if BROKEN else lots
