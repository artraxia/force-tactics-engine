import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
import pytest

from core.characters import GameCatalog, create_character
from core.combat import AttackOutcome, BattleUnit, Strike
from core.terrain import BattleMap, TerrainRegistry
from presentation import battle_cutscene, ranged
from presentation.hud import Hud
from presentation.sfx import SFX
from presentation.sprites import SpriteBank

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def catalog():
    return GameCatalog.from_dir(DATA)


def unit(catalog, cls, team="ally", pos=(0, 0)):
    return BattleUnit(create_character(catalog, cls, cls, 3, random.Random(1)), pos, team)


def test_projectile_by_weapon_and_distance(catalog):
    archer, knight, warrior = unit(catalog, "archer"), unit(catalog, "knight"), unit(catalog, "warrior")
    assert ranged.weapon_projectile(archer, (0, 0), (2, 0)) == "arrow"
    assert ranged.weapon_projectile(archer, (0, 0), (1, 1)) == "arrow"      # diagonal colada: ainda atira
    assert ranged.weapon_projectile(warrior, (0, 0), (1, 0)) is None
    spear = next(w for w in catalog.weapons.values() if w.type == "spear")
    lance = next(w for w in catalog.weapons.values() if w.type == "lance")
    knight.character.weapon = spear
    assert ranged.weapon_projectile(knight, (0, 0), (2, 0)) == "javelin"   # lanca leve arremessa
    assert ranged.weapon_projectile(knight, (0, 0), (1, 1)) is None        # diagonal colada: estocada
    knight.character.weapon = lance
    assert ranged.weapon_projectile(knight, (0, 0), (2, 0)) == "javelin"   # lanca pesada tambem arremessa
    assert ranged.weapon_projectile(knight, (0, 0), (1, 0)) is None        # colada: estocada


def test_lance_uses_spear_throw_strip():
    from presentation.sprites import SpriteBank
    bank = SpriteBank(DATA.parent / "assets" / "sprites")
    assert ranged.throw_sprite(bank, "knight") == "knight__spear__base__throw"
    assert ranged.throw_sprite(bank, "knight__lance__heavy__empty") == "knight__spear__heavy__empty__throw"
    assert ranged.throw_sprite(bank, "paladin__lance__light") == "paladin__spear__light__throw"
    assert ranged.throw_sprite(bank, "knight__spear__light") == "knight__spear__light__throw"
    assert ranged.throw_sprite(bank, "warrior") is None


def test_ranged_beat_timing_and_sounds(catalog, monkeypatch):
    pygame.init()
    pygame.display.set_mode((1, 1))
    played = []
    monkeypatch.setattr(SFX, "play", lambda name: played.append(name))
    reg = TerrainRegistry.from_json(DATA / "terrains.json")
    a, d = unit(catalog, "archer", "ally", (3, 0)), unit(catalog, "goblin", "enemy", (0, 0))
    big = d.character.stats.max_hp
    strikes = [Strike(a, d, True, False, big // 2, big - big // 2, False),
               Strike(a, d, False, False, 0, big - big // 2, False, is_double=True)]
    cs = battle_cutscene.BattleCutscene.from_attack((640, 604), Hud((640, 480)), SpriteBank(ROOT / "assets/sprites"),
                                                    BattleMap([["plain"] * 4], reg), AttackOutcome(strikes=strikes), a, d)
    assert all(b.projectile == "arrow" and b.dist == 3 for b in cs.beats)
    assert cs.total == pytest.approx(battle_cutscene.INTRO + 2 * ranged.shot_length(3) + battle_cutscene.OUTRO)
    screen = pygame.Surface((640, 604))
    hp_at_launch = None
    while not cs.done:
        cs.update(1 / 30)
        cs.draw(screen)
        if hp_at_launch is None and cs.t > cs.starts[0] + ranged.LAUNCH:
            hp_at_launch = cs.hp_shown["left"]
    assert hp_at_launch == big                       # o HP so cai quando a flecha chega
    assert played[:2] == ["swing_bow", "hit"] and "miss" in played
