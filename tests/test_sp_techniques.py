"""SP (pontos de tecnica) das classes de combate e as tecnicas novas de Aldo, Claudius, Caio, Dora, Rica,
Borg e Liliana."""
import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character, known_spells
from core.combat import BattleUnit
from core.combat import formulas, skill_points
from core.combat.buffs import add_buff, buff_pct
from core.combat.resolver import resolve_attack, resolve_spell
from core.combat.techniques import spell_range, usable_spells
from core.terrain import TerrainRegistry, load_battle_map
from core.turns import Battle

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def catalog():
    return GameCatalog.from_dir(DATA)


@pytest.fixture(scope="module")
def registry():
    return TerrainRegistry.from_json(DATA / "terrains.json")


@pytest.fixture(scope="module")
def plain_map(registry):
    return load_battle_map(ROOT / "maps/test_battle.tmx", registry)


@pytest.fixture(scope="module")
def lake_map(registry):
    return load_battle_map(ROOT / "maps/c1_travessia.tmx", registry)      # (10, 0) e agua, (8, 0) e campo


def unit(catalog, cls, level, weapon=None, pos=(1, 1), team="ally", name="H", sp=0):
    u = BattleUnit(create_character(catalog, name, cls, level, random.Random(1), weapon=weapon), pos, team)
    u.sp = sp
    return u


def foe(catalog, pos=(2, 1), cls="orc", level=10, name="Orc"):
    return BattleUnit(create_character(catalog, name, cls, level, random.Random(2)), pos, "enemy")


# ---------- SP ----------
@pytest.mark.parametrize("cls", ["warrior", "knight", "winged_warrior", "merman", "archer", "barbarian",
                                 "gladiator", "paladin", "sky_lord", "tide_lord", "sniper", "berserker"])
def test_combat_classes_use_sp_not_mp(catalog, cls):
    u = unit(catalog, cls, 12)
    assert skill_points.uses_sp(u) and u.character.stats.max_mp == 0
    assert skill_points.max_sp(u) == u.character.char_class.sp + 12
    assert u.sp == 0                                           # toda batalha comeca zerada


def test_hits_fill_sp_by_damage_and_cap(catalog, plain_map):
    aldo, orc = unit(catalog, "warrior", 10, "short_sword"), foe(catalog)
    for seed in range(40):
        out = resolve_attack(aldo, orc, plain_map, [aldo, orc], random.Random(seed))
        dealt = sum(s.damage for s in out.strikes if s.attacker is aldo and s.hit)
        if dealt:
            expected = sum(max(1, round(s.damage * 0.3 * (1.5 if s.crit else 1)))
                           for s in out.strikes if s.attacker is aldo and s.hit)
            assert aldo.sp == min(skill_points.max_sp(aldo), expected)
            break
        orc.character.hp = orc.character.stats.max_hp
    aldo.sp = skill_points.max_sp(aldo) - 1
    orc.character.hp = orc.character.stats.max_hp
    for seed in range(100, 200):
        out = resolve_attack(aldo, orc, plain_map, [aldo, orc], random.Random(seed))
        if any(s.hit and s.attacker is aldo for s in out.strikes):
            break
        orc.character.hp = orc.character.stats.max_hp
    assert aldo.sp == skill_points.max_sp(aldo)                # nunca passa do maximo


def test_technique_spends_sp_and_needs_enough(catalog, plain_map):
    aldo, orc = unit(catalog, "warrior", 10, "short_sword", sp=5), foe(catalog)
    with pytest.raises(ValueError):
        resolve_spell(aldo, "double_strike", 1, orc.pos, plain_map, [aldo, orc], catalog, random.Random(0))
    aldo.sp = 20
    out = resolve_spell(aldo, "double_strike", 1, orc.pos, plain_map, [aldo, orc], catalog, random.Random(0))
    assert aldo.sp == 8 and out.resource == "SP" and out.mp_spent == 12
    assert aldo.character.mp == 0


def test_sp_survives_quicksave(catalog, plain_map):
    aldo, orc = unit(catalog, "warrior", 10, "short_sword", sp=7), foe(catalog)
    battle = Battle(plain_map, [aldo, orc], catalog, random.Random(1))
    battle.start()
    state = battle.turn_state()
    aldo.sp = 0
    battle.restore_turn_state(state)
    assert aldo.sp == 7


def test_learn_levels(catalog):
    assert known_spells(unit(catalog, "warrior", 5).character, catalog).get("double_strike") is None
    assert {"double_strike", "full_focus"} <= set(known_spells(unit(catalog, "warrior", 12).character, catalog))
    assert "charge" in known_spells(unit(catalog, "knight", 7).character, catalog)
    assert "death_dive" in known_spells(unit(catalog, "winged_warrior", 6).character, catalog)
    assert {"water_jet", "water_shield"} <= set(known_spells(unit(catalog, "merman", 10).character, catalog))
    assert "precise_shot" in known_spells(unit(catalog, "archer", 8).character, catalog)
    assert {"berserk", "north_fury"} <= set(known_spells(unit(catalog, "barbarian", 12).character, catalog))
    assert "bard_dance" in known_spells(unit(catalog, "bard", 7).character, catalog)


# ---------- Aldo ----------
def test_double_strike_hits_twice_never_misses(catalog, plain_map):
    aldo = unit(catalog, "warrior", 12, "short_sword", sp=50)
    orc = foe(catalog, level=20)
    out = resolve_spell(aldo, "double_strike", 1, orc.pos, plain_map, [aldo, orc], catalog, random.Random(3))
    e = out.effects[0]
    assert len(e.strikes) == 2 and all(d > 0 for d, _, _ in e.strikes)
    assert e.amount == sum(d for d, _, _ in e.strikes)
    crits = 0
    for seed in range(60):
        aldo.sp, orc.character.hp = 50, orc.character.stats.max_hp
        crits += resolve_spell(aldo, "double_strike", 1, orc.pos, plain_map, [aldo, orc], catalog,
                               random.Random(seed)).effects[0].crit
    assert 0 < crits < 60                                       # critico e sorteado, nao garantido


def test_full_focus_dodges_and_counters_once(catalog, plain_map):
    aldo = unit(catalog, "warrior", 12, "short_sword", sp=50)
    out = resolve_spell(aldo, "full_focus", 1, aldo.pos, plain_map, [aldo], catalog, random.Random(0))
    assert buff_pct(aldo, "focus") == 100
    orc = foe(catalog, level=12)
    hp = aldo.character.hp
    res = resolve_attack(orc, aldo, plain_map, [aldo, orc], random.Random(0))
    assert res.focus and not res.strikes[0].hit and aldo.character.hp == hp
    assert res.strikes[1].is_counter and res.strikes[1].hit and res.strikes[1].attacker is aldo
    assert not buff_pct(aldo, "focus")                          # gasto no primeiro ataque
    res2 = resolve_attack(orc, aldo, plain_map, [aldo, orc], random.Random(0))
    assert not res2.focus


def test_full_focus_dodges_physical_techniques_not_magic(catalog, plain_map):
    aldo = unit(catalog, "warrior", 12, "short_sword")
    add_buff(aldo, "focus", 100, 2)
    rogue = unit(catalog, "rogue", 18, "short_sword", pos=(2, 1), team="enemy", name="Ladra")
    rogue.character.mp = 50
    out = resolve_spell(rogue, "swift_slash", 1, aldo.pos, plain_map, [aldo, rogue], catalog, random.Random(0))
    assert out.effects[0].dodged and out.effects[0].amount == 0 and not buff_pct(aldo, "stun")
    add_buff(aldo, "focus", 100, 2)
    mage = unit(catalog, "mage", 10, pos=(3, 1), team="enemy", name="Mago")
    out = resolve_spell(mage, "blaze", 1, aldo.pos, plain_map, [aldo, mage], catalog, random.Random(0))
    assert not out.effects[0].dodged and out.effects[0].amount > 0 and buff_pct(aldo, "focus")


# ---------- Claudius, Caio, Rica ----------
def test_charge_melee_only_and_stuns(catalog, plain_map):
    claudius = unit(catalog, "knight", 10, sp=50)
    assert spell_range(claudius, catalog.get_spell("charge"), catalog.get_spell("charge").level(1)) == (1, 1)
    orc = foe(catalog, level=14)
    out = resolve_spell(claudius, "charge", 1, orc.pos, plain_map, [claudius, orc], catalog, random.Random(0))
    if orc.is_alive:
        assert out.effects[0].stun == 1 and buff_pct(orc, "stun") == 1


def test_death_dive_reaches_two_cells(catalog, plain_map):
    caio = unit(catalog, "winged_warrior", 8, sp=50)
    orc = foe(catalog, pos=(3, 1))
    out = resolve_spell(caio, "death_dive", 1, orc.pos, plain_map, [caio, orc], catalog, random.Random(0))
    assert out.effects[0].amount > 0


def test_archer_focused_shot_120_and_two_extra_cells(catalog, plain_map):
    rica = unit(catalog, "archer", 8, "short_bow", sp=50)
    w = rica.character.weapon
    spell = catalog.get_spell("precise_shot")
    assert spell_range(rica, spell, spell.level(1)) == (w.min_range, w.max_range + 2)
    orc = foe(catalog, pos=(1 + w.max_range + 2, 1))
    plain = formulas.spell_damage(rica, orc, spell.level(1), plain_map, "precise_shot")
    assert formulas.spell_damage(rica, orc, spell.level(1), plain_map, "precise_shot", spell) == pytest.approx(plain * 1.2, abs=1)
    out = resolve_spell(rica, "precise_shot", 1, orc.pos, plain_map, [rica, orc], catalog, random.Random(0))
    assert out.effects[0].amount > 0 and out.effects[0].stun == 0


# ---------- Dora ----------
def test_water_techniques_only_from_water(catalog, lake_map):
    dora = unit(catalog, "merman", 10, sp=50, pos=(8, 0))
    known = known_spells(dora.character, catalog)
    assert not {"water_jet", "water_shield"} & set(usable_spells(dora, catalog, known, lake_map))
    orc = foe(catalog, pos=(10, 0))
    with pytest.raises(ValueError):
        resolve_spell(dora, "water_jet", 1, orc.pos, lake_map, [dora, orc], catalog, random.Random(0))
    dora.pos, orc.pos = (10, 0), (8, 0)
    assert {"water_jet", "water_shield"} <= set(usable_spells(dora, catalog, known, lake_map))
    out = resolve_spell(dora, "water_jet", 1, orc.pos, lake_map, [dora, orc], catalog, random.Random(0))
    assert out.effects[0].amount > 0
    orc.pos = (13, 0)                                              # 3 casas: ainda alcanca
    resolve_spell(dora, "water_jet", 1, orc.pos, lake_map, [dora, orc], catalog, random.Random(0))
    resolve_spell(dora, "water_shield", 1, dora.pos, lake_map, [dora], catalog, random.Random(0))
    assert buff_pct(dora, "defense") == 30
    assert next(b for b in dora.buffs if b["stat"] == "defense")["turns"] == 4


# ---------- Borg ----------
def test_berserk_trades_defense_for_speed_and_power(catalog, plain_map):
    borg = unit(catalog, "barbarian", 12, sp=50)
    resolve_spell(borg, "berserk", 1, borg.pos, plain_map, [borg], catalog, random.Random(0))
    assert buff_pct(borg, "agility") == 30 and buff_pct(borg, "attack") == 20 and buff_pct(borg, "defense") == -20


def test_north_fury_stuns_only_on_crit(catalog, plain_map):
    seen = set()
    for seed in range(80):
        borg = unit(catalog, "barbarian", 12, sp=50)
        orc = foe(catalog, level=25)
        out = resolve_spell(borg, "north_fury", 1, orc.pos, plain_map, [borg, orc], catalog, random.Random(seed))
        e = out.effects[0]
        if e.killed:
            continue
        assert (e.stun == 1) == e.crit
        seen.add(e.crit)
    assert seen == {True, False}


# ---------- Liliana ----------
def test_bard_dance_agility_and_movement(catalog, plain_map):
    lili = unit(catalog, "bard", 7)
    lili.character.mp = 20
    before = lili.move_points
    out = resolve_spell(lili, "bard_dance", 1, lili.pos, plain_map, [lili], catalog, random.Random(0))
    assert out.resource == "MP" and buff_pct(lili, "agility") == 30 and lili.move_points == before + 1


# ---------- IA ----------
def test_ai_uses_sp_techniques_only_when_affordable(catalog, plain_map):
    from core.turns.ai import plan_turn
    borg = unit(catalog, "barbarian", 14, pos=(1, 1), team="enemy")
    hero = unit(catalog, "knight", 14, pos=(2, 1), name="Heroi")
    assert plan_turn(borg, plain_map, [borg, hero], catalog).action == "attack"     # 0 SP: so ataque
    borg.sp = 50
    plan = plan_turn(borg, plain_map, [borg, hero], catalog)
    assert plan.action in ("attack", "spell")


def test_crit_hits_give_more_sp(catalog):
    a = unit(catalog, "warrior", 10, "short_sword")
    b = unit(catalog, "warrior", 10, "short_sword")
    skill_points.gain(a, 20)
    skill_points.gain(b, 20, crit=True)
    assert a.sp == 6 and b.sp == 9


# ---------- combate aereo ----------
def test_flyers_dodge_ground_melee_and_bows_hit_better(catalog):
    from core.combat.flight import AIR_EVADE, ANTI_AIR, airborne, hit_modifier
    caio = unit(catalog, "winged_warrior", 10, pos=(2, 1), team="enemy")
    bat = unit(catalog, "giant_bat", 5, pos=(2, 2), team="enemy", name="Morcego")
    aldo = unit(catalog, "warrior", 10, "short_sword", pos=(1, 1))
    rica = unit(catalog, "archer", 10, "short_bow", pos=(4, 1))
    other = unit(catalog, "winged_warrior", 10, pos=(3, 1))
    assert airborne(caio) and airborne(bat) and not airborne(aldo)
    assert hit_modifier(aldo, caio) == -AIR_EVADE and hit_modifier(aldo, bat) == -AIR_EVADE
    assert hit_modifier(rica, caio) == ANTI_AIR
    assert hit_modifier(other, caio) == 0 and hit_modifier(caio, aldo) == 0


def _dragon_boss(catalog):
    import json
    for f in (DATA / "battles").glob("*.json"):
        raw = json.loads(f.read_text(encoding="utf-8"))
        if any(e.get("class") == "red_dragon" for e in raw.get("enemies", [])):
            boss = (raw.get("objective") or {}).get("boss")
            if boss:
                return unit(catalog, "red_dragon", 40, pos=(5, 5), team="enemy", name=boss)
    pytest.skip("chefe dragao fora da demo")


def test_boss_dragon_starts_grounded_and_flies_when_wounded(catalog, plain_map):
    from core.combat.flight import airborne, hit_modifier
    from core.turns.ai import plan_turn
    dragon = _dragon_boss(catalog)
    knight = unit(catalog, "knight", 30, pos=(5, 6), name="Claudius")
    assert not airborne(dragon) and hit_modifier(knight, dragon) == 0     # chefe comeca no chao
    dragon.character.mp = 99
    assert plan_turn(dragon, plain_map, [dragon, knight], catalog).spell != ("take_flight", 1)
    dragon.character.hp = round(dragon.character.stats.max_hp * 0.7)
    plan = plan_turn(dragon, plain_map, [dragon, knight], catalog)
    assert plan.spell == ("take_flight", 1)
    resolve_spell(dragon, "take_flight", 1, dragon.pos, plain_map, [dragon, knight], catalog, random.Random(0))
    assert airborne(dragon) and hit_modifier(knight, dragon) < 0


# ---------- SP inicial e Escudo Refletor ----------
def test_battle_starts_with_5_sp(catalog, plain_map):
    aldo, orc = unit(catalog, "warrior", 10, "short_sword"), foe(catalog, pos=(8, 8))
    mage = unit(catalog, "mage", 10, pos=(1, 2), name="Elias")
    Battle(plain_map, [aldo, mage, orc], catalog, random.Random(1)).start()
    assert aldo.sp == skill_points.START_SP == 5 and mage.sp == 0


def _knight_with_shield(catalog, sp=50):
    k = unit(catalog, "knight", 12, sp=sp, name="Claudius")
    k.character.equip_accessory(catalog.accessories["buckler"])
    return k


def test_shield_reflect_needs_a_shield(catalog, plain_map):
    bare = unit(catalog, "knight", 12, sp=50)
    known = known_spells(bare.character, catalog)
    assert "shield_reflect" in known and "shield_reflect" not in usable_spells(bare, catalog, known)
    with pytest.raises(ValueError):
        resolve_spell(bare, "shield_reflect", 1, bare.pos, plain_map, [bare], catalog, random.Random(0))
    k = _knight_with_shield(catalog)
    assert "shield_reflect" in usable_spells(k, catalog, known_spells(k.character, catalog))


def test_shield_reflect_returns_30_percent_for_two_turns_without_killing(catalog, plain_map):
    k = _knight_with_shield(catalog)
    resolve_spell(k, "shield_reflect", 1, k.pos, plain_map, [k], catalog, random.Random(0))
    assert buff_pct(k, "reflect") == 30
    orc = foe(catalog, level=12)
    for seed in range(40):
        hp = orc.character.hp
        out = resolve_attack(orc, k, plain_map, [k, orc], random.Random(seed))
        hit = next((s for s in out.strikes if s.attacker is orc and s.hit), None)
        if hit:
            assert hit.reflected == max(1, round(hit.damage * 0.3))
            break
        k.character.hp = k.character.stats.max_hp
    assert buff_pct(k, "reflect") == 30                       # nao se gasta: vale ate acabar os turnos
    orc.character.hp = 1
    out = resolve_attack(orc, k, plain_map, [k, orc], random.Random(1))
    assert orc.character.hp >= 1 or any(s.is_counter and s.killed for s in out.strikes)
    rogue = unit(catalog, "rogue", 18, "short_sword", pos=(2, 1), team="enemy", name="Ladra")
    rogue.character.mp = 50
    out = resolve_spell(rogue, "swift_slash", 1, k.pos, plain_map, [k, rogue], catalog, random.Random(0))
    assert out.effects[0].reflected == max(1, round(out.effects[0].amount * 0.3))
