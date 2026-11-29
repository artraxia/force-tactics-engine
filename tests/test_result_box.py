"""Resultado na tela lateral: derrota, ouro/itens, XP e nivel ficam na cena ate o jogador confirmar; golpe comum
mostra o XP e fecha sozinho."""
import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

from tests import content

ROOT = Path(__file__).resolve().parent.parent


def _scene():
    from core.characters import GameCatalog
    from core.events import load_battle_definition, new_campaign, setup_battle
    from core.terrain import TerrainRegistry
    from presentation.battle_scene import BattleScene, Settings
    from presentation.sprites import SpriteBank
    from presentation.sfx import SFX
    pygame.init()
    pygame.display.set_mode((1, 1))
    SFX.play = lambda name: None
    data = ROOT / "data"
    catalog = GameCatalog.from_dir(data)
    state = new_campaign(data, catalog, random.Random(1))
    state.set_party([c.name for c in state.everyone[:6]])
    defn = load_battle_definition(data, content.BATTLES[0])
    battle = setup_battle(defn, state, catalog, TerrainRegistry.from_json(data / "terrains.json"), random.Random(2))
    settings = Settings()
    settings.animations = True
    return BattleScene(battle, defn, SpriteBank(ROOT / "assets/sprites"), settings), battle


def _attack(scene, battle, kill: bool):
    from presentation.battle_cutscene import BattleCutscene
    ally = next(u for u in battle.units if u.team == "ally" and u.character.weapon)
    foe = next(u for u in battle.units if u.team == "enemy")
    foe.pos = (ally.pos[0] + 1, ally.pos[1])
    battle.current = ally
    for _ in range(50):
        if kill:
            foe.character.hp = 1
        else:
            foe.character.hp = foe.character.stats.max_hp
        out = battle.attack(foe)
        if not out.hesitated and out.strikes[0].hit and (foe.is_alive != kill):
            break
    finished = []
    scene._show_attack(ally, out, foe)
    scene._play(BattleCutscene.from_attack(scene._screen_size(), scene.hud, scene.sprites, scene.map, out, ally, foe),
                lambda: finished.append(True))
    return finished


def _press(scene, key=pygame.K_z):
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="z"))


def test_kill_waits_for_confirmation_with_gold_and_xp():
    scene, battle = _scene()
    finished = _attack(scene, battle, kill=True)
    assert scene.result_box is not None and scene.result_box.hold
    texts = [t for t, _ in scene.result_box.lines]
    assert any("derrotad" in t for t in texts) and any("XP" in t for t in texts)
    screen = pygame.Surface(scene._screen_size())
    for _ in range(600):                       # 10 s: a cena para no resultado e espera
        scene.update(1 / 60)
        scene.draw(screen)
    assert scene.result_shown and not finished
    for _ in range(10):
        if finished:
            break
        _press(scene)
        scene.update(1 / 60)
    assert finished and scene.cutscene is None
    assert not any("XP" in l for l in scene.log_lines)      # o registro do mapa nao repete o resultado


def test_skip_jumps_to_result_then_closes():
    scene, battle = _scene()
    finished = _attack(scene, battle, kill=True)
    _press(scene)                                # pula a animacao: vai direto ao resultado
    scene.update(1 / 60)
    assert scene.result_shown and not finished
    for _ in range(10):
        if finished:
            break
        _press(scene)
        scene.update(1 / 60)
    assert finished


def test_plain_hit_shows_xp_and_closes_alone():
    scene, battle = _scene()
    finished = _attack(scene, battle, kill=False)
    assert scene.result_box is not None and not scene.result_box.hold
    for _ in range(60 * 12):
        scene.update(1 / 60)
        if finished:
            break
    assert finished


def test_spell_menu_groups_levels_and_left_right_picks_level():
    scene, battle = _scene()
    caster = next(u for u in battle.units if u.team == "ally" and u.character.char_class.spells)
    battle.current = caster
    caster.character.level = 20
    opts = scene.castable(caster)
    assert len({sid for sid, _ in opts}) == len(opts)                # uma linha por magia
    sid, mx = max(opts, key=lambda o: o[1])
    scene.spell_options = opts
    scene.spell_levels = {s: 1 for s, _ in opts}
    scene.menu_index = opts.index((sid, mx))
    for _ in range(mx):                                              # Dir percorre os niveis e volta ao 1
        scene._key_spell_menu(pygame.K_RIGHT)
    assert scene.spell_levels[sid] == 1
    if mx > 1:
        scene._key_spell_menu(pygame.K_LEFT)
        assert scene.spell_levels[sid] == mx
