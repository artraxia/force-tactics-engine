from pathlib import Path

import pytest

from core.terrain import BattleMap, MovementType, TerrainRegistry, compute_move_range, load_battle_map

ROOT = Path(__file__).resolve().parent.parent
LEGEND = {".": "plain", "F": "forest", "M": "mountain", "w": "shallow_water",
          "W": "deep_water", "=": "road", "V": "village"}


@pytest.fixture(scope="module")
def registry() -> TerrainRegistry:
    return TerrainRegistry.from_json(ROOT / "data/terrains.json")


def make_map(rows, registry):
    return BattleMap.from_strings(rows, LEGEND, registry)


def test_registry_costs_and_land_effect(registry):
    forest = registry.get("forest")
    assert forest.land_effect == 30
    assert forest.move_cost(MovementType.INFANTRY) == 2
    assert forest.move_cost(MovementType.FLYING) == 1
    assert not registry.get("mountain").is_passable(MovementType.CAVALRY)
    assert registry.get("village").hp_regen_pct == 10


def test_unknown_terrain_raises(registry):
    with pytest.raises(KeyError):
        registry.get("nao_existe")


def test_plain_range_is_diamond(registry):
    m = make_map(["....."] * 5, registry)
    rng = compute_move_range(m, (2, 2), 2, MovementType.INFANTRY)
    assert len(rng.destinations) == 13  # losango de raio 2
    assert not rng.can_reach((0, 0))


def test_forest_costs_more_for_infantry(registry):
    m = make_map(["FFFFF"], registry)
    rng = compute_move_range(m, (0, 0), 4, MovementType.INFANTRY)
    assert rng.can_reach((2, 0)) and not rng.can_reach((3, 0))
    assert rng.costs[(2, 0)] == 4


def test_cavalry_cannot_enter_mountain_but_flyer_can(registry):
    m = make_map([".M."], registry)
    cav = compute_move_range(m, (0, 0), 5, MovementType.CAVALRY)
    fly = compute_move_range(m, (0, 0), 5, MovementType.FLYING)
    assert not cav.can_reach((1, 0)) and not cav.can_reach((2, 0))
    assert fly.can_reach((2, 0))


def test_aquatic_prefers_water(registry):
    m = make_map(["WWWW.."], registry)
    rng = compute_move_range(m, (0, 0), 4, MovementType.AQUATIC)
    assert rng.can_reach((3, 0))
    assert not rng.can_reach((4, 0))  # planicie custa 3 para aquatico


def test_enemies_block_passage(registry):
    m = make_map(["....."], registry)
    rng = compute_move_range(m, (0, 0), 4, MovementType.INFANTRY, blocked=[(2, 0)])
    assert rng.can_reach((1, 0))
    assert not rng.can_reach((3, 0))


def test_allies_passable_but_not_destination(registry):
    m = make_map(["....."], registry)
    rng = compute_move_range(m, (0, 0), 4, MovementType.INFANTRY, occupied_by_allies=[(2, 0)])
    assert not rng.can_reach((2, 0))
    assert rng.can_reach((3, 0))
    assert rng.path_to((3, 0)) == [(0, 0), (1, 0), (2, 0), (3, 0)]


def test_path_prefers_cheaper_route(registry):
    m = make_map(["...",
                  "FF.",
                  "..."], registry)
    rng = compute_move_range(m, (0, 0), 6, MovementType.INFANTRY)
    path = rng.path_to((0, 2))
    assert sum(m.move_cost(p, MovementType.INFANTRY) for p in path[1:]) == rng.costs[(0, 2)] == 3


def test_load_tmx_from_tiled(registry):
    m = load_battle_map(ROOT / "maps/test_battle.tmx", registry)
    assert (m.width, m.height) == (20, 15)
    assert m.terrain_at((0, 0)).id == "mountain"
    assert m.terrain_at((0, 6)).id == "road"
    assert m.terrain_at((4, 7)).id == "village"
    assert m.terrain_at((11, 2)).id == "deep_water"
