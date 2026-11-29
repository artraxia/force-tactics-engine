import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character
from core.characters.spells import known_spells
from core.combat import BattleUnit
from core.combat.revive import revive_range
from core.terrain import BattleMap, TerrainRegistry
from core.turns import Battle

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)
REG = TerrainRegistry.from_json(DATA / "terrains.json")


def ch(cls, level):
    return create_character(CAT, cls, cls, level, random.Random(1))


def test_revive_learned_at_10_and_range_grows():
    assert "revive" not in known_spells(ch("priest", 9), CAT)
    assert "revive" in known_spells(ch("priest", 10), CAT)
    assert "revive" in known_spells(ch("turtle_priest", 10), CAT)
    expected = {10: 2, 11: 2, 12: 3, 14: 4, 16: 5, 18: 6, 20: 7}
    for lv, r in expected.items():
        assert revive_range(ch("priest", lv)) == r
    bishop = ch("priest", 20)
    bishop.class_history.append("priest")
    bishop.level = 26                       # nivel efetivo 46
    assert revive_range(bishop) == 20
    bishop.level = 40
    assert revive_range(bishop) == 20       # teto


def setup(cleric_level=10, body_at=(2, 0)):
    m = BattleMap([["plain"] * 12] * 3, REG)
    cleric = BattleUnit(ch("priest", cleric_level), (0, 0), "ally")
    hero = BattleUnit(ch("warrior", 10), body_at, "ally")
    foe = BattleUnit(ch("goblin", 1), (11, 2), "enemy")
    b = Battle(m, [cleric, hero, foe], CAT, random.Random(1))
    b.start()
    hero.character.hp = 0
    b._track_fallen()
    b.current = cleric
    return b, cleric, hero


def test_revive_in_range_restores_half_hp():
    b, cleric, hero = setup()
    assert b.revivable(cleric) == [hero]
    mp = cleric.character.mp
    out = b.cast("revive", 1, hero.pos)
    assert hero.is_alive and hero.character.hp == round(hero.character.stats.max_hp * 0.5)
    assert cleric.character.mp == mp - 12 and out.kind == "revive"
    assert hero not in b.fallen and hero in b.living()


def test_revive_out_of_range_and_occupied():
    b, cleric, hero = setup(body_at=(5, 0))          # 5 casas, alcance 2 no Nv 10
    assert b.revivable(cleric) == []
    with pytest.raises(ValueError):
        b.cast("revive", 1, hero.pos)
    b2, cleric2, hero2 = setup(cleric_level=16, body_at=(5, 0))   # Nv 16: alcance 5
    assert b2.revivable(cleric2) == [hero2]
    b2.units[2].pos = hero2.pos                     # um vivo em cima do corpo
    assert b2.revivable(cleric2) == []


def test_body_expires_after_six_rounds():
    b, cleric, hero = setup()
    died = b.fallen[hero]
    b.round = died + 5
    assert b.rounds_left(hero) == 1 and hero in b.bodies("ally")
    b.round = died + 6
    assert b.rounds_left(hero) == 0 and hero not in b.bodies("ally") and b.revivable(cleric) == []


def test_fallen_survive_battle_save():
    b, cleric, hero = setup()
    state = b.turn_state()
    b2, *_ = setup()
    b2.fallen = {}
    b2.restore_turn_state(state)
    assert b2.fallen and list(b2.fallen.values()) == list(b.fallen.values())
