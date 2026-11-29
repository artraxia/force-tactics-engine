import random
from pathlib import Path

import pygame
import pytest

from core.characters import GameCatalog, create_character
from core.combat import AttackOutcome, BattleUnit, Strike
from core.terrain import BattleMap, TerrainRegistry
from presentation import battle_cutscene
from presentation.sfx import SFX, WEAPON_SWING, is_block, swing_for

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def catalog():
    return GameCatalog.from_dir(DATA)


def unit(catalog, cls, team="ally", pos=(0, 0)):
    return BattleUnit(create_character(catalog, cls, cls, 3, random.Random(1)), pos, team)


def test_all_effect_files_exist():
    names = {p.stem.rsplit("_", 1)[0] for p in (ROOT / "assets/sfx").glob("*.ogg")}
    needed = {"swing_blade", "swing_heavy", "swing_pierce", "swing_bow", "swing_staff", "swing_claw", "hit", "crit",
              "miss", "block", "kill", "alert", "hesitate", "cast", "fire", "ice", "bolt", "drain", "heal",
              "level_up", "cursor", "confirm", "cancel", "coin", "step"}
    assert needed <= names


def test_swing_by_weapon(catalog):
    w = unit(catalog, "warrior")
    assert swing_for(w) == "swing_blade"                 # sem arma equipada: arma tipica da classe
    w.character.weapon = catalog.get_weapon("bronze_axe") if "bronze_axe" in catalog.weapons else w.character.weapon
    if w.character.weapon:
        assert swing_for(w) == WEAPON_SWING[w.character.weapon.type]
    assert swing_for(unit(catalog, "knight")) == "swing_pierce"
    assert swing_for(unit(catalog, "archer")) == "swing_bow"
    assert swing_for(unit(catalog, "dire_wolf", "enemy")) == "swing_claw"
    assert swing_for(unit(catalog, "orc", "enemy")) == "swing_heavy"


def test_block_rule():
    assert is_block(0, 30) and is_block(3, 30) and not is_block(4, 30)
    assert is_block(1, 5)          # minimo de 1


def test_cutscene_schedules_sounds_in_order(catalog, monkeypatch):
    pygame.font.init()
    played = []
    monkeypatch.setattr(SFX, "play", lambda name: played.append(name))
    reg = TerrainRegistry.from_json(DATA / "terrains.json")
    a, d = unit(catalog, "warrior", "ally", (1, 0)), unit(catalog, "goblin", "enemy", (0, 0))
    big = d.character.stats.max_hp
    strikes = [Strike(a, d, True, False, big // 2, big - big // 2, False),
               Strike(d, a, False, False, 0, a.character.hp, False, is_counter=True),
               Strike(a, d, True, True, big, 0, True, is_double=True)]
    cs = battle_cutscene.BattleCutscene.from_attack((640, 604), None, None, BattleMap([["plain"] * 2], reg),
                                                    AttackOutcome(strikes=strikes), a, d)
    while not cs.done:
        cs.update(1 / 60)
    sa, sd = swing_for(a), swing_for(d)
    assert played == [sa, "hit", "alert", sd, "miss", "alert", sa, "crit", "kill"]
