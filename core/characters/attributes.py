"""Os 7 atributos principais e utilitarios para manipula-los."""
from __future__ import annotations

from core.i18n import tr

from collections.abc import Mapping
from enum import Enum


class Attribute(str, Enum):
    STRENGTH = "FOR"
    DEXTERITY = "DES"
    INTELLIGENCE = "INT"
    LUCK = "SOR"
    CHARISMA = "CAR"
    CONSTITUTION = "CON"
    DEFENSE = "DEF"


ATTRIBUTE_NAMES: dict[Attribute, str] = {
    Attribute.STRENGTH: tr('Forca'),
    Attribute.DEXTERITY: tr('Destreza'),
    Attribute.INTELLIGENCE: tr('Inteligencia'),
    Attribute.LUCK: tr('Sorte'),
    Attribute.CHARISMA: tr('Carisma'),
    Attribute.CONSTITUTION: tr('Constituicao'),
    Attribute.DEFENSE: tr('Defesa'),
}

Attributes = dict[Attribute, int]


def parse_attributes(raw: Mapping[str, int] | None) -> Attributes:
    """Converte {"FOR": 5, ...} do JSON em {Attribute: int}; ausentes viram 0."""
    raw = raw or {}
    unknown = set(raw) - {a.value for a in Attribute}
    if unknown:
        raise ValueError(f"Atributos desconhecidos: {sorted(unknown)}")
    return {a: int(raw.get(a.value, 0)) for a in Attribute}


def add_attributes(*parts: Mapping[Attribute, int]) -> Attributes:
    return {a: sum(p.get(a, 0) for p in parts) for a in Attribute}


def dump_attributes(attrs: Mapping[Attribute, int]) -> dict[str, int]:
    return {a.value: attrs[a] for a in Attribute}
