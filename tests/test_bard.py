import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit
from core.combat import buffs
from core.combat.formulas import strike_forecast
from core.combat.resolver import resolve_spell
from core.combat.targeting import weapon_at, weapon_range
from core.terrain import BattleMap, TerrainRegistry

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)
REG = TerrainRegistry.from_json(DATA / "terrains.json")


def unit(cls, team="ally", pos=(0, 0), level=5, **kw):
    return BattleUnit(create_character(CAT, cls, cls, level, random.Random(1), **kw), pos, team)


def plain(w=8):
    return BattleMap([["plain"] * w for _ in range(w)], REG)


def test_bard_holds_short_bow_and_dagger():
    b = unit("bard", weapon="short_bow")
    b.character.equip_offhand(CAT.get_weapon("knife"))          # arco curto com uma mao + adaga na outra
    assert weapon_range(b) == (1, 3)
    assert weapon_at(b, 1).type == "dagger" and weapon_at(b, 3).type == "bow"
    with pytest.raises(ValueError):
        b.character.equip_offhand(CAT.get_weapon("long_bow"))   # so arco curto (weapon_only)
    r = unit("rogue", weapon="short_bow")
    with pytest.raises(ValueError):                                # para o ladino o arco continua de duas maos
        r.character.equip_offhand(CAT.get_weapon("knife"))


def test_song_buff_lasts_three_turns_and_raises_attack():
    m = plain()
    bard, ally, foe = unit("bard", pos=(0, 0)), unit("warrior", pos=(2, 0)), unit("goblin", "enemy", (3, 0))
    before = strike_forecast(ally, foe, m, [ally, foe]).damage
    out = resolve_spell(bard, "song", 1, ally.pos, m, [bard, ally, foe], CAT, random.Random(1))
    assert out.effects and buffs.buff_pct(ally, "attack") == 10
    assert strike_forecast(ally, foe, m, [ally, foe]).damage > before
    for _ in range(3):
        assert buffs.tick(ally) == [] and buffs.buff_pct(ally, "attack") == 10   # vale nos 3 turnos dele
    assert buffs.tick(ally) == ["attack"] and buffs.buff_pct(ally, "attack") == 0


def test_song_aura_radius_three_def_and_agility():
    bard, near, far = unit("bard", pos=(0, 0)), unit("warrior", pos=(3, 0)), unit("warrior", pos=(4, 0))
    units = [bard, near, far]
    assert buffs.song_aura_pct(near, units, "defense") == 10 and buffs.song_aura_pct(near, units, "agility") == 10
    assert buffs.song_aura_pct(far, units, "defense") == 0
    assert buffs.song_aura_pct(bard, units, "defense") == 0           # a propria aura nao conta
    assert unit("troubadour").character.char_class.song_aura == (3, 15, 15)


def test_bard_has_cleric_heal_aura():
    assert CAT.get_class("bard").heal_aura == (2, 2)


def test_barbarian_two_handed_weapons():
    borg = unit("barbarian", weapon="bronze_greatsword", level=3)
    assert borg.character.weapon.hands == 2
    for w in ("steel_greatsword", "steel_maul"):
        assert CAT.get_weapon(w).attack > CAT.get_weapon("steel_axe").attack
    assert CAT.get_class("barbarian").promotes_to == "berserker"


def test_bard_main_hand_is_always_the_bow():
    b = unit("bard", weapon="short_bow")
    assert not b.character.can_equip(CAT.get_weapon("knife"))      # adaga so na outra mao
    assert b.character.can_offhand(CAT.get_weapon("knife"))
    assert not b.character.can_offhand(CAT.get_weapon("short_bow"))
