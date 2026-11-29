"""XP de abate repartido pelo dano, XP de cura proporcional e golpes em area do Denis com forca dividida."""
import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit, experience
from core.combat.resolver import resolve_attack, resolve_spell
from core.terrain import TerrainRegistry, load_battle_map

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def catalog():
    return GameCatalog.from_dir(DATA)


@pytest.fixture(scope="module")
def plain_map():
    return load_battle_map(ROOT / "maps/test_battle.tmx", TerrainRegistry.from_json(DATA / "terrains.json"))


def unit(catalog, cls, pos, team="ally", level=5, name=None, weapon=None):
    return BattleUnit(create_character(catalog, name or cls, cls, level, random.Random(1), weapon=weapon), pos, team)


def test_kill_bonus_split_by_damage_with_finisher_share(catalog):
    a, b = unit(catalog, "warrior", (0, 0), name="Aldo"), unit(catalog, "archer", (1, 0), name="Rica")
    orc = unit(catalog, "warrior", (2, 0), team="enemy", name="Orc")
    experience.record(a, orc, 60)
    experience.record(b, orc, 40)
    xp = experience.kill_xp(orc, b)
    k = experience.KILL_XP
    assert xp[a] == round(k * 0.75 * 0.6) and xp[b] == round(k * 0.25 + k * 0.75 * 0.4)
    assert experience.kill_xp(orc, b) == {}               # credita uma vez so


def test_orphan_kill_splits_everything_by_damage(catalog):
    a, b = unit(catalog, "warrior", (0, 0)), unit(catalog, "archer", (1, 0))
    orc = unit(catalog, "warrior", (2, 0), team="enemy")
    experience.record(a, orc, 30)
    experience.record(b, orc, 10)
    xp = experience.kill_xp(orc)
    assert xp == {a: round(experience.KILL_XP * 0.75), b: round(experience.KILL_XP * 0.25)}


def test_helper_earns_kill_share_when_another_finishes(catalog, plain_map):
    a = unit(catalog, "warrior", (1, 1), name="A", weapon="short_sword")
    b = unit(catalog, "warrior", (3, 1), name="B", weapon="short_sword")
    foe = unit(catalog, "goblin", (2, 1), team="enemy", level=1)
    experience.record(a, foe, 5)
    foe.character.hp = 1
    rng = random.Random(3)
    for _ in range(30):
        out = resolve_attack(b, foe, plain_map, [a, b, foe], rng)
        if not foe.is_alive:
            break
        foe.character.hp = 1
    assert not foe.is_alive and a in out.xp and out.xp[a] >= 1     # quem ajudou tambem ganha


def test_heal_and_revive_xp_scale_with_hp():
    assert experience.heal_xp(0, 40) == experience.MISS_XP
    assert experience.heal_xp(20, 40) == 5 + 15 and experience.heal_xp(40, 40) == 35
    assert experience.heal_xp(5) == experience.HEAL_XP                # itens: fixo
    assert experience.revive_xp(20, 40) == 30 + 15


def test_denis_area_strike_full_on_one_split_on_many(catalog, plain_map):
    monk = unit(catalog, "monk", (2, 1), level=10, weapon="leather_wraps")
    solo = unit(catalog, "orc", (3, 1), team="enemy", level=12)
    hp0 = solo.character.hp
    monk.character.mp = 99
    one = resolve_spell(monk, "mawashi_geri", 1, solo.pos, plain_map, [monk, solo], catalog, random.Random(5))
    single = one.effects[0].amount
    solo.character.hp = hp0
    other = unit(catalog, "orc", (3, 2), team="enemy", level=12)
    two = resolve_spell(monk, "mawashi_geri", 1, solo.pos, plain_map, [monk, solo, other], catalog,
                        random.Random(5))
    assert len(two.effects) == 2
    assert all(e.amount <= single * 0.5 + 2 for e in two.effects)    # forca dividida entre os dois
    assert catalog.get_spell("kiai").level(1).area == 0 and catalog.get_spell("kiai").level(2).area == 1
    assert catalog.get_spell("seiken").split is False
