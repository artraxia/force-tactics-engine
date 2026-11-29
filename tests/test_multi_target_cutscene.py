"""Tecnicas e magias que acertam varios alvos: a tela lateral mostra cada alvo, com um corte de velocidade
entre eles, e o HP/derrota de cada um."""
import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
import pytest

from core.characters import GameCatalog, create_character
from core.combat import BattleUnit
from core.combat.resolver import SpellEffect, SpellOutcome
from core.terrain import BattleMap, TerrainRegistry
from presentation import battle_cutscene
from presentation.battle_cutscene import DASH, BattleCutscene
from presentation.hud import Hud
from presentation.sfx import SFX
from presentation.sprites import POSE_DEFEATED, SpriteBank

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def catalog():
    return GameCatalog.from_dir(DATA)


def unit(catalog, cls, team, pos, name=None):
    return BattleUnit(create_character(catalog, name or cls, cls, 5, random.Random(1)), pos, team)


def scene(catalog, monkeypatch, spell_id, style, caster_cls, kill_second=False):
    pygame.init()
    pygame.display.set_mode((1, 1))
    monkeypatch.setattr(SFX, "play", lambda name: None)
    reg = TerrainRegistry.from_json(DATA / "terrains.json")
    caster = unit(catalog, caster_cls, "ally", (2, 1))
    foes = [unit(catalog, "goblin", "enemy", (1, 1), "G1"), unit(catalog, "orc", "enemy", (2, 0), "G2"),
            unit(catalog, "kobold", "enemy", (3, 1), "G3")]
    effects = []
    for n, f in enumerate(foes):
        hp0 = f.character.hp
        dmg = hp0 if (kill_second and n == 1) else 3
        f.character.hp = hp0 - dmg
        effects.append(SpellEffect(f, dmg, f.character.hp, f.character.hp <= 0))
    out = SpellOutcome(spell_name="X", spell_id=spell_id, style=style, spell_level=2, kind="damage", effects=effects)
    cs = BattleCutscene.from_spell((640, 604), Hud((640, 480)), SpriteBank(ROOT / "assets/sprites"),
                                   BattleMap([["plain"] * 4 for _ in range(3)], reg), out, caster)
    return cs, caster, foes


def test_technique_visits_every_target_with_dash(catalog, monkeypatch):
    cs, caster, foes = scene(catalog, monkeypatch, "mawashi_geri", "strike", "monk")
    kinds = [b.kind for b in cs.beats]
    assert kinds == ["hit", "dash", "hit", "dash", "hit"]
    assert [b.target for b in cs.beats if b.kind != "dash"] == foes
    seen, screen = [], pygame.Surface((640, 604))
    while not cs.done:
        cs.update(1 / 30)
        cs.draw(screen)
        u = cs._unit("left")
        if not seen or seen[-1] is not u:
            seen.append(u)
        assert cs._unit("right") is caster
    assert seen == foes                                   # um alvo de cada vez, na ordem
    assert cs.hp_shown["left"] == foes[-1].character.hp   # o painel mostra o HP do alvo atual


def test_area_magic_hits_all_without_recasting(catalog, monkeypatch):
    cs, caster, foes = scene(catalog, monkeypatch, "blaze", "magic", "mage")
    hits = [b for b in cs.beats if b.kind == "spell"]
    assert len(hits) == 3 and all(b.vfx for b in hits)    # o efeito da magia cai em cada alvo
    assert not hits[0].follow and all(b.follow and b.swing is None for b in hits[1:])
    dash = [b for b in cs.beats if b.kind == "dash"]
    assert len(dash) == 2 and all(b.length == DASH for b in dash)


def test_killed_middle_target_falls_and_next_one_stands(catalog, monkeypatch):
    cs, caster, foes = scene(catalog, monkeypatch, "mawashi_geri", "strike", "monk", kill_second=True)
    screen = pygame.Surface((640, 604))
    poses = {}
    while not cs.done:
        cs.update(1 / 30)
        cs.draw(screen)
        cur = cs._current()
        if cur:
            poses.setdefault(cs._unit("left").name, set()).add(cs._pose("left", cur))
    assert POSE_DEFEATED in poses["G2"]
    assert POSE_DEFEATED not in poses["G3"] and POSE_DEFEATED not in poses["G1"]
