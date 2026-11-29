"""Fundos ilustrados das cenas de batalha (assets/backdrops/<id>.png, 16:9).

O fundo de cada lado vem do capitulo da batalha + terreno da unidade (TABLE); lutas de chefe usam a arena
inteira (BOSS). Sem a imagem, quem chama cai no desenho por codigo (ceu em degrade + chao do terreno).
A BattleScene informa a batalha atual com set_battle(defn.id).
"""
from __future__ import annotations

from pathlib import Path

import pygame

DIR = Path(__file__).resolve().parent.parent / "assets" / "backdrops"
BOSS = {"battle_10": "boss_orc", "battle_20": "boss_forest", "battle_30": "boss_swamp",
        "battle_40": "boss_pharaoh", "battle_50": "boss_dragon"}
# capitulo -> {terreno: fundo}; "*" = padrao do capitulo
TABLE = {
    1: {"*": "c1_plain", "forest": "c1_forest", "forest_floor": "c1_forest", "dense_forest": "c1_forest",
        "mountain": "c1_hills", "shallow_water": "c1_river", "deep_water": "c1_river", "road": "c1_village",
        "village": "c1_village", "ruins": "c1_village"},
    2: {"*": "c2_forest_floor", "forest": "c2_dense", "dense_forest": "c2_dense", "ruins": "c2_ruins",
        "village": "c2_ruins", "shallow_water": "c2_lake", "deep_water": "c2_lake", "mountain": "c2_ruins"},
    3: {"*": "c3_mud", "swamp_water": "c3_swamp_water", "shallow_water": "c3_swamp_water",
        "deep_water": "c3_swamp_water", "bog": "c3_swamp_water", "dead_forest": "c3_dead_forest",
        "forest": "c3_dead_forest", "ruins": "c3_graveyard", "village": "c3_graveyard"},
    4: {"*": "c4_sand", "dune": "c4_dunes", "mountain": "c4_dunes", "palm_grove": "c4_oasis",
        "shallow_water": "c4_oasis", "deep_water": "c4_oasis", "forest": "c4_oasis", "ruins": "c4_ruins",
        "village": "c4_ruins"},
    5: {"*": "c5_rock", "ash": "c5_ash", "scorched_forest": "c5_ash", "forest": "c5_ash", "lava": "c5_lava",
        "shallow_water": "c5_lava", "deep_water": "c5_lava", "ruins": "c5_forge", "village": "c5_forge"},
}
_battle: str | None = None
_cache: dict = {}


def set_battle(battle_id: str | None) -> None:
    global _battle
    _battle = battle_id


def chapter(battle_id: str | None) -> int:
    try:
        return min(5, max(1, (int(str(battle_id).split("_")[-1]) - 1) // 10 + 1))
    except ValueError:
        return 1


def backdrop_id(terrain: str, battle_id: str | None = None) -> str:
    bid = battle_id if battle_id is not None else _battle
    if bid in BOSS and (DIR / f"{BOSS[bid]}.png").exists():     # arena do chefe (enquanto nao existe: capitulo)
        return BOSS[bid]
    t = TABLE[chapter(bid)]
    return t.get(terrain, t["*"])


def image(terrain: str, size: tuple[int, int]) -> pygame.Surface | None:
    """Fundo do terreno ampliado para cobrir a tela (corta as laterais), ou None sem a imagem."""
    bid = backdrop_id(terrain)
    key = (bid, size)
    if key not in _cache:
        path = DIR / f"{bid}.png"
        if not path.exists():
            _cache[key] = None
        else:
            raw = pygame.image.load(str(path)).convert()
            w, h = size
            sw = max(w, round(h * raw.get_width() / raw.get_height()))
            sh = round(sw * raw.get_height() / raw.get_width())
            big = pygame.transform.smoothscale(raw, (sw, sh))
            surf = pygame.Surface(size).convert()
            surf.blit(big, ((w - sw) // 2, h - sh))          # ancorado embaixo (o chao fica no lugar)
            _cache[key] = surf
    return _cache[key]


def draw_split(screen: pygame.Surface, left_terrain: str, right_terrain: str, blend: int = 120) -> bool:
    """Metade esquerda com o fundo do lado esquerdo e a direita com o do lado direito, com transicao suave
    no meio. False quando faltar alguma imagem (quem chama desenha o fundo por codigo)."""
    w, h = screen.get_size()
    a, b = image(left_terrain, (w, h)), image(right_terrain, (w, h))
    if a is None or b is None:
        return False
    screen.blit(a, (0, 0))
    if b is a:
        return True
    half = w // 2
    screen.blit(b, (half + blend // 2, 0), pygame.Rect(half + blend // 2, 0, w - half, h))
    band = b.subsurface(pygame.Rect(half - blend // 2, 0, blend, h)).copy().convert_alpha()
    ramp = pygame.Surface((blend, 1), pygame.SRCALPHA)
    for x in range(blend):
        ramp.set_at((x, 0), (255, 255, 255, int(255 * x / (blend - 1))))
    band.blit(pygame.transform.scale(ramp, (blend, h)), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    screen.blit(band, (half - blend // 2, 0))
    return True


def _tiled(img: pygame.Surface, screen: pygame.Surface, offset: float) -> None:
    """Repete o fundo na horizontal alternando com a copia espelhada (emenda sem corte)."""
    w = img.get_width()
    flip = _cache.setdefault(("flip", id(img)), pygame.transform.flip(img, True, False))
    start = int(offset // w)
    x = -(offset % w)
    i = start
    while x < screen.get_width():
        screen.blit(img if i % 2 == 0 else flip, (x, 0))
        x += w; i += 1


def draw_scroll(screen: pygame.Surface, left_terrain: str, right_terrain: str, cam: float, mix) -> bool:
    """Fundo que rola com a camera (ataque a distancia). mix(x_tela) -> 0..1 = quanto do fundo da direita."""
    w, h = screen.get_size()
    a, b = image(left_terrain, (w, h)), image(right_terrain, (w, h))
    if a is None or b is None:
        return False
    _tiled(a, screen, cam)
    if b is not a:
        layer = pygame.Surface((w, h), pygame.SRCALPHA)
        _tiled(b, layer, cam)
        ramp = pygame.Surface((w // 8 + 1, 1), pygame.SRCALPHA)
        for i in range(ramp.get_width()):
            ramp.set_at((i, 0), (255, 255, 255, int(255 * max(0.0, min(1.0, mix(i * 8))))))
        layer.blit(pygame.transform.scale(ramp, (w, h)), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        screen.blit(layer, (0, 0))
    return True
