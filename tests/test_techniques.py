"""Tecnicas de arma do ladino: Punhalada Traicoeira (adaga), Corte Relampago (espada), Tiro Focado (arco/besta)."""
import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit
from core.combat import formulas
from core.combat.buffs import add_buff
from core.combat.resolver import resolve_spell
from core.combat.techniques import BOSS_STUN, is_boss, spell_range, usable_spells
from core.characters import known_spells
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


def rogue(catalog, weapon, level=18):
    ch = create_character(catalog, "Nina", "rogue", level, random.Random(1), weapon=weapon)
    ch.mp_base += 60                                  # MP de sobra para os testes
    ch.full_restore()
    return ch


def enemy(catalog, cls="orc", level=12, pos=(2, 1)):
    return BattleUnit(create_character(catalog, "Alvo", cls, level, random.Random(2)), pos, "enemy")


def test_rogue_learns_the_three_techniques(catalog):
    known = known_spells(rogue(catalog, "knife", 18), catalog)
    assert known["backstab"] == 2 and known["swift_slash"] == 1 and known["focused_shot"] == 1


@pytest.mark.parametrize("weapon,usable", [("knife", "backstab"), ("short_sword", "swift_slash"),
                                           ("short_bow", "focused_shot"), ("hand_crossbow", "focused_shot")])
def test_technique_only_with_the_right_weapon(catalog, weapon, usable):
    if weapon not in catalog.weapons:
        pytest.skip(f"arma {weapon} nao existe")
    unit = BattleUnit(rogue(catalog, weapon), (1, 1), "ally")
    spells = usable_spells(unit, catalog, known_spells(unit.character, catalog))
    techs = {"backstab", "swift_slash", "focused_shot"}
    assert techs & set(spells) == {usable}
    assert "smoke_bomb" in spells                      # a fumaca nao depende de arma


def test_backstab_guaranteed_crit_and_stealth_bonus(catalog, plain_map):
    nina = BattleUnit(rogue(catalog, "knife"), (1, 1), "ally")
    foe = enemy(catalog)
    spell = catalog.get_spell("backstab")
    level = spell.level(1)
    plain = formulas.spell_damage(nina, foe, level, plain_map, "backstab")          # sem o critico
    normal = formulas.spell_damage(nina, foe, level, plain_map, "backstab", spell)
    assert normal == pytest.approx(plain * formulas.CRIT_MULTIPLIER * 1.30, abs=1.5)
    add_buff(nina, "stealth", 35, 2, mov=2)
    hidden = formulas.spell_damage(nina, foe, level, plain_map, "backstab", spell)
    assert hidden == pytest.approx(plain * formulas.CRIT_MULTIPLIER * 1.60, abs=1.5)
    out = resolve_spell(nina, "backstab", 1, foe.pos, plain_map, [nina, foe], catalog, random.Random(0))
    assert out.effects[0].crit and out.effects[0].amount > 0
    assert not any(b["stat"] == "stealth" for b in nina.buffs)    # atacar revela


def _count_lost_turns(battle, target, rounds=4):
    lost = 0
    ts = battle.start()
    seen = 0
    while ts is not None and seen < rounds * len(battle.units):
        if ts.unit is target and ts.stunned:
            lost += 1
        seen += 1
        ts = battle.end_turn()
    return lost


def test_swift_slash_stuns_two_turns(catalog, plain_map):
    nina = BattleUnit(rogue(catalog, "short_sword"), (1, 1), "ally")
    foe = enemy(catalog)
    out = resolve_spell(nina, "swift_slash", 1, foe.pos, plain_map, [nina, foe], catalog, random.Random(0))
    if not foe.is_alive:
        pytest.skip("alvo morreu no golpe")
    assert out.effects[0].stun == 2
    battle = Battle(plain_map, [nina, foe], catalog, random.Random(3))
    assert _count_lost_turns(battle, foe) == 2


def test_bosses_lose_only_one_turn(catalog, plain_map):
    nina = BattleUnit(rogue(catalog, "short_sword", 25), (1, 1), "ally")
    boss = enemy(catalog, "orc_warlord", 30)
    boss.character.name = "Grash"                       # chefe = nome do objetivo da fase
    assert is_boss(boss) and not is_boss(enemy(catalog, "orc"))
    boss.character.name = "Grash Furioso"               # elite do Novo Jogo+
    assert is_boss(boss)
    out = resolve_spell(nina, "swift_slash", 1, boss.pos, plain_map, [nina, boss], catalog, random.Random(0))
    assert out.effects[0].stun == BOSS_STUN == 1


def test_focused_shot_uses_the_weapon_range(catalog, plain_map):
    spell = catalog.get_spell("focused_shot")
    for wid, w in catalog.weapons.items():
        if w.type in ("bow", "crossbow"):
            unit = BattleUnit(rogue(catalog, wid), (1, 1), "ally")
            assert spell_range(unit, spell, spell.level(1)) == (w.min_range, w.max_range)
            break
    nina = BattleUnit(rogue(catalog, wid), (1, 1), "ally")
    lo, hi = spell_range(nina, spell, spell.level(1))
    near = enemy(catalog, pos=(2, 1))                      # colado: fora do alcance de arco/besta
    with pytest.raises(ValueError):
        resolve_spell(nina, "focused_shot", 1, near.pos, plain_map, [nina, near], catalog, random.Random(0))
    far = enemy(catalog, pos=(1 + lo, 1))
    out = resolve_spell(nina, "focused_shot", 1, far.pos, plain_map, [nina, far], catalog, random.Random(0))
    assert out.effects[0].amount > 0


def test_ai_uses_a_stun_technique(catalog, plain_map):
    """IA (inimigos e simulacoes): com MP e a espada, o golpe que atordoa entra na conta."""
    from core.turns.ai import plan_turn
    nina = BattleUnit(rogue(catalog, "short_sword", 18), (1, 1), "enemy")
    hero = BattleUnit(create_character(catalog, "Heroi", "knight", 20, random.Random(5)), (2, 1), "ally")
    plan = plan_turn(nina, plain_map, [nina, hero], catalog)
    assert plan.action in ("attack", "spell")
    if plan.action == "spell":
        assert plan.spell[0] == "swift_slash"
