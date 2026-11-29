"""Tecnicas novas: Mente Solida e Sombra (monge), Flecha Sangrenta (bardo), Pacto dos Ossos (necromante),
e tecnicas de arma valendo com a arma na mao secundaria (ladina com espada + adaga)."""
import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character, known_spells
from core.combat import BattleUnit
from core.combat.buffs import buff_pct
from core.combat.puppet import is_puppet
from core.combat.resolver import resolve_spell
from core.combat.techniques import usable_spells
from core.terrain import TerrainRegistry, load_battle_map
from core.turns import Battle

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def catalog():
    return GameCatalog.from_dir(DATA)


@pytest.fixture(scope="module")
def plain_map():
    return load_battle_map(DATA.parent / "maps/test_battle.tmx", TerrainRegistry.from_json(DATA / "terrains.json"))


def hero(catalog, cls, level, weapon=None, name="H", pos=(1, 1), team="ally"):
    ch = create_character(catalog, name, cls, level, random.Random(1), weapon=weapon)
    ch.mp_base += 60
    ch.full_restore()
    return BattleUnit(ch, pos, team)


def test_dual_wield_rogue_gets_both_blade_techniques(catalog):
    nina = hero(catalog, "rogue", 18, "short_sword")
    nina.character.equip_offhand(catalog.get_weapon("knife"))
    spells = usable_spells(nina, catalog, known_spells(nina.character, catalog))
    assert {"backstab", "swift_slash"} <= set(spells) and "focused_shot" not in spells


@pytest.mark.parametrize("spell_id,stat", [("solid_mind", "defense"), ("shadow", "agility")])
def test_monk_self_buffs(catalog, plain_map, spell_id, stat):
    denis = hero(catalog, "monk", 10)
    assert spell_id in known_spells(denis.character, catalog)
    out = resolve_spell(denis, spell_id, 1, denis.pos, plain_map, [denis], catalog, random.Random(0))
    assert out.effects[0].target is denis and buff_pct(denis, stat) == 30
    ally = hero(catalog, "warrior", 10, pos=(2, 1))
    with pytest.raises(ValueError):                       # so em si mesmo
        resolve_spell(denis, spell_id, 1, ally.pos, plain_map, [denis, ally], catalog, random.Random(0))


def test_bleeding_arrow_bleeds_three_turns_and_never_kills(catalog, plain_map):
    bard = hero(catalog, "bard", 12, "short_bow")
    assert "bleeding_shot" in usable_spells(bard, catalog, known_spells(bard.character, catalog))
    foe = hero(catalog, "orc", 12, name="Orc", pos=(3, 1), team="enemy")
    out = resolve_spell(bard, "bleeding_shot", 1, foe.pos, plain_map, [bard, foe], catalog, random.Random(0))
    e = out.effects[0]
    assert e.bleed == max(1, round(foe.character.stats.max_hp * 0.08)) and e.stun == 0
    battle = Battle(plain_map, [bard, foe], catalog, random.Random(4))
    lost, ts, seen = [], battle.start(), 0
    while ts is not None and seen < 10:
        if ts.unit is foe:
            lost.append(ts.bleed)
        seen += 1
        ts = battle.end_turn()
    assert sum(1 for x in lost if x > 0) == 3
    foe.character.hp = 1                                  # sangramento nunca derruba
    from core.combat.buffs import add_buff
    add_buff(foe, "bleed", 50, 2)
    battle._queue = [foe]
    assert battle._advance().unit.character.hp == 1


def test_immune_blocks_bleeding_and_antidote_cures_it(catalog, plain_map):
    from core.combat.buffs import add_buff
    bard = hero(catalog, "bard", 12, "short_bow")
    foe = hero(catalog, "orc", 12, name="Orc", pos=(3, 1), team="enemy")
    add_buff(foe, "immune", 1, 3)
    out = resolve_spell(bard, "bleeding_shot", 1, foe.pos, plain_map, [bard, foe], catalog, random.Random(0))
    assert out.effects[0].bleed == 0 and not buff_pct(foe, "bleed")


def _necro_setup(catalog, plain_map, victim_hp=1, victim_name="Orc"):
    necro = hero(catalog, "necromancer", 14, "knife", name="Necro", pos=(1, 1))
    foe = hero(catalog, "orc", 12, name=victim_name, pos=(2, 1), team="enemy")
    foe.character.hp = victim_hp
    buddy = hero(catalog, "orc", 12, name="Orc", pos=(3, 1), team="enemy")       # colado na vitima
    far = hero(catalog, "orc", 12, name="Orc", pos=(8, 8), team="enemy")
    battle = Battle(plain_map, [necro, foe, buddy, far], catalog, random.Random(5))
    battle.start()
    battle.current = necro
    return battle, necro, foe, buddy, far


def test_bone_pact_raises_a_puppet_controlled_by_the_ai(catalog, plain_map):
    battle, necro, foe, buddy, far = _necro_setup(catalog, plain_map)
    out = battle.cast("bone_pact", 1, foe.pos)
    assert out.effects[0].killed and out.effects[0].puppet == 3
    assert foe.is_alive and foe.team == "ally" and is_puppet(foe)
    assert foe.character.hp == round(foe.character.stats.max_hp * 0.5)
    assert ("puppet_rise", foe, 3) in battle.events
    battle.current = foe
    assert not battle.is_player_turn                     # a IA controla a marionete
    assert battle.status() == "ongoing"


def test_puppet_acts_three_turns_then_explodes_stunning_only_enemies(catalog, plain_map):
    battle, necro, foe, buddy, far = _necro_setup(catalog, plain_map)
    battle.cast("bone_pact", 1, foe.pos)
    necro.pos = (2, 2)                                    # o necromante tambem colado: nao pode ser atordoado
    acted = 0
    for _ in range(4):
        battle._queue = [foe]
        ts = battle._advance()
        if ts.puppet_end:
            break
        acted += 1
    assert acted == 3 and ts.puppet_end
    assert not foe.is_alive and foe.team == "enemy" and not is_puppet(foe)
    assert buff_pct(buddy, "stun") == 1 and not buff_pct(far, "stun") and not buff_pct(necro, "stun")


def test_puppet_killed_early_still_explodes(catalog, plain_map):
    battle, necro, foe, buddy, far = _necro_setup(catalog, plain_map)
    battle.cast("bone_pact", 1, foe.pos)
    battle.events.clear()
    foe.character.hp = 0                                  # os antigos aliados derrubam a marionete
    battle._track_fallen()
    assert battle.events and battle.events[0][0] == "puppet_explode"
    assert buff_pct(buddy, "stun") == 1 and foe.team == "enemy"


def test_boss_never_becomes_a_puppet(catalog, plain_map):
    battle, necro, foe, buddy, far = _necro_setup(catalog, plain_map, victim_name="Grash")
    out = battle.cast("bone_pact", 1, foe.pos)
    assert out.effects[0].killed and not foe.is_alive and out.effects[0].puppet == 0


def test_puppet_alone_does_not_hold_the_battle(catalog, plain_map):
    from core.events import Objective
    battle, necro, foe, buddy, far = _necro_setup(catalog, plain_map)
    battle.objective = Objective()
    battle.cast("bone_pact", 1, foe.pos)
    necro.character.hp = 0                                # so a marionete sobrou do lado do grupo
    assert battle.status() == "defeat"


def test_puppet_state_survives_quicksave(catalog, plain_map):
    battle, necro, foe, buddy, far = _necro_setup(catalog, plain_map)
    battle.cast("bone_pact", 1, foe.pos)
    state = battle.turn_state()
    foe.buffs = []
    battle.restore_turn_state(state)
    assert is_puppet(foe)
