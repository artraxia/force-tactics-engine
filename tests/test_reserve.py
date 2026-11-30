"""Reserva evolui: 50% da media de XP dos escalados + piso de 2 niveis abaixo do escalado mais fraco."""
import random
from pathlib import Path
from types import SimpleNamespace

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit
from core.combat.experience import effective_level
from core.events.reserve import FLOOR_GAP, train_reserve

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)


def ch(name, cls, level):
    return create_character(CAT, name, cls, level, random.Random(1))


def battle(fielded, start):
    return SimpleNamespace(units=[BattleUnit(c, (0, 0), "ally") for c in fielded], xp_start=start)


def test_bench_gets_half_of_average_xp():
    a, b, r = ch("A", "warrior", 10), ch("B", "mage", 10), ch("R", "archer", 9)
    start = {"A": (10, 0), "B": (10, 0)}
    a.xp, b.xp = 60, 20                        # ganharam 60 e 20: media 40 -> reserva +20
    train_reserve([a, b, r], battle([a, b], start), random.Random(1))
    assert r.level == 9 and r.xp == 20


def test_floor_lifts_far_behind_bench_but_stops_at_promotion_level():
    a, b = ch("A", "warrior", 15), ch("B", "mage", 12)
    low, cap = ch("Low", "archer", 3), ch("Cap", "knight", 19)
    start = {"A": (15, 0), "B": (12, 0)}
    gained = train_reserve([a, b, low, cap], battle([a, b], start), random.Random(2))
    assert effective_level(low) == 12 - FLOOR_GAP and gained["Low"] == 12 - FLOOR_GAP - 3
    promoted = ch("P", "warrior", 18)
    a2 = ch("A2", "warrior", 30)
    train_reserve([a2, promoted], battle([a2], {"A2": (30, 0)}), random.Random(3))
    assert promoted.level == promoted.char_class.promotion_level       # sem promover, para no Nv de promocao


def test_battle_records_start_and_survives_quicksave():
    from core.terrain import BattleMap, TerrainRegistry
    from core.turns.battle import Battle
    reg = TerrainRegistry.from_json(DATA / "terrains.json")
    a = ch("A", "warrior", 5)
    foe = BattleUnit(ch("G", "goblin", 1), (1, 0), "enemy")
    b = Battle(BattleMap([["plain"] * 3], reg), [BattleUnit(a, (0, 0), "ally"), foe], CAT, random.Random(1))
    assert b.xp_start == {"A": (5, a.xp)}
    state = b.turn_state()
    b.xp_start = {}
    b.restore_turn_state(state)
    assert b.xp_start == {"A": (5, a.xp)}
