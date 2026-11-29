"""Quais magias (e em que nivel) um personagem conhece."""
from __future__ import annotations

from core.characters.catalog import CharacterClass, GameCatalog
from core.characters.character import Character


def _learned(cls: CharacterClass, up_to_level: int, known: dict[str, int]) -> None:
    for spell_id, levels in (cls.spells or {}).items():
        for spell_level, char_level in levels.items():
            if char_level <= up_to_level:
                known[spell_id] = max(known.get(spell_id, 0), spell_level)


def known_spells(ch: Character, catalog: GameCatalog) -> dict[str, int]:
    """{spell_id: maior nivel conhecido}.

    Classes anteriores (promocao) contam como completadas ate o nivel de promocao,
    entao um Mago promovido no Nv 20 mantem tudo que aprendeu como Mago.
    """
    known: dict[str, int] = {}
    for class_id in ch.class_history:
        old = catalog.get_class(class_id)
        _learned(old, old.promotion_level or old.max_level, known)
    _learned(ch.char_class, ch.level, known)
    return known
