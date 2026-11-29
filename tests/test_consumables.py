import random
from pathlib import Path

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit
from core.combat import buffs
from core.combat.affinity import hazard_damage
from core.combat.resolver import resolve_item
from core.terrain import BattleMap, TerrainRegistry
from core.turns.battle import Battle

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)
REG = TerrainRegistry.from_json(DATA / "terrains.json")


def unit(cls="warrior", pos=(0, 0), team="ally", items=()):
    return BattleUnit(create_character(CAT, cls, cls, 10, random.Random(1), items=list(items)), pos, team)


def use(u, item, target=None):
    u.character.items.append(item)
    return resolve_item(u, len(u.character.items) - 1, target or u, CAT, random.Random(1))


def test_full_restore_and_elixir():
    m = unit("mage")
    m.character.hp, m.character.mp = 1, 0
    use(m, "grand_elixir")
    assert m.character.hp == m.character.stats.max_hp and m.character.mp == m.character.stats.max_mp


def test_status_potions_last_three_turns():
    u = unit()
    use(u, "hero_tonic")
    assert all(buffs.buff_pct(u, s) == 15 for s in ("attack", "defense", "agility"))
    for _ in range(3):
        buffs.tick(u)
    assert buffs.buff_pct(u, "attack") == 15
    buffs.tick(u)
    assert buffs.buff_pct(u, "attack") == 0


def test_antidote_and_holy_water():
    u = unit()
    buffs.add_buff(u, "poison", 3, 1)
    use(u, "antidote")
    assert buffs.buff_pct(u, "poison") == 0 and buffs.buff_pct(u, "immune")
    lava = BattleMap([["lava"] * 3], REG)
    u.pos = (0, 0)
    assert hazard_damage(u, lava) > 0
    use(u, "holy_water")
    assert hazard_damage(u, lava) == 0


def test_phoenix_feather_revives_adjacent_body():
    m = BattleMap([["plain"] * 4 for _ in range(4)], REG)
    a, b = unit(pos=(0, 0), items=["phoenix_feather"]), unit(pos=(1, 0))
    foe = unit("goblin", (3, 3), "enemy")
    battle = Battle(m, [a, b, foe], CAT, random.Random(1))
    battle.current = a
    b.character.hp = 0
    battle._track_fallen()
    assert battle.item_bodies(a) == [b]
    out = battle.use_item(0, b)
    assert out.kind == "revive" and b.is_alive and b.character.hp == round(b.character.stats.max_hp * 0.5)
    assert "phoenix_feather" not in a.character.items
