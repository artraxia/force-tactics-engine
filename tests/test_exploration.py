"""Exploracao livre do mapa-mundi: encontros aleatorios, fuga e baus."""
import random
from pathlib import Path

import pytest

from core.characters import GameCatalog
from core.combat import experience
from core.events import (
    CampaignState, WorldMap, complete_battle, definition_from_raw, leave_encounter, load_campaign, new_campaign,
    save_campaign, setup_battle,
)
from core.events import encounter as enc
from core.events.variation import load_rules
from core.terrain import TerrainRegistry, load_battle_map

from tests import content
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CHAPTERS = content.CHAPTERS
MID = content.battle("battle_13", "battle_04")      # batalha do meio da campanha


@pytest.fixture(scope="module")
def catalog() -> GameCatalog:
    return GameCatalog.from_dir(DATA)


@pytest.fixture(scope="module")
def registry() -> TerrainRegistry:
    return TerrainRegistry.from_json(DATA / "terrains.json")


def _state(catalog, battle_id=MID, party=6) -> CampaignState:
    state = new_campaign(DATA, catalog, random.Random(1))
    state.set_party([c.name for c in state.everyone[:party]])
    state.battle_id = battle_id
    return state


# ---------- mapa ----------
@pytest.mark.parametrize("chapter", CHAPTERS)
def test_world_is_explorable_and_chests_reachable(chapter, registry):
    from collections import deque
    world = WorldMap.load(DATA / f"world/{chapter}.json", ROOT)
    terrain = load_battle_map(world.map_path, registry)
    start = world.stops[0].pos
    seen, todo = {start}, deque([start])
    while todo:
        x, y = todo.popleft()
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n not in seen and terrain.in_bounds(n) and enc.walkable(terrain.terrain_at(n).id):
                seen.add(n)
                todo.append(n)
    assert all(s.pos in seen for s in world.stops), "toda parada da rota precisa ser alcancavel a pe"
    assert len(world.chests) >= 4
    assert all(tuple(c["pos"]) in seen for c in world.chests)
    assert len({c["id"] for c in world.chests}) == len(world.chests)


def test_revealed_stops_and_start_position():
    world = WorldMap.load(DATA / "world/chapter1.json", ROOT)
    shown = {s.place for _, s in world.revealed("battle_04")}
    assert {"battle_01", "battle_03", "vila_da_ponte", "battle_04"} <= shown
    assert "battle_05" not in shown and "battle_10" not in shown
    assert world.start_pos("battle_04") == world.stops[world.index_of("battle_04", True)].pos   # cidade antes
    assert world.start_pos("battle_01") == world.stops[0].pos


def test_step_rates():
    assert enc.step_rate("village", False) == 0
    assert enc.step_rate("road", False) < enc.step_rate("plain", False) < enc.step_rate("forest", False)
    assert enc.step_rate("plain", True) > enc.step_rate("plain", False)
    assert not enc.walkable("mountain") and not enc.walkable("lava") and enc.walkable("road")


# ---------- encontros ----------
@pytest.mark.parametrize("battle_id", content.present(["battle_01", "battle_02", "battle_08", "battle_13", "battle_20", "battle_33", "battle_47"]))
def test_generated_encounter_is_valid(battle_id, catalog, registry):
    rules = load_rules(DATA)
    regular = {c for classes in rules["roles"].values() for c in classes}
    state = _state(catalog, battle_id)
    for seed in range(6):
        raw = enc.generate(DATA, catalog, battle_id, random.Random(seed), danger=seed % 2 == 0, leader=state.leader)
        defn = definition_from_raw(raw, DATA)
        assert defn.encounter and defn.scale_as == battle_id and defn.next is None
        assert 3 <= len(defn.enemies) <= enc.MAX_ENEMIES
        assert all(e["class"] in regular for e in defn.enemies), "chefes nunca aparecem em encontros"
        assert len({tuple(e["pos"]) for e in defn.enemies}) == len(defn.enemies)
        battle = setup_battle(defn, state, catalog, registry, random.Random(seed))
        assert enc.MIN_XP_SCALE <= battle.xp_scale <= enc.XP_SCALE
        assert {u.pos for u in battle.units if u.team == "ally"} <= set(defn.start_positions)


def test_encounter_levels_follow_campaign(catalog):
    def avg(bid, danger):
        levels = [e["level"] for s in range(20)
                  for e in enc.generate(DATA, catalog, bid, random.Random(s), danger=danger)["enemies"]]
        return sum(levels) / len(levels)
    seq = content.present(["battle_03", "battle_09", "battle_19", "battle_29", "battle_49"])
    levels = [avg(b, False) for b in seq]
    assert levels == sorted(levels) and len(set(levels)) == len(levels)
    assert avg(seq[-1], True) > avg(seq[-1], False)


def test_encounter_victory_keeps_campaign_and_pays_less(catalog, registry):
    state = _state(catalog, MID)
    raw = enc.generate(DATA, catalog, MID, random.Random(3))
    state.encounter = raw
    defn = definition_from_raw(raw, DATA)
    gold = state.inventory.gold
    lines = complete_battle(state, defn, None)
    assert state.battle_id == MID and MID not in state.completed
    assert state.encounter is None
    assert state.inventory.gold == gold + defn.reward_gold and (lines or defn.reward_gold == 0)
    from core.events import load_battle_definition
    assert defn.reward_gold < load_battle_definition(DATA, MID).reward_gold


def test_xp_scale_reduces_experience(catalog, registry):
    from core.turns import Battle
    from core.combat import BattleUnit
    from core.characters import create_character
    gains = []
    for scale in (1.0, enc.XP_SCALE):
        rng = random.Random(0)
        hero = create_character(catalog, "H", "warrior", 5, random.Random(1), weapon="long_sword")
        foe = create_character(catalog, "F", "goblin", 5, random.Random(2))
        m = load_battle_map(DATA.parent / "maps/test_battle.tmx", registry)
        b = Battle(m, [BattleUnit(hero, (1, 1), "ally"), BattleUnit(foe, (2, 1), "enemy")], catalog, rng,
                   xp_scale=scale)
        b.start()
        b.current = b.units[0]
        out = b.attack(b.units[1])
        gains.append(out.xp[b.units[0]])
    assert gains[1] < gains[0] or gains[0] <= experience.MISS_XP
    assert experience.XP_SCALE == 1.0, "o multiplicador nao vaza para fora da acao"


def test_flee_chance_bounds_and_roll(catalog, registry):
    state = _state(catalog, MID)
    raw = enc.generate(DATA, catalog, MID, random.Random(5))
    battle = setup_battle(definition_from_raw(raw, DATA), state, catalog, registry, random.Random(5))
    pct = enc.flee_chance(battle)
    assert enc.FLEE_MIN <= pct <= enc.FLEE_MAX
    wins = sum(enc.try_flee(battle) for _ in range(2000))
    assert abs(wins / 2000 * 100 - pct) < 5
    for u in battle.units:                       # sem inimigos vivos: fuga garantida no maximo
        if u.team != "ally":
            u.character.hp = 0
    assert enc.flee_chance(battle) == enc.FLEE_MAX


def test_leave_encounter_restores_party(catalog):
    state = _state(catalog)
    state.encounter = {"id": "enc_x"}
    state.party[0].hp = 1
    leave_encounter(state)
    assert state.encounter is None and state.party[0].hp == state.party[0].stats.max_hp


# ---------- baus ----------
def test_chest_loot_odds_by_chapter(catalog):
    classes = {c.char_class.id for c in new_campaign(DATA, catalog, random.Random(0)).everyone}

    def tiers(chapter, cycle=0, n=600):
        out = []
        for s in range(n):
            ref = enc.roll_chest(catalog, chapter, classes, random.Random(s), cycle, DATA)
            item = catalog.get_weapon(ref.id) if ref.kind == "weapon" else \
                catalog.get_accessory(ref.id) if ref.kind == "accessory" else None
            out.append(getattr(item, "tier", 0))
        return out
    c1 = tiers(1)
    assert max(c1) <= 3, "capitulo 1 nunca da lendario nem epico"
    c5 = tiers(5)
    assert any(t >= 5 for t in c5) and any(t == 4 for t in c5)
    assert sum(t >= 5 for t in tiers(5, cycle=3)) > sum(t >= 5 for t in c5)
    assert enc.loot_odds(3) == (45, 45, 8, 2) and enc.loot_odds(3, 1) == (43, 45, 8, 4)


def test_chest_gear_is_usable_by_roster(catalog):
    state = new_campaign(DATA, catalog, random.Random(0))
    warriors_only = {"warrior"}
    _, types = enc._usable_classes(catalog, warriors_only)
    for s in range(300):
        ref = enc.roll_chest(catalog, 4, warriors_only, random.Random(s))
        if ref.kind == "weapon":
            assert catalog.get_weapon(ref.id).type in types
    assert state.everyone


# ---------- save ----------
def test_save_roundtrip_and_old_saves(tmp_path, catalog):
    state = _state(catalog)
    state.world_pos = {"world": "Capitulo 2", "pos": [3, 4]}
    state.safe_pos = {"world": "Capitulo 2", "pos": [5, 5]}
    state.chests = ["c2_bau1"]
    state.encounter = enc.generate(DATA, catalog, MID, random.Random(2))
    path = tmp_path / "s.json"
    save_campaign(path, state)
    back = load_campaign(path, catalog)
    assert back.world_pos == state.world_pos and back.safe_pos == state.safe_pos
    assert back.chests == ["c2_bau1"] and back.encounter == state.encounter
    old = state.to_dict()
    for k in ("world_pos", "safe_pos", "chests", "encounter"):
        old.pop(k)
    legacy = CampaignState.from_dict(old, catalog)
    assert legacy.world_pos is None and legacy.chests == [] and legacy.encounter is None


def test_ngplus_refills_chests(catalog):
    from core.events.ngplus import start_new_game_plus
    state = _state(catalog)
    state.chests, state.world_pos = ["c1_bau1"], {"world": "x", "pos": [1, 1]}
    start_new_game_plus(state, "battle_01")
    assert state.chests == [] and state.world_pos is None and state.cycle == 1


def test_encounter_xp_drops_when_overleveled(catalog):
    from core.characters import create_character
    def party(level):
        return [create_character(catalog, f"h{i}", "warrior", level, random.Random(i)) for i in range(4)]
    from core.events.ngplus import expected_level
    exp = round(expected_level(25))
    at, over2, way = (enc.xp_scale_for(party(lv), "battle_25") for lv in (exp - 1, exp + 2, exp + 9))
    assert at == enc.XP_SCALE
    assert over2 < at and abs(over2 - enc.XP_SCALE * (1 - 2 * enc.OVERLEVEL_CUT)) < 0.08
    assert way == enc.MIN_XP_SCALE
    assert enc.xp_scale_for(party(exp + 9), "battle_25", cycle=1) == enc.XP_SCALE   # NG+ nao corta
