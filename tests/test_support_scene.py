"""Tela lateral das magias de suporte: cura, reforco, ressurreicao e Pena da Fenix."""
import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

from tests.test_result_box import _press, _scene  # noqa: E402


def _ally_pair(battle):
    allies = [u for u in battle.units if u.team == "ally"]
    a, b = allies[0], allies[1]
    b.pos = (a.pos[0] + 1, a.pos[1])
    return a, b


def _run(scene, finished, seconds=12):
    screen = pygame.Surface(scene._screen_size())
    for _ in range(int(seconds * 60)):
        scene.update(1 / 60)
        if finished:
            break
        scene.draw(screen)
        if scene.result_shown:
            _press(scene)
    return finished


def test_heal_on_ally_opens_side_screen_and_fills_hp():
    from core.combat.resolver import SpellEffect, SpellOutcome
    scene, battle = _scene()
    caster, ally = _ally_pair(battle)
    ally.character.hp = 11
    out = SpellOutcome(spell_name="Cura", spell_id="heal", spell_level=1, kind="heal",
                       effects=[SpellEffect(ally, 10, 11, False)])
    ally_hp_before = 1
    cs = scene._support_scene(caster, out)
    assert cs is not None and not cs.solo and cs.beats[0].hp_before == ally_hp_before
    finished = []
    scene._show_spell(caster, out)
    scene._play(cs, lambda: finished.append(True))
    assert _run(scene, finished)
    assert cs._hp[ally] == ally.character.hp


def test_self_buff_is_solo_and_revive_starts_fallen():
    from core.combat.resolver import SpellEffect, SpellOutcome
    scene, battle = _scene()
    caster, ally = _ally_pair(battle)
    out = SpellOutcome(spell_name="Foco Total", spell_id="full_focus", spell_level=1, kind="buff",
                       effects=[SpellEffect(caster, 1, caster.character.hp, False)])
    cs = scene._support_scene(caster, out)
    assert cs.solo and cs.beats[0].kind == "buff" and "Foco" in cs.beats[0].label
    from core.combat.resolver import ItemOutcome
    ally.character.hp = 5
    ph = scene._phoenix_scene(caster, ItemOutcome(item_name="Pena da Fenix", kind="revive", target=ally, amount=5))
    assert ph.beats[0].kind == "revive" and ph.beats[0].hp_before == 0
    finished = []
    scene._play(ph, lambda: finished.append(True))
    assert _run(scene, finished)
