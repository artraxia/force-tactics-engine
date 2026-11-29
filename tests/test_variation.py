from tests import content
import random
from pathlib import Path

import pytest

from core.characters import GameCatalog
from core.events import load_battle_definition, new_campaign, prepare_enemies, setup_battle, complete_battle
from core.events.save import load_campaign, save_campaign
from core.events.variation import area_templates, load_rules, power, raw_battle, roll_enemies, threat_window
from core.terrain import TerrainRegistry

DATA = Path(__file__).resolve().parent.parent / "data"
CAT = GameCatalog.from_dir(DATA)
REG = TerrainRegistry.from_json(DATA / "terrains.json")
RULES = load_rules(DATA)
ROLE = {c: r for r, cs in RULES["roles"].items() for c in cs}
SPECIAL = {"Sentinela", "Guarda", "Kobold Veterano", "Curandeiro", "Chefe Bandido", "Tenente Orc", "Guarda Orc", "Bruxa Gralha", "Vorthak", "Azir", "Neferkhet", "Ignar", "Pyraxis",
           "Rainha Aranha", "Rei Goblin", "Grash", "Malvorn"}
BATTLES = content.BATTLES


@pytest.mark.parametrize("bid", BATTLES)
def test_rolls_respect_roles_area_budget_and_bosses(bid):
    raw = raw_battle(DATA, bid)
    area = area_templates(DATA, bid, RULES["chapter_size"])
    base = sum(power(CAT, e) for e in raw["enemies"])
    boss = (raw.get("objective") or {}).get("boss")
    for seed in range(40):
        out = roll_enemies(raw, DATA, CAT, random.Random(seed), RULES)
        assert len(out) == len(raw["enemies"])
        lo, hi = threat_window(RULES["budget_pct"] / 100)
        total = sum(power(CAT, n, o["level"]) for n, o in zip(out, raw["enemies"]))
        assert base - 1e-6 <= total <= hi * base + 1e-6 or out == raw["enemies"]
        for old, new in zip(raw["enemies"], out):
            assert new["pos"] == old["pos"] and new.get("ai") == old.get("ai")
            if (boss and old["name"] == boss) or old["name"] in SPECIAL:
                assert new == old                                   # chefe e especiais nunca mudam
            assert new["name"] not in SPECIAL or new == old
            if new["class"] != old["class"]:
                assert ROLE[new["class"]] == ROLE[old["class"]]     # mesmo papel
                assert new["class"] in area                         # ja apareceu no capitulo
            assert abs(new["level"] - old["level"]) <= (2 if new["class"] != old["class"] else RULES["level_delta"])
            p0 = power(CAT, old)
            assert lo * p0 - 1e-6 <= power(CAT, new, old["level"]) <= hi * p0 + 1e-6


def test_spider_never_before_its_debut():
    content.need("battle_11")
    for seed in range(60):
        out = roll_enemies(raw_battle(DATA, "battle_11"), DATA, CAT, random.Random(seed), RULES)
        assert all(e["class"] != "giant_spider" for e in out)
        out = roll_enemies(raw_battle(DATA, "battle_05"), DATA, CAT, random.Random(seed), RULES)
        assert all(e["class"] not in ("bear", "elf_archer", "giant_spider", "treant") for e in out)


def test_roll_is_kept_in_save_until_victory(tmp_path):
    state = new_campaign(DATA, CAT, random.Random(1))
    defn = load_battle_definition(DATA, state.battle_id)
    state.set_party(state.suggested_party(len(defn.start_positions)))
    assert prepare_enemies(state, defn, DATA, CAT, random.Random(3), enabled=True)
    rolled = state.enemy_rolls[defn.id]
    save_campaign(tmp_path / "s.json", state)
    back = load_campaign(tmp_path / "s.json", CAT)                 # "tentar de novo" recarrega o save
    prepare_enemies(back, defn, DATA, CAT, random.Random(99), enabled=True)
    assert back.enemy_rolls[defn.id] == rolled                       # mesma fase, sem novo sorteio
    battle = setup_battle(defn, back, CAT, REG, random.Random(1))
    enemies = [u for u in battle.units if u.team == "enemy"]
    assert [(u.name, u.character.level, u.pos) for u in enemies] == \
           [(e["name"], e["level"], tuple(e["pos"])) for e in rolled]
    complete_battle(back, defn, battle)
    assert defn.id not in back.enemy_rolls


def test_disabled_uses_original_enemies():
    state = new_campaign(DATA, CAT, random.Random(1))
    defn = load_battle_definition(DATA, state.battle_id)
    prepare_enemies(state, defn, DATA, CAT, random.Random(3), enabled=True)
    assert not prepare_enemies(state, defn, DATA, CAT, random.Random(3), enabled=False)
    assert defn.id not in state.enemy_rolls


def test_heroes_never_vary():
    """Todo Novo jogo cria os herois com os mesmos status; a variacao mexe so nos inimigos."""
    a = new_campaign(DATA, CAT, random.Random(1))
    b = new_campaign(DATA, CAT, random.Random(2))
    assert [c.to_dict() for c in a.everyone] == [c.to_dict() for c in b.everyone]
    defn = load_battle_definition(DATA, a.battle_id)
    a.set_party(a.suggested_party(len(defn.start_positions)))
    before = [c.to_dict() for c in a.everyone]
    prepare_enemies(a, defn, DATA, CAT, random.Random(5), enabled=True)
    setup_battle(defn, a, CAT, REG, random.Random(7))
    assert [c.to_dict() for c in a.everyone] == before


def test_renamed_hero_is_migrated_not_duplicated():
    from core.events import add_new_heroes, rename_heroes
    state = new_campaign(DATA, CAT, random.Random(1))
    tof = next(c for c in state.everyone if c.name == "Claudius")
    tof.name = "Bruna"                                  # save antigo
    state.leader = "Bruna"
    assert rename_heroes(state, DATA) == [("Bruna", "Claudius")]
    assert add_new_heroes(state, DATA, CAT) == []      # nao cria um cavaleiro duplicado
    assert state.leader == "Claudius" and sum(c.name == "Claudius" for c in state.everyone) == 1
