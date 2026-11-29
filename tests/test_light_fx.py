"""Efeitos de luz: desenho do mapa-mundi em camadas e o shader (so quando ha OpenGL disponivel)."""
import os
import random
from pathlib import Path

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

from tests import content
ROOT = Path(__file__).resolve().parent.parent


def _world_scene():
    from core.characters import GameCatalog
    from core.events import WorldMap, new_campaign
    from core.terrain import TerrainRegistry, load_battle_map
    from presentation.sprites import SpriteBank
    from presentation.world_scene import WorldMapScene
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    data = ROOT / "data"
    catalog = GameCatalog.from_dir(data)
    state = new_campaign(data, catalog, random.Random(1))
    state.set_party([c.name for c in state.everyone[:4]])
    world = WorldMap.load(data / f"world/{content.CHAPTERS[-1]}.json", ROOT)
    state.battle_id = world.stops[-1].battle_id
    terrain = load_battle_map(world.map_path, TerrainRegistry.from_json(data / "terrains.json"))
    return WorldMapScene(world, state, SpriteBank(ROOT / "assets/sprites"), (640, 604), {}, {}, terrain,
                         encounters=False)


def test_layers_compose_to_the_same_frame():
    """draw() = draw_world() + draw_ui(): com os efeitos desligados nada muda na tela."""
    import numpy as np
    scene = _world_scene()
    whole = pygame.Surface((640, 604))
    scene.draw(whole)
    world, ui = pygame.Surface((640, 604)), pygame.Surface((640, 604), pygame.SRCALPHA)
    scene.draw_world(world)
    ui.fill((0, 0, 0, 0))
    scene.draw_ui(ui)
    world.blit(ui, (0, 0))                          # mistura normal, como o OpenGL combina
    diff = np.abs(pygame.surfarray.array3d(whole).astype(int) - pygame.surfarray.array3d(world).astype(int)).max(2)
    # so bordas suavizadas de texto sobre faixas semitransparentes mudam um pouco (matematica de alfa do pygame)
    assert (diff > 6).mean() < 0.01 and diff.mean() < 0.5


def test_world_shader_renders_offscreen():
    moderngl = pytest.importorskip("moderngl")
    try:
        ctx = moderngl.create_standalone_context(require=330)
    except Exception as exc:                       # CI sem placa de video
        pytest.skip(f"sem OpenGL: {exc}")
    from presentation.gl_display import GLPresenter
    scene = _world_scene()
    fbo = ctx.simple_framebuffer((960, 906), components=3)
    presenter = GLPresenter(ctx, target=fbo)
    frame = pygame.Surface((640, 604))
    scene.draw_world(frame)
    overlay = pygame.Surface((960, 906), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 0))
    world = {"frame": frame, "key": "c5", "terrain": scene.terrain, "region": (1.0, 480 / 604),
             "view": (0, 0, 960, 906), "torch": (0.5, 0.5), "dusk": 0.7,
             "lights": [((0.2, 0.3), (1.0, 0.6, 0.3), 0.17, 0.0), ((0.6, 0.6), (0.5, 0.8, 1.0), 0.22, 0.7)]}
    presenter.present((960, 906), overlay, world, 0.016)
    import numpy as np
    img = np.frombuffer(fbo.read(components=3), dtype="u1")
    assert img.max() > 40                           # desenhou algo (nao ficou preto)
    ctx.release()


def test_battle_layers_compose_to_the_same_frame():
    """Batalha: chao (draw_world) + resto (draw_ui) = o mesmo quadro de sempre."""
    import numpy as np
    from core.characters import GameCatalog
    from core.events import load_battle_definition, new_campaign, setup_battle
    from core.terrain import TerrainRegistry
    from presentation.battle_scene import BattleScene, Settings
    from presentation.sprites import SpriteBank
    _world_scene()                                   # inicia o pygame com uma janela minima
    data = ROOT / "data"
    catalog = GameCatalog.from_dir(data)
    state = new_campaign(data, catalog, random.Random(2))
    state.set_party([c.name for c in state.everyone[:6]])
    defn = load_battle_definition(data, content.battle("battle_43", "battle_06"))    # rio de lava (demo: travessia)
    battle = setup_battle(defn, state, catalog, TerrainRegistry.from_json(data / "terrains.json"), random.Random(2))
    scene = BattleScene(battle, defn, SpriteBank(ROOT / "assets/sprites"), Settings())
    assert scene.fx_ready
    whole = pygame.Surface((640, 604))
    scene.draw(whole)
    ground, ui = pygame.Surface((640, 604)), pygame.Surface((640, 604), pygame.SRCALPHA)
    scene.draw_world(ground)
    ui.fill((0, 0, 0, 0))
    scene.draw_ui(ui)
    ground.blit(ui, (0, 0))
    diff = np.abs(pygame.surfarray.array3d(whole).astype(int) - pygame.surfarray.array3d(ground).astype(int)).max(2)
    assert (diff > 6).mean() < 0.01 and diff.mean() < 0.5



def test_move_overlay_is_blended_not_added():
    """O alcance de movimento na camada de cima deve misturar com o chao (o OpenGL soma se o alfa for tratado
    como pre-multiplicado: o azul saturava e o pulso sumia)."""
    import numpy as np
    from presentation.battle_scene import BattleScene
    ground = pygame.Surface((32, 32))
    ground.fill((66, 107, 38))
    for alpha in BattleScene.MOVE_FILL:
        layer = pygame.Surface((32, 32), pygame.SRCALPHA)
        layer.fill((0, 0, 0, 0))
        tint = pygame.Surface((32, 32), pygame.SRCALPHA)
        tint.fill((70, 140, 255, alpha))
        layer.blit(tint, (0, 0))
        r, g, b, a = layer.get_at((10, 10))
        assert (r, g, b) == (70, 140, 255) and a == alpha       # camada guarda cor "reta" + alfa
        out = np.array([66, 107, 38]) * (1 - a / 255) + np.array([r, g, b]) * a / 255   # como o OpenGL mistura
        assert out[2] < 150                                      # azul visivel, mas longe de saturar
