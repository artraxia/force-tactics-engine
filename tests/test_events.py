import random
from functools import partial
from pathlib import Path

import pytest

from core.characters import MAX_ITEMS, Attribute, GameCatalog, create_character
from core.combat import BattleUnit, item_targets, resolve_item
from core.events import (
    CampaignState, Objective, complete_battle, load_battle, load_battle_definition, load_campaign,
    new_campaign, save_battle, save_campaign, setup_battle,
)
from core.terrain import BattleMap, TerrainRegistry
from core.turns import DEFEAT, ONGOING, VICTORY

from tests import content
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def catalog() -> GameCatalog:
    return GameCatalog.from_dir(DATA)


@pytest.fixture(scope="module")
def registry() -> TerrainRegistry:
    return TerrainRegistry.from_json(DATA / "terrains.json")


def unit(catalog, name, cls, pos, team="ally", level=1, items=None):
    return BattleUnit(create_character(catalog, name, cls, level, random.Random(1), items=items), pos, team)


# ---------- itens ----------
def test_inventory_limit(catalog):
    ch = create_character(catalog, "A", "warrior", items=["herb"] * MAX_ITEMS)
    assert not ch.add_item("herb")
    with pytest.raises(ValueError):
        create_character(catalog, "B", "warrior", items=["herb"] * (MAX_ITEMS + 1))


def test_herb_heals_adjacent_ally_and_is_consumed(catalog):
    user = unit(catalog, "U", "warrior", (0, 0), items=["herb", "mana_water"])
    friend = unit(catalog, "F", "warrior", (1, 0))
    far = unit(catalog, "Far", "warrior", (3, 0))
    friend.character.take_damage(12)
    assert set(item_targets(user, [user, friend, far])) == {user, friend}
    out = resolve_item(user, 0, friend, catalog, random.Random(1))
    assert out.amount == 12 and friend.character.hp == friend.character.stats.max_hp
    assert user.character.items == ["mana_water"]
    assert user.character.xp > 0


def test_item_errors(catalog):
    user = unit(catalog, "U", "warrior", (0, 0), items=["herb"])
    far = unit(catalog, "Far", "warrior", (3, 0))
    enemy = unit(catalog, "E", "goblin", (1, 0), "enemy")
    rng = random.Random(1)
    with pytest.raises(ValueError):
        resolve_item(user, 0, far, catalog, rng)
    with pytest.raises(ValueError):
        resolve_item(user, 0, enemy, catalog, rng)
    with pytest.raises(ValueError):
        resolve_item(user, 5, user, catalog, rng)
    assert user.character.items == ["herb"]  # nada foi consumido


def test_mana_water_and_boost(catalog):
    mage = unit(catalog, "M", "mage", (0, 0), items=["mana_water", "power_water"])
    mage.character.mp = 0
    out = resolve_item(mage, 0, mage, catalog, random.Random(1))
    assert out.amount == min(10, mage.character.stats.max_mp) and mage.character.mp == out.amount
    before = mage.character.attributes[Attribute.STRENGTH]
    resolve_item(mage, 0, mage, catalog, random.Random(1))
    assert mage.character.attributes[Attribute.STRENGTH] == before + 2


# ---------- objetivos ----------
def test_objective_defeat_all_and_leader(catalog):
    hero = unit(catalog, "Aldo", "warrior", (0, 0))
    other = unit(catalog, "Bia", "warrior", (1, 0))
    foe = unit(catalog, "G", "goblin", (2, 0), "enemy")
    obj = Objective.from_dict({"type": "defeat_all", "leader": "Aldo"})
    units = [hero, other, foe]
    assert obj.status(units) == ONGOING
    hero.character.take_damage(999)
    assert obj.status(units) == DEFEAT          # lider caiu, mesmo com aliado vivo
    hero.character.full_restore()
    foe.character.take_damage(999)
    assert obj.status(units) == VICTORY


def test_objective_defeat_boss_ignores_minions(catalog):
    hero = unit(catalog, "Aldo", "warrior", (0, 0))
    boss = unit(catalog, "Rei", "gladiator", (2, 0), "enemy")
    minion = unit(catalog, "G", "goblin", (3, 0), "enemy")
    obj = Objective.from_dict({"type": "defeat_boss", "boss": "Rei"})
    assert obj.status([hero, boss, minion]) == ONGOING
    boss.character.take_damage(999)
    assert obj.status([hero, boss, minion]) == VICTORY
    assert "Rei" in obj.describe()


def test_invalid_objective():
    with pytest.raises(ValueError):
        Objective.from_dict({"type": "defeat_boss"})
    with pytest.raises(ValueError):
        Objective.from_dict({"type": "survive_forever"})


def fresh(catalog, seed=1):
    """Campanha nova com a formacao sugerida da primeira batalha."""
    state = new_campaign(DATA, catalog, random.Random(seed))
    state.set_party(state.suggested_party(len(load_battle_definition(DATA, state.battle_id).start_positions)))
    return state


# ---------- campanha ----------
def test_campaign_flow(catalog, registry):
    state = new_campaign(DATA, catalog, random.Random(1))
    assert state.party == [] and len(state.reserve) == 13 and state.leader == "Aldo"
    state.set_party(["Fiora", "Claudius", "Elias", "Dora", "Caio"])
    assert [c.name for c in state.party] == ["Aldo", "Fiora", "Claudius", "Elias", "Dora", "Caio"]   # lider primeiro
    assert len(state.reserve) == 7
    d1 = load_battle_definition(DATA, state.battle_id)
    b1 = setup_battle(d1, state, catalog, registry, random.Random(1))
    assert b1.objective.leader == "Aldo"
    allies = [u for u in b1.units if u.team == "ally"]
    assert all(u.character is c for u, c in zip(allies, state.party))  # mesmo objeto: dano persiste

    allies[0].character.take_damage(5)
    allies[0].character.xp = 42
    complete_battle(state, d1)
    assert state.battle_id == "battle_03" and state.completed == ["battle_01"]
    assert state.party[0].hp == state.party[0].stats.max_hp and state.party[0].xp == 42

    d2 = load_battle_definition(DATA, state.battle_id)
    state.set_party(["Rica", "Nina", "Vento", "Fiora"])          # troca a formacao no Quartel
    assert [c.name for c in state.party] == ["Aldo", "Rica", "Nina", "Vento", "Fiora"]
    setup_battle(d2, state, catalog, registry, random.Random(1))
    assert len(state.everyone) == 13                               # ninguem some nem duplica
    complete_battle(state, d2)
    assert state.battle_id == "battle_04"
    # capitulo 1 (fortaleza orc, tela 10) emenda no capitulo 2 (coracao da floresta, tela 20), sem ciclo
    seen = []
    bid = "battle_01"
    while bid:
        assert bid not in seen, "ciclo na cadeia de batalhas"
        seen.append(bid)
        bid = load_battle_definition(DATA, bid).next
    assert len(seen) == len(content.BATTLES)
    assert all(seen[i] == f"battle_{i + 1:02d}" for i in range(9, len(seen), 10))       # cada capitulo fecha no chefe


def test_campaign_save_roundtrip(catalog, registry, tmp_path):
    state = fresh(catalog)
    setup_battle(load_battle_definition(DATA, state.battle_id), state, catalog, registry, random.Random(1))
    state.party[1].take_damage(3)
    save_campaign(tmp_path / "slot1.json", state)
    loaded = load_campaign(tmp_path / "slot1.json", catalog)
    assert loaded.to_dict() == state.to_dict()


def test_battle_quicksave_restores_everything(catalog, registry, tmp_path):
    state = fresh(catalog)
    defn = load_battle_definition(DATA, state.battle_id)
    battle = setup_battle(defn, state, catalog, registry, random.Random(5))
    ts = battle.start()
    while not battle.is_player_turn:   # deixa a IA jogar ate o turno de um aliado
        battle.execute_ai_action(battle.plan_ai_turn())
        ts = battle.end_turn()
    path = tmp_path / "quick.json"
    save_battle(path, state, battle)

    state2, defn2, battle2 = load_battle(path, partial(load_battle_definition, DATA), catalog, registry)
    assert defn2.id == defn.id
    assert battle2.current.name == ts.unit.name and battle2.round == battle.round
    assert [(u.name, u.pos, u.character.hp) for u in battle2.units] == \
           [(u.name, u.pos, u.character.hp) for u in battle.units]
    assert [u.name for u in battle2.upcoming(99)] == [u.name for u in battle.upcoming(99)]
    party_units = [u for u in battle2.units if u.team == "ally"]
    assert all(any(u.character is c for c in state2.party) for u in party_units)
    # o sorteio continua identico apos carregar
    assert battle2.rng.random() == battle.rng.random()


def test_cannot_quicksave_on_enemy_turn(catalog, registry, tmp_path):
    a = BattleUnit(create_character(catalog, "A", "mage", 1, random.Random(1)), (0, 0), "ally")
    e = BattleUnit(create_character(catalog, "E", "archer", 20, random.Random(1)), (5, 0), "enemy")
    from core.turns import Battle
    battle = Battle(BattleMap([["plain"] * 6], registry), [a, e], catalog, random.Random(1))
    battle.start()
    if battle.is_player_turn:
        battle.end_turn()
    with pytest.raises(ValueError):
        save_battle(tmp_path / "q.json", CampaignState("battle_01", [a.character]), battle)


# ---------- recompensas, drops e cidade ----------
def test_loot_collected_on_kill_and_rewarded(catalog, registry):
    state = fresh(catalog)
    assert state.inventory.gold == 200
    d1 = load_battle_definition(DATA, state.battle_id)
    b1 = setup_battle(d1, state, catalog, registry, random.Random(1))
    enemies = [u for u in b1.units if u.team == "enemy"]
    assert all(u in b1.drops for u in enemies)
    for u in enemies:            # forca o drop de 100%
        b1.drops[u] = {"gold": 10, "drops": [{"material": "iron_ore", "chance": 100}]}
    b1.start()
    for u in enemies:
        u.character.hp = 0
    b1._harvest()
    assert b1.loot_gold == 10 * len(enemies) and len(b1.loot) == len(enemies)
    assert b1.last_loot[0] == "Minerio de Ferro"
    lines = complete_battle(state, d1, b1)
    assert state.inventory.gold == 200 + d1.reward_gold + 10 * len(enemies)
    assert state.inventory.materials == {"iron_ore": len(enemies)}
    assert lines[0] == f"+{d1.reward_gold + 10 * len(enemies)} ouro"


def test_battle_save_keeps_drops_and_loot(catalog, registry, tmp_path):
    state = fresh(catalog)
    defn = load_battle_definition(DATA, state.battle_id)
    battle = setup_battle(defn, state, catalog, registry, random.Random(3))
    battle.start()
    battle.loot_gold, battle.loot = 77, [{"kind": "material", "id": "mithril"}]
    while not battle.is_player_turn:
        battle.end_turn()
    save_battle(tmp_path / "q.json", state, battle)
    _, _, back = load_battle(tmp_path / "q.json", partial(load_battle_definition, DATA), catalog, registry)
    assert back.loot_gold == 77 and back.loot == battle.loot
    assert len(back.drops) == len(battle.drops)


def test_town_definition_and_inventory_in_save(catalog, registry, tmp_path):
    d2 = load_battle_definition(DATA, "battle_02")
    assert d2.town["name"] == "Cidade de Varen" and "long_sword" in d2.town["weapons"]
    for wid in d2.town["weapons"]:
        catalog.get_weapon(wid)
    for iid in d2.town["items"]:
        assert iid in catalog.accessories or iid in catalog.consumables
    state = fresh(catalog)
    state.inventory.gold = 999
    state.inventory.materials["steel_bar"] = 2
    save_campaign(tmp_path / "s.json", state)
    back = load_campaign(tmp_path / "s.json", catalog)
    assert back.inventory == state.inventory


def test_new_game_plus_scales_enemies_to_party():
    import random as _r
    from core.characters.progression import level_up as _lu
    from core.events import load_battle_definition, new_campaign, setup_battle
    from core.events.ngplus import effective_level, party_power, start_new_game_plus
    from core.terrain import TerrainRegistry as _TR
    root = Path(__file__).resolve().parent.parent / "data"
    cat, reg = GameCatalog.from_dir(root), _TR.from_json(root / "terrains.json")
    state = new_campaign(root, cat, _r.Random(1))
    defn = load_battle_definition(root, state.battle_id)
    state.set_party(state.suggested_party(len(defn.start_positions)))
    for ch in state.everyone:
        while ch.level < 25:
            _lu(ch, _r.Random(2))
    base = setup_battle(defn, state, cat, reg, _r.Random(3))
    weak = max(u.character.level for u in base.units if u.team == "enemy")
    state.battle_id, state.completed = None, ["x"]
    gold = state.inventory.gold
    start_new_game_plus(state, defn.id)
    assert state.cycle == 1 and state.battle_id == defn.id and state.completed == [] and state.inventory.gold == gold
    ng = setup_battle(defn, state, cat, reg, _r.Random(3))
    strong = min(u.character.level for u in ng.units if u.team == "enemy")
    assert strong > weak and strong >= party_power(state.party) - 2
    assert effective_level(state.party[0]) == state.party[0].level
