"""Bomba de Fumaca: furtividade do ladino/assassino (core/combat/stealth.py)."""
import random
from pathlib import Path

import pytest

from core.characters import Character, GameCatalog, create_character, known_spells
from core.combat import BattleUnit, formulas, stealth
from core.combat.resolver import resolve_attack, resolve_spell
from core.combat.targeting import attack_targets
from core.terrain import BattleMap, TerrainRegistry
from core.turns.ai import plan_turn

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def catalog():
    return GameCatalog.from_dir(DATA)


@pytest.fixture(scope="module")
def bmap():
    reg = TerrainRegistry.from_json(DATA / "terrains.json")
    return BattleMap([["plain"] * 8 for _ in range(8)], reg)


def unit(catalog, cls, team, pos, level=5):
    return BattleUnit(create_character(catalog, cls, cls, level, random.Random(3)), pos, team)


def smoke(nina, catalog, bmap, units, lv=1):
    nina.character.mp = nina.character.stats.max_mp
    return resolve_spell(nina, "smoke_bomb", lv, nina.pos, bmap, units, catalog, random.Random(1))


def test_rogue_learns_smoke_bomb_and_has_mp(catalog):
    assert known_spells(create_character(catalog, "Nina", "rogue", 3, random.Random(1)), catalog).get("smoke_bomb", 0) == 0
    nina = create_character(catalog, "Nina", "rogue", 4, random.Random(1))
    assert known_spells(nina, catalog)["smoke_bomb"] == 1
    assert nina.stats.max_mp >= catalog.get_spell("smoke_bomb").level(1).mp
    assert known_spells(create_character(catalog, "A", "assassin", 1, random.Random(1)), catalog)["smoke_bomb"] == 3


def test_old_save_rogue_gets_mp(catalog):
    data = create_character(catalog, "Nina", "rogue", 6, random.Random(1)).to_dict()
    data["mp_base"], data["mp"] = 0, 0                  # save de antes do ladino ter MP
    ch = Character.from_dict(data, catalog)
    assert ch.stats.max_mp >= 4 and ch.mp == ch.stats.max_mp


def test_hidden_from_enemies_more_move_and_crit(catalog, bmap):
    nina, orc = unit(catalog, "rogue", "ally", (2, 2)), unit(catalog, "orc", "enemy", (3, 2))
    units = [nina, orc]
    mov, crit = nina.move_points, formulas.strike_forecast(nina, orc, bmap, units).crit_pct
    smoke(nina, catalog, bmap, units)
    assert stealth.is_hidden(nina)
    assert nina.move_points == mov + 1
    assert formulas.strike_forecast(nina, orc, bmap, units).crit_pct > crit
    assert attack_targets(orc, units) == []                       # o orc nao consegue mira-la
    assert attack_targets(nina, units) == [orc]                   # ela ataca normalmente
    plan = plan_turn(orc, bmap, units, catalog)
    assert plan.action != "attack"
    assert not formulas.can_counter(nina, orc)                    # emboscada: sem contra-ataque


def test_attacking_reveals(catalog, bmap):
    nina, orc = unit(catalog, "rogue", "ally", (2, 2)), unit(catalog, "orc", "enemy", (3, 2))
    units = [nina, orc]
    smoke(nina, catalog, bmap, units)
    out = resolve_attack(nina, orc, bmap, units, random.Random(5))
    assert out.revealed and not stealth.is_hidden(nina)
    assert not any(s.is_counter for s in out.strikes)
    assert attack_targets(orc, units) == [nina]


def test_area_spells_still_hit(catalog, bmap):
    nina, mage = unit(catalog, "rogue", "ally", (2, 2)), unit(catalog, "mage", "enemy", (3, 4), level=12)
    units = [nina, mage]
    smoke(nina, catalog, bmap, units)
    area = next((sid, lv) for sid, lv in known_spells(mage.character, catalog).items()
                if catalog.get_spell(sid).kind == "damage" and any(l.area for l in catalog.get_spell(sid).levels[:lv]))
    sid, lv = area
    lv = next(i + 1 for i, l in enumerate(catalog.get_spell(sid).levels) if l.area and i < lv)
    mage.character.mp = 99
    hp = nina.character.hp
    resolve_spell(mage, sid, lv, (2, 3), bmap, units, catalog, random.Random(1))    # centro ao lado dela
    assert nina.character.hp < hp


def test_ai_rogue_hides_when_threatened(catalog, bmap):
    nina = unit(catalog, "rogue", "ally", (2, 2), level=6)
    orcs = [unit(catalog, "orc", "enemy", p, level=8) for p in ((5, 2), (2, 5), (5, 5))]
    units = [nina] + orcs
    nina.character.hp = max(1, nina.character.hp // 2)
    nina.character.mp = nina.character.stats.max_mp
    plan = plan_turn(nina, bmap, units, catalog)
    assert plan.action == "spell" and plan.spell[0] == "smoke_bomb"
    nina2 = unit(catalog, "rogue", "ally", (0, 0), level=6)        # longe de todos: nao gasta a bomba
    nina2.character.mp = nina2.character.stats.max_mp
    plan2 = plan_turn(nina2, bmap, [nina2, unit(catalog, "orc", "enemy", (7, 7))], catalog)
    assert not (plan2.action == "spell" and plan2.spell[0] == "smoke_bomb")
