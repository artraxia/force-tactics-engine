import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character, known_spells, promote
from core.combat import (
    BattleUnit, attack_forecast, attack_targets, aura_bonus, cells_in_range, resolve_attack,
    resolve_spell, spell_area,
)
from core.combat import experience, formulas
from core.terrain import BattleMap, TerrainRegistry

ROOT = Path(__file__).resolve().parent.parent
LEGEND = {".": "plain", "F": "forest", "M": "mountain", "=": "road", "w": "shallow_water"}


@pytest.fixture(scope="module")
def catalog() -> GameCatalog:
    return GameCatalog.from_dir(ROOT / "data")


@pytest.fixture(scope="module")
def registry() -> TerrainRegistry:
    return TerrainRegistry.from_json(ROOT / "data/terrains.json")


@pytest.fixture
def road_map(registry) -> BattleMap:
    return BattleMap.from_strings(["=" * 7] * 7, LEGEND, registry)


def unit(catalog, name, cls, pos, team="ally", level=1, weapon=None, accessory=None, seed=1):
    ch = create_character(catalog, name, cls, level, random.Random(seed), weapon=weapon,
                          accessory=accessory)
    return BattleUnit(ch, pos, team)


# ---------- alcance ----------
def test_cells_in_range_ring(road_map):
    assert len(cells_in_range(road_map, (3, 3), 2, 3)) == 8 + 12  # aneis de distancia 2 e 3
    assert (3, 3) not in cells_in_range(road_map, (3, 3), 1, 1)


def test_bow_cannot_hit_adjacent(catalog):
    archer = unit(catalog, "Arq", "archer", (0, 0), weapon="short_bow")
    near = unit(catalog, "G1", "goblin", (1, 0), "enemy")
    far = unit(catalog, "G2", "goblin", (0, 3), "enemy")
    ally = unit(catalog, "A", "warrior", (2, 0))
    assert attack_targets(archer, [archer, near, far, ally]) == [far]


def test_dead_units_are_not_targets(catalog):
    a = unit(catalog, "A", "warrior", (0, 0), weapon="short_sword")
    g = unit(catalog, "G", "goblin", (1, 0), "enemy")
    g.character.take_damage(999)
    assert attack_targets(a, [a, g]) == []


# ---------- previsao ----------
def test_land_effect_reduces_damage(catalog, registry):
    m = BattleMap.from_strings(["=F"], LEGEND, registry)
    a = unit(catalog, "A", "warrior", (0, 0), weapon="long_sword")
    g_road = unit(catalog, "G", "goblin", (1, 0), "enemy")
    on_road = attack_forecast(a, g_road, BattleMap.from_strings(["=="], LEGEND, registry), [a, g_road])
    in_forest = attack_forecast(a, g_road, m, [a, g_road])
    assert in_forest.defender_land_effect == 30
    assert in_forest.attack.damage < on_road.attack.damage


def test_hit_and_crit_are_clamped(catalog, road_map):
    a = unit(catalog, "A", "warrior", (0, 0), level=40, weapon="long_sword")
    g = unit(catalog, "G", "goblin", (1, 0), "enemy")
    fc = attack_forecast(a, g, road_map, [a, g]).attack
    assert formulas.MIN_HIT <= fc.hit_pct <= formulas.MAX_HIT
    assert 0 <= fc.crit_pct <= formulas.MAX_CRIT


def test_no_counter_when_defender_out_of_range(catalog, road_map):
    archer = unit(catalog, "Arq", "archer", (0, 0), weapon="short_bow")
    g = unit(catalog, "G", "goblin", (0, 2), "enemy", weapon="hand_axe")
    fc = attack_forecast(archer, g, road_map, [archer, g])
    assert fc.counter is None and fc.counter_pct == 0


def test_leadership_aura_from_adjacent_ally(catalog, road_map):
    leader = unit(catalog, "L", "priest", (1, 0), accessory="leader_emblem", level=10)
    a = unit(catalog, "A", "warrior", (0, 0), weapon="short_sword")
    g = unit(catalog, "G", "goblin", (0, 1), "enemy")
    assert leader.character.stats.leadership_aura >= 1
    assert aura_bonus(a, [a, leader, g]) == leader.character.stats.leadership_aura
    with_aura = attack_forecast(a, g, road_map, [a, leader, g]).attack.hit_pct
    leader.pos = (5, 5)
    without = attack_forecast(a, g, road_map, [a, leader, g]).attack.hit_pct
    assert with_aura > without or with_aura == formulas.MAX_HIT


# ---------- resolucao ----------
def test_attack_out_of_range_raises(catalog, road_map):
    a = unit(catalog, "A", "warrior", (0, 0), weapon="short_sword")
    g = unit(catalog, "G", "goblin", (3, 0), "enemy")
    with pytest.raises(ValueError):
        resolve_attack(a, g, road_map, [a, g], random.Random(1))


def test_attack_is_deterministic_with_seed(catalog, road_map):
    def run():
        a = unit(catalog, "A", "warrior", (0, 0), weapon="short_sword")
        g = unit(catalog, "G", "goblin", (1, 0), "enemy", weapon="hand_axe")
        out = resolve_attack(a, g, road_map, [a, g], random.Random(99))
        return [(s.hit, s.crit, s.damage, s.is_counter) for s in out.strikes]
    assert run() == run()


def test_attack_applies_damage_and_awards_xp_only_to_allies(catalog, road_map):
    rng = random.Random(5)
    total_hits = 0
    for _ in range(30):
        a = unit(catalog, "A", "warrior", (0, 0), weapon="short_sword")
        g = unit(catalog, "G", "goblin", (1, 0), "enemy", weapon="hand_axe")
        out = resolve_attack(a, g, road_map, [a, g], rng)
        if out.hesitated:
            continue
        first = out.strikes[0]
        assert first.attacker is a and first.defender is g
        if first.hit:
            total_hits += 1
            assert g.character.hp < g.character.stats.max_hp or first.killed
        assert a.character.xp == out.xp[a] or a.character.level > 1
        assert g.character.xp == 0  # inimigos nao ganham XP
    assert total_hits > 15


def test_kill_gives_bonus_xp(catalog, road_map):
    a = unit(catalog, "A", "warrior", (0, 0), level=10, weapon="long_sword")
    g = unit(catalog, "G", "goblin", (1, 0), "enemy")
    g.character.hp = 1
    rng = random.Random(0)
    while True:
        out = resolve_attack(a, g, road_map, [a, g], rng)
        if out.strikes and out.strikes[0].killed:
            break
        g.character.hp = 1
    assert g in out.defeated
    assert out.xp[a] >= round(experience.KILL_XP * experience.level_factor(a.character, g.character))


def test_counter_happens_sometimes(catalog, road_map):
    rng = random.Random(3)
    counters = 0
    for _ in range(200):
        a = unit(catalog, "A", "warrior", (0, 0), weapon="short_sword")
        g = unit(catalog, "G", "goblin", (1, 0), "enemy", weapon="hand_axe", level=5)
        out = resolve_attack(a, g, road_map, [a, g], rng)
        counters += any(s.is_counter for s in out.strikes)
    assert 10 < counters < 120


# ---------- XP ----------
def test_level_factor_rewards_fighting_stronger_enemies(catalog):
    weak = create_character(catalog, "w", "warrior", 1, random.Random(1))
    strong = create_character(catalog, "s", "goblin", 10, random.Random(1))
    assert experience.level_factor(weak, strong) > 1 > experience.level_factor(strong, weak)


# ---------- magia ----------
def test_mage_spells_by_level(catalog):
    mage = create_character(catalog, "M", "mage", 1, random.Random(1))
    assert known_spells(mage, catalog) == {"blaze": 1}
    mage = create_character(catalog, "M", "mage", 12, random.Random(1))
    assert known_spells(mage, catalog) == {"blaze": 2, "freeze": 2}


def test_promoted_mage_keeps_old_spells(catalog):
    mage = create_character(catalog, "M", "mage", 20, random.Random(1))
    promote(mage, catalog)
    known = known_spells(mage, catalog)
    assert known["blaze"] == 3 and known["freeze"] == 3 and known["bolt"] == 1


def test_blaze_area_hits_multiple_enemies_but_not_allies(catalog, road_map):
    mage = unit(catalog, "M", "mage", (3, 1), level=8, weapon="wooden_staff")
    ally = unit(catalog, "A", "warrior", (2, 3))
    g1 = unit(catalog, "G1", "goblin", (3, 3), "enemy")
    g2 = unit(catalog, "G2", "goblin", (4, 3), "enemy")
    g3 = unit(catalog, "G3", "goblin", (6, 6), "enemy")
    units = [mage, ally, g1, g2, g3]
    assert len(spell_area(road_map, (3, 3), catalog.get_spell("blaze").level(2))) == 5
    mp_before = mage.character.mp
    out = resolve_spell(mage, "blaze", 2, (3, 3), road_map, units, catalog, random.Random(1))
    assert {e.target for e in out.effects} == {g1, g2}
    assert ally.character.hp == ally.character.stats.max_hp
    assert g3.character.hp == g3.character.stats.max_hp
    assert mage.character.mp == mp_before - 5
    assert mage.character.xp > 0 or mage.character.level > 8


def test_spell_requires_mp_range_and_knowledge(catalog, road_map):
    mage = unit(catalog, "M", "mage", (0, 0), weapon="wooden_staff")
    g = unit(catalog, "G", "goblin", (1, 0), "enemy")
    far = unit(catalog, "F", "goblin", (5, 5), "enemy")
    rng = random.Random(1)
    with pytest.raises(ValueError):
        resolve_spell(mage, "blaze", 2, g.pos, road_map, [mage, g], catalog, rng)  # nivel desconhecido
    with pytest.raises(ValueError):
        resolve_spell(mage, "blaze", 1, far.pos, road_map, [mage, far], catalog, rng)  # fora do alcance
    mage.character.mp = 0
    with pytest.raises(ValueError):
        resolve_spell(mage, "blaze", 1, g.pos, road_map, [mage, g], catalog, rng)  # sem MP


def test_heal_restores_hp_and_can_target_self(catalog, road_map):
    priest = unit(catalog, "P", "priest", (0, 0), weapon="wooden_staff")
    ally = unit(catalog, "A", "warrior", (1, 0))
    ally.character.take_damage(10)
    priest.character.take_damage(3)
    out = resolve_spell(priest, "heal", 1, ally.pos, road_map, [priest, ally], catalog, random.Random(1))
    assert out.effects[0].amount > 0
    assert priest.character.xp == experience.heal_xp(out.effects[0].amount, ally.character.stats.max_hp) > experience.HEAL_XP
    out = resolve_spell(priest, "heal", 1, priest.pos, road_map, [priest, ally], catalog, random.Random(1))
    assert priest.character.hp == priest.character.stats.max_hp


# ---------- dreno (necromante) ----------
def test_drain_heals_caster_with_chance(catalog, road_map):
    necro = unit(catalog, "Vento", "necromancer", (2, 2), level=5)
    g = unit(catalog, "G", "goblin", (3, 2), "enemy", level=3)
    necro.character.xp = 0
    assert catalog.get_spell("drain").drain_pct == 60
    necro.character.hp = 5
    healed, tries = 0, 0
    for seed in range(40):
        necro.character.hp = 5
        necro.character.mp = necro.character.stats.max_mp
        g.character.full_restore()
        necro.character.xp = 0            # sem level up no meio (restauraria HP)
        out = resolve_spell(necro, "drain", 1, g.pos, road_map, [necro, g], catalog, random.Random(seed))
        tries += 1
        leveled = necro.character.xp < 10 and necro.character.level > 5 and out.level_ups
        if out.drained:
            healed += 1
            assert out.drained == min(out.effects[0].amount, necro.character.stats.max_hp - 5)
            if not leveled:
                assert necro.character.hp == 5 + out.drained
        elif not leveled:
            assert necro.character.hp == 5
    assert 0.4 < healed / tries < 0.8          # ~60%
    # chama (sem dreno) nunca cura
    mage = unit(catalog, "M", "mage", (2, 3), level=5)
    mage.character.hp = 3
    out = resolve_spell(mage, "blaze", 1, g.pos, road_map, [mage, g], catalog, random.Random(1))
    assert out.drained == 0 and mage.character.hp == 3
