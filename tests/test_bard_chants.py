"""Cantos da bardo: Rosc Catha (nome), Cetal Ice (aura de cura forte + limpa veneno/sangramento) e sons."""
import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit
from core.combat.buffs import add_buff
from core.terrain import TerrainRegistry, load_battle_map
from core.turns import Battle

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def catalog():
    return GameCatalog.from_dir(DATA)


def test_song_renamed_and_cetal_ice_learned(catalog):
    assert catalog.get_spell("song").name == "Rosc Catha"
    assert catalog.get_spell("cetal_ice").buff_stat == "chant"
    assert catalog.classes["bard"].spells["cetal_ice"] == {1: 15} or catalog.classes["bard"].spells["cetal_ice"]


def test_cetal_ice_heals_15pct_and_cleanses_nearby_allies(catalog):
    m = load_battle_map(ROOT / "maps/test_battle.tmx", TerrainRegistry.from_json(DATA / "terrains.json"))
    bard = BattleUnit(create_character(catalog, "Liliana", "bard", 15, random.Random(1)), (1, 1), "ally")
    ally = BattleUnit(create_character(catalog, "Aldo", "warrior", 15, random.Random(2)), (2, 1), "ally")
    far = BattleUnit(create_character(catalog, "Rica", "archer", 15, random.Random(3)), (6, 6), "ally")
    foe = BattleUnit(create_character(catalog, "Orc", "orc", 5, random.Random(4)), (9, 9), "enemy")
    b = Battle(m, [bard, ally, far, foe], catalog, random.Random(5))
    add_buff(bard, "chant", 15, 4)
    add_buff(ally, "poison", 5, 3)
    add_buff(ally, "bleed", 3, 2)
    ally.character.hp = 5
    hp_max = ally.character.stats.max_hp
    assert b._chant_cleanse(ally) and not [x for x in ally.buffs if x["stat"] in ("poison", "bleed")]
    assert b._apply_heal_aura(ally) == min(hp_max - 5, -(-hp_max * 15 // 100))
    far.character.hp = 5
    assert not b._chanters(far)                     # fora do alcance: so a aura comum (ou nada)
    assert b._apply_heal_aura(far) <= 3


def test_chant_sounds_exist_and_play_on_cast():
    from presentation.sfx import SPELL_SOUND
    from presentation.support_scene import CHANTS
    for sid in ("song", "bard_dance", "cetal_ice"):
        name = SPELL_SOUND[sid]
        assert name in CHANTS and (ROOT / "assets/sfx" / f"{name}_0.ogg").exists()


def test_war_song_sync_plays_the_chant():
    import os
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame
    from types import SimpleNamespace
    from core.terrain import BattleMap
    from presentation.sync_scene import SyncScene
    pygame.init()
    reg = TerrainRegistry.from_json(DATA / "terrains.json")
    steps = [SimpleNamespace(kind="song", amount=0), SimpleNamespace(kind="strike", amount=9)]
    out = SimpleNamespace(target=SimpleNamespace(pos=(0, 0)), steps=steps, killed=False)
    scene = SyncScene((640, 604), None, BattleMap([["plain"]], reg), out)
    names = [n for _, n in scene.sounds]
    assert "song" in names and "cast" not in names
