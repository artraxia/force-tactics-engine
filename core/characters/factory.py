"""Criacao de personagens a partir do catalogo e de data/party.json."""
from __future__ import annotations

import json
import random
from pathlib import Path

from core.characters.catalog import GameCatalog
from core.characters.character import Character
from core.characters.progression import level_up


def create_character(catalog: GameCatalog, name: str, class_id: str, level: int = 1,
                     rng: random.Random | None = None, weapon: str | None = None,
                     accessory: str | None = None, items: list[str] | None = None,
                     equipment: list[str] | None = None, upgrade: int = 0) -> Character:
    """Cria no level 1 com os atributos base da classe e sobe ate `level`."""
    cls = catalog.get_class(class_id)
    if not 1 <= level <= cls.max_level:
        raise ValueError(f"Level {level} invalido para {cls.name} (1..{cls.max_level})")
    rng = rng or random.Random()
    ch = Character(name=name, char_class=cls, attributes=dict(cls.base_attributes),
                   hp_base=cls.base_hp, mp_base=cls.base_mp)
    for _ in range(level - 1):
        level_up(ch, rng)
    if weapon:
        ch.equip_weapon(catalog.get_weapon(weapon, upgrade))
    for acc in ([accessory] if accessory else []) + list(equipment or []):
        ch.equip_accessory(catalog.get_accessory(acc))
    for item_id in items or []:
        catalog.get_consumable(item_id)  # valida
        if not ch.add_item(item_id):
            raise ValueError(f"{name}: inventario cheio")
    ch.full_restore()
    return ch


def load_roster(path: str | Path, catalog: GameCatalog,
                rng: random.Random | None = None) -> list[dict]:
    """Le uma lista de entradas {name, class, level, weapon, accessory, ...}.

    Retorna as entradas originais com a chave extra "character" ja criada,
    preservando campos de posicionamento (team, pos) para quem montar a batalha.
    """
    rng = rng or random.Random()
    entries = json.loads(Path(path).read_text(encoding="utf-8"))["units"]
    for e in entries:
        e["character"] = create_character(
            catalog, e["name"], e["class"], e.get("level", 1), rng,
            weapon=e.get("weapon"), accessory=e.get("accessory"), items=e.get("items"),
            equipment=e.get("equipment"), upgrade=e.get("upgrade", 0),
        )
    return entries
