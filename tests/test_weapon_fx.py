import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit
from core.combat import buffs, weapon_fx
from core.combat.formulas import double_attack_pct, strike_forecast
from core.combat.resolver import _strike
from core.terrain import BattleMap, TerrainRegistry
from core.town.inventory import ItemRef
from core.town.shop import sell_price

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)
REG = TerrainRegistry.from_json(DATA / "terrains.json")
MAP = BattleMap([["plain"] * 6 for _ in range(6)], REG)


def unit(cls, weapon=None, team="ally", pos=(0, 0), level=20):
    return BattleUnit(create_character(CAT, cls, cls, level, random.Random(1), weapon=weapon), pos, team)


def test_catalog_has_ten_plus_per_group_and_two_epics():
    from collections import Counter
    groups = Counter(w.type for w in CAT.weapons.values() if w.type != "natural")
    epics = Counter(w.type for w in CAT.weapons.values() if w.is_epic)
    for t, n in groups.items():
        assert n >= 10, t
        assert epics[t] >= 2, t


def test_pierce_and_arcane_raise_damage():
    foe = unit("orc", team="enemy", pos=(1, 0))
    plain = strike_forecast(unit("warrior", "steel_sword"), foe, MAP, []).damage
    sword = CAT.get_weapon("dawnbringer")
    assert sword.effect("pierce") == 30
    strong = strike_forecast(unit("warrior", "dawnbringer"), foe, MAP, []).damage
    assert strong > plain
    arc = unit("warrior", "rune_blade")
    assert weapon_fx.fx(arc, "arcane") == 50


def test_lifesteal_and_poison():
    att, foe = unit("warrior", "soul_reaper"), unit("orc", team="enemy", pos=(1, 0))
    att.character.hp = 5
    weapon_fx.after_hit(att, foe, 20)
    assert att.character.hp == 10                                   # 25% de 20
    v = unit("rogue", "venom_crossbow")
    weapon_fx.after_hit(v, foe, 5)
    assert buffs.buff_pct(foe, "poison") == 3


def test_double_bonus_and_crit_mult():
    a, d = unit("rogue", "repeater"), unit("rogue", "short_bow", "enemy", (2, 0))
    assert double_attack_pct(a, d) >= 20
    assert CAT.get_weapon("widow_maker").effect("crit_mult") == 2.0


def test_epics_cap_at_plus_three_and_sell_for_ten_percent():
    w = CAT.get_weapon("dawnbringer")
    assert w.max_upgrade == 3
    with pytest.raises(ValueError):
        w.upgraded(4)
    assert sell_price(ItemRef("weapon", "dawnbringer"), CAT) == w.price // 10
    assert sell_price(ItemRef("weapon", "steel_sword"), CAT) == CAT.get_weapon("steel_sword").price // 2


def test_mp_discount_and_lava_immunity():
    mage = unit("mage", "archmage_staff")
    assert weapon_fx.mp_cost(mage, 5, "damage") == 4 and weapon_fx.mp_cost(mage, 1, "damage") == 1
    lava = BattleMap([["lava"] * 3], REG)
    from core.combat.affinity import hazard_damage
    borg = unit("barbarian", "volcano_heart")
    assert hazard_damage(borg, lava) == 0
    assert hazard_damage(unit("barbarian", "steel_maul"), lava) > 0


def test_gear_groups_and_effects():
    from collections import Counter
    groups = Counter((a.kind, a.look) for a in CAT.accessories.values() if a.kind not in ("shield", "elite"))
    epics = Counter((a.kind, a.look) for a in CAT.accessories.values() if a.is_epic)
    for g, n in groups.items():
        assert n >= 10, g
        assert epics[g] >= 2, g
    u = unit("warrior", "steel_sword")
    u.character.equipment["earring_l"] = CAT.get_accessory("wind_whisper")
    assert u.move_points == u.character.stats.mov + 1
    u.character.equipment["ring_l1"] = CAT.get_accessory("vampire_ring")
    assert weapon_fx.fx(u, "lifesteal") == 15
    assert sell_price(ItemRef("accessory", "ring_of_kings"), CAT) == CAT.get_accessory("ring_of_kings").price // 10


def test_gear_regen_and_immunity():
    from core.turns.battle import Battle
    ally = unit("warrior", "steel_sword", pos=(0, 0))
    ally.character.equipment["necklace"] = CAT.get_accessory("dragon_heart")
    ally.character.hp = 1
    foe = unit("necromancer", "steel_dagger", "enemy", (1, 0))
    b = Battle(MAP, [ally, foe], CAT, random.Random(1))
    hp, _ = b._apply_gear_regen(ally)
    assert hp > 0
    ally.character.equipment["shirt"] = CAT.get_accessory("phoenix_shirt")
    ally.character.equipment["armor"] = CAT.get_accessory("nightshade_garb")
    assert b._apply_bleed(ally) == 0
