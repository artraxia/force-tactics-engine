import random
from pathlib import Path

from core.characters import GameCatalog, create_character
from core.characters.spells import known_spells
from core.combat import BattleUnit, formulas
from core.terrain import BattleMap, TerrainRegistry

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)
REG = TerrainRegistry.from_json(DATA / "terrains.json")


def unit(cls, lv=10, team="ally", pos=(0, 0)):
    return BattleUnit(create_character(CAT, cls, cls, lv, random.Random(1)), pos, team)


def test_clerics_learn_holy_light():
    assert "holy" not in known_spells(unit("priest", 2).character, CAT)
    assert known_spells(unit("priest", 3).character, CAT)["holy"] == 1
    assert known_spells(unit("turtle_priest", 15).character, CAT)["holy"] == 3


def test_holy_light_bonus_against_dark_enemies():
    m = BattleMap([["plain"] * 4], REG)
    cleric = unit("priest", 10)
    level = CAT.get_spell("holy").level(2)
    zombie, orc = unit("zombie", 8, "enemy", (1, 0)), unit("orc", 8, "enemy", (1, 0))
    base_z = formulas._spell_damage(cleric, zombie, level, m)
    assert formulas.spell_damage(cleric, zombie, level, m, "holy") == round(base_z * 1.5)
    assert formulas.spell_damage(cleric, orc, level, m, "holy") == formulas.spell_damage(cleric, orc, level, m, "blaze")


def test_sacred_shield_targets_grow_with_level():
    from core.combat.resolver import resolve_spell
    from core.combat.buffs import buff_pct
    m = BattleMap([["plain"] * 5 for _ in range(5)], REG)
    cleric = unit("priest", 20, pos=(2, 0))
    cleric.character.mp = 99
    allies = [unit("warrior", 10, pos=p) for p in ((2, 2), (1, 2), (3, 2), (2, 1), (2, 3))]
    for lv, n in ((1, 1), (2, 2), (3, 3)):
        for a in allies:
            a.buffs.clear()
        out = resolve_spell(cleric, "protect", lv, (2, 2), m, [cleric, *allies], CAT, random.Random(1))
        assert len(out.effects) == n and out.effects[0].target is allies[0]
        assert buff_pct(allies[0], "defense") == CAT.get_spell("protect").level(lv).power
