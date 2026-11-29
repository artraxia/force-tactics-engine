import math
import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit, distance
from core.turns import DEFEAT, HOLD, ONGOING, VICTORY, Battle, plan_turn, round_order
from core.terrain import BattleMap, TerrainRegistry

ROOT = Path(__file__).resolve().parent.parent
LEGEND = {".": "plain", "F": "forest", "M": "mountain", "=": "road", "V": "village", "W": "deep_water"}


@pytest.fixture(scope="module")
def catalog() -> GameCatalog:
    return GameCatalog.from_dir(ROOT / "data")


@pytest.fixture(scope="module")
def registry() -> TerrainRegistry:
    return TerrainRegistry.from_json(ROOT / "data/terrains.json")


def open_map(registry, w=12, h=8, row=None):
    return BattleMap.from_strings([row or "." * w] * h, LEGEND, registry)


def unit(catalog, name, cls, pos, team="ally", level=1, weapon=None, seed=1):
    return BattleUnit(create_character(catalog, name, cls, level, random.Random(seed), weapon=weapon),
                      pos, team)


# ---------- ordem de turnos ----------
def test_round_order_favors_agility(catalog):
    fast = unit(catalog, "Rapido", "archer", (0, 0), level=20)
    slow = unit(catalog, "Lento", "mage", (1, 0), level=1)
    rng = random.Random(1)
    firsts = [round_order([slow, fast], rng)[0] for _ in range(100)]
    assert firsts.count(fast) > 90


def test_round_order_skips_dead_and_is_deterministic(catalog):
    a, b, c = (unit(catalog, n, "warrior", (i, 0), seed=i) for i, n in enumerate("ABC"))
    b.character.take_damage(999)
    order1 = round_order([a, b, c], random.Random(7))
    order2 = round_order([a, b, c], random.Random(7))
    assert b not in order1 and order1 == order2


def test_each_unit_acts_once_per_round(catalog, registry):
    units = [unit(catalog, f"A{i}", "warrior", (i, 0), seed=i) for i in range(3)]
    units += [unit(catalog, f"E{i}", "goblin", (i, 7), "enemy", seed=i) for i in range(3)]
    battle = Battle(open_map(registry), units, catalog, random.Random(1))
    seen = [battle.start().unit]
    while True:
        ts = battle.end_turn()
        if ts.new_round:
            assert ts.round == 2
            break
        seen.append(ts.unit)
    assert sorted(u.name for u in seen) == sorted(u.name for u in units)


def test_village_regenerates_at_turn_start(catalog, registry):
    m = BattleMap.from_strings(["V.."], LEGEND, registry)
    a = unit(catalog, "A", "warrior", (0, 0))
    e = unit(catalog, "E", "goblin", (2, 0), "enemy")
    a.character.take_damage(10)
    battle = Battle(m, [a, e], catalog, random.Random(1))
    starts = [battle.start()]
    starts.append(battle.end_turn())
    regen = next(t for t in starts if t.unit is a).regen
    assert regen == math.ceil(a.character.stats.max_hp * 0.10)


def test_status_victory_and_defeat(catalog, registry):
    a = unit(catalog, "A", "warrior", (0, 0))
    e = unit(catalog, "E", "goblin", (1, 0), "enemy")
    battle = Battle(open_map(registry), [a, e], catalog, random.Random(1))
    assert battle.status() == ONGOING
    e.character.take_damage(999)
    assert battle.status() == VICTORY
    e.character.full_restore()
    a.character.take_damage(999)
    assert battle.status() == DEFEAT


def test_undo_move_restores_turn_origin(catalog, registry):
    a = unit(catalog, "A", "warrior", (0, 0), level=5)
    e = unit(catalog, "E", "goblin", (11, 7), "enemy")
    a.character.attributes = {k: 999 if k.value == "DES" else v for k, v in a.character.attributes.items()}
    battle = Battle(open_map(registry), [a, e], catalog, random.Random(1))
    assert battle.start().unit is a
    battle.move_current((2, 1))
    assert a.pos == (2, 1)
    battle.undo_move()
    assert a.pos == (0, 0)
    with pytest.raises(ValueError):
        battle.move_current((11, 0))


# ---------- IA ----------
def test_ai_attacks_reachable_target(catalog, registry):
    g = unit(catalog, "G", "goblin", (5, 3), "enemy", weapon="hand_axe")
    a = unit(catalog, "A", "warrior", (7, 3), weapon="short_sword")
    plan = plan_turn(g, open_map(registry), [g, a], catalog)
    assert plan.action == "attack" and plan.target is a
    assert distance(plan.destination, a.pos) == 1
    assert plan.path[0] == (5, 3) and plan.path[-1] == plan.destination


def test_ai_prefers_kill(catalog, registry):
    g = unit(catalog, "G", "goblin", (5, 3), "enemy", level=5, weapon="hand_axe")
    healthy = unit(catalog, "H", "warrior", (5, 1), weapon="short_sword")
    weak = unit(catalog, "W", "mage", (5, 5), weapon="wooden_staff")
    weak.character.hp = 2
    plan = plan_turn(g, open_map(registry), [g, healthy, weak], catalog)
    assert plan.target is weak


def test_ai_approaches_when_far(catalog, registry):
    g = unit(catalog, "G", "goblin", (0, 3), "enemy", weapon="hand_axe")
    a = unit(catalog, "A", "warrior", (11, 3))
    plan = plan_turn(g, open_map(registry), [g, a], catalog)
    assert plan.action == "wait"
    assert distance(plan.destination, a.pos) < distance(g.pos, a.pos)
    assert distance(g.pos, plan.destination) == g.move_points  # usa todo o movimento


def test_ai_hold_stays_put_when_no_target(catalog, registry):
    g = unit(catalog, "G", "goblin", (0, 3), "enemy", weapon="hand_axe")
    a = unit(catalog, "A", "warrior", (11, 3))
    plan = plan_turn(g, open_map(registry), [g, a], catalog, behavior=HOLD)
    assert plan.destination == g.pos and plan.action == "wait"


def test_ai_archer_keeps_distance(catalog, registry):
    arc = unit(catalog, "Arq", "archer", (5, 3), "enemy", weapon="short_bow")
    a = unit(catalog, "A", "warrior", (6, 3), weapon="short_sword")
    plan = plan_turn(arc, open_map(registry), [arc, a], catalog)
    assert plan.action == "attack" and distance(plan.destination, a.pos) >= 2


def test_ai_never_moves_onto_occupied_cell(catalog, registry):
    g1 = unit(catalog, "G1", "goblin", (3, 3), "enemy", weapon="hand_axe")
    g2 = unit(catalog, "G2", "goblin", (4, 3), "enemy", weapon="hand_axe")
    a = unit(catalog, "A", "warrior", (5, 3))
    plan = plan_turn(g1, open_map(registry), [g1, g2, a], catalog)
    assert plan.destination not in {g2.pos, a.pos}


def test_ai_mage_uses_area_spell_on_cluster(catalog, registry):
    mage = unit(catalog, "M", "mage", (2, 3), "enemy", level=8, weapon="wooden_staff")
    targets = [unit(catalog, f"A{i}", "warrior", p, seed=i) for i, p in enumerate([(6, 3), (7, 3), (6, 4)])]
    plan = plan_turn(mage, open_map(registry), [mage, *targets], catalog)
    assert plan.action == "spell" and plan.spell == ("blaze", 2)


def test_ai_healer_heals_wounded_ally(catalog, registry):
    priest = unit(catalog, "P", "priest", (2, 3), "enemy", weapon="wooden_staff")
    friend = unit(catalog, "F", "goblin", (3, 3), "enemy")
    friend.character.take_damage(friend.character.stats.max_hp - 1)
    foe = unit(catalog, "A", "warrior", (11, 7))
    plan = plan_turn(priest, open_map(registry), [priest, friend, foe], catalog)
    assert plan.action == "spell" and plan.spell[0] == "heal"


def test_ai_turn_executes_through_battle(catalog, registry):
    g = unit(catalog, "G", "goblin", (5, 3), "enemy", level=20, weapon="hand_axe")
    a = unit(catalog, "A", "warrior", (7, 3), weapon="short_sword")
    battle = Battle(open_map(registry), [g, a], catalog, random.Random(2))
    ts = battle.start()
    if ts.unit is not g:
        ts = battle.end_turn()
    plan = battle.plan_ai_turn()
    outcome = battle.execute_ai_action(plan)
    assert g.pos == plan.destination
    assert outcome is not None and outcome.strikes or outcome.hesitated


# ---------- afinidade de terreno (tritao na agua) ----------
def test_merman_affinity_near_water(catalog, registry):
    from core.combat import affinity_active, affinity_move_points, attack_forecast, regen_pct
    rows = ["WW........", "WW........", "..........", ".........."]
    m = BattleMap.from_strings(rows, LEGEND, registry)
    tritao = unit(catalog, "Dora", "merman", (2, 0), weapon="javelin")      # agua em x<2: a 1 casa
    longe = unit(catalog, "Dora2", "merman", (6, 3), weapon="javelin")
    assert affinity_active(tritao, m) is not None and affinity_active(longe, m) is None
    assert affinity_move_points(tritao, m) == tritao.move_points + max(1, round(tritao.move_points * 0.15))
    assert affinity_move_points(longe, m) == longe.move_points
    assert regen_pct(tritao, m) == 13 and regen_pct(longe, m) == 0
    alvo = unit(catalog, "G", "goblin", (3, 0), team="enemy", weapon="hand_axe")
    alvo2 = unit(catalog, "G2", "goblin", (7, 3), team="enemy", weapon="hand_axe")
    perto = attack_forecast(tritao, alvo, m, [tritao, alvo]).attack.damage
    sem = attack_forecast(longe, alvo2, m, [longe, alvo2]).attack.damage
    assert perto > sem
    warrior = unit(catalog, "A", "warrior", (2, 1))
    assert affinity_active(warrior, m) is None


def test_affinity_regen_beats_village(catalog, registry):
    from core.combat import regen_pct
    m = BattleMap.from_strings(["WV..", "....", "....", "...."], LEGEND, registry)
    tritao = unit(catalog, "Dora", "merman", (1, 0))      # na vila, ao lado da agua
    assert regen_pct(tritao, m) == 13                     # 30% acima dos 10% da vila
    aldo = unit(catalog, "Aldo", "warrior", (1, 0))
    assert regen_pct(aldo, m) == 10
