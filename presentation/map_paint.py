"""Renderizador "pintado" dos mapas de batalha: deixa o mapa com cara de ilustracao (como os fundos das batalhas).

Usa os mesmos tiles e a mesma grade do .tmx (a jogabilidade nao muda), mas no lugar de colar quadrados de 32 px:
  - chao continuo pintado: manchas grandes de cor, tufos de grama, flores e pedrinhas espalhados;
  - estradas desenhadas como caminhos de terra com bordas irregulares;
  - florestas, montanhas, mato alto e plantacoes como manchas organicas (sem degraus) com contorno e sombra;
  - objetos (arvores, casas, fardos, ruinas, lagos...) recortados do fundo de grama do tile, com sombra projetada;
  - sombra ambiente perto de florestas/rochas, luz vindo do alto-esquerda e vinheta nas bordas.
Liga por prefixo de mapa (ENABLED); os outros mapas continuam com o desenho por tiles.
"""
from __future__ import annotations

import os
import zlib
from pathlib import Path

import numpy as np
import pygame

ENABLED = ("",)          # prefixos dos mapas com o visual novo ("" = todos)

GROUND = {"ground_a", "ground_b", "ground_c", "ground_detail_a", "ground_detail_b"}
ROAD = {"road_h", "road_v", "road_cross", "decor_8", "signpost"}
LINKS_ROAD = ROAD | {"bridge_h", "bridge_v", "house_a", "house_b", "landmark", "decor_7"}
DEEP = {"deep_c", "deep_foam"} | {f"deep_t{m}" for m in range(16)}
WATER = DEEP | {"lake_nw", "lake_n", "lake_ne", "lake_w", "lake_c", "lake_e", "lake_sw", "lake_s", "lake_se",
                "inner_nw", "inner_ne", "inner_sw", "inner_se", "shallow_sandbar"}
F = np.float32


def _theme(ground, dirt, edge, shallow, deep, shore, sprinkle, blobs, flat, bridge=(150, 102, 58), lava=False,
           outline=(24, 52, 30)):
    return dict(ground=np.array(ground, F), dirt=np.array(dirt, F), edge=np.array(edge, F), shallow=np.array(shallow, F),
                deep=np.array(deep, F), shore=np.array(shore, F), sprinkle=sprinkle, blobs=blobs, flat=flat,
                bridge=bridge, lava=lava)


FOREST = {"forest_a", "forest_b", "forest_c"}
ROCK = {"rock_a", "rock_b", "rock_c"}
# por tema: paleta do chao (escuro -> claro, puxada para os fundos de batalha), estrada, agua/lava, margem,
# pontinhos espalhados (flores/cogumelos/brasas), manchas organicas {nome: (tipos, raio, contorno)} e objetos sem sombra
THEMES = {
    "grassland": _theme(
        [(70, 116, 44), (86, 136, 50), (104, 152, 58), (128, 170, 70)], [(196, 168, 112), (214, 188, 132)], (132, 108, 66),
        (84, 172, 222), (40, 98, 178), (226, 204, 140), [(230, 70, 60), (250, 220, 80), (245, 245, 235), (180, 120, 230)],
        {"forest": (FOREST, 9, (24, 52, 30)), "rock": (ROCK, 6, (58, 46, 38)), "tall_grass": ({"decor_5"}, 7, (40, 82, 34)),
         "field": ({"field"}, 5, (120, 88, 40))},
        {"decor_6", "decor_8"}),
    "dense_forest": _theme(
        [(38, 62, 32), (48, 76, 38), (60, 90, 44), (76, 106, 52)], [(128, 98, 64), (146, 114, 76)], (70, 52, 34),
        (56, 124, 150), (24, 62, 98), (96, 80, 54), [(210, 60, 50), (235, 230, 210), (150, 205, 90), (120, 220, 230)],
        {"forest": (FOREST, 9, (10, 24, 14)), "field": ({"field"}, 5, (40, 30, 20))},
        {"decor_3", "decor_6", "decor_8"}),
    "desert": _theme(
        [(204, 166, 106), (216, 182, 120), (228, 198, 138), (240, 214, 158)], [(166, 130, 84), (180, 144, 96)], (124, 92, 58),
        (64, 198, 208), (30, 112, 182), (240, 226, 176), [(170, 140, 96), (244, 236, 214), (150, 118, 78)],
        {"quicksand": ({"decor_4"}, 5, (120, 88, 50)), "mudflat": ({"decor_5"}, 5, (150, 112, 70))},
        {"decor_4", "decor_5", "decor_6", "decor_8"}, bridge=(160, 120, 76)),
    "swamp": _theme(
        [(72, 60, 40), (86, 72, 48), (100, 86, 58), (116, 100, 68)], [(124, 104, 72), (140, 118, 84)], (66, 52, 36),
        (76, 116, 86), (38, 64, 50), (66, 54, 38), [(120, 156, 70), (170, 176, 92), (200, 230, 140)],
        {"lilies": ({"decor_5"}, 5, (30, 50, 36))},
        {"decor_4", "decor_5", "decor_6", "decor_8"}, bridge=(112, 92, 68)),
    "volcanic": _theme(
        [(64, 56, 52), (76, 68, 62), (90, 80, 72), (104, 94, 84)], [(116, 106, 96), (130, 120, 108)], (50, 44, 42),
        (255, 124, 32), (204, 62, 14), (34, 30, 30), [(255, 120, 40), (210, 196, 70), (46, 42, 40)],
        {"cooled": ({"decor_2"}, 5, (20, 18, 18))},
        {"decor_2", "decor_4", "decor_6", "decor_8"}, bridge=(92, 86, 82), lava=True),
}


def enabled(map_path: str | Path) -> bool:
    if os.environ.get("FT_TILE_MAPS"):            # FT_TILE_MAPS=1 volta ao desenho antigo (comparacao)
        return False
    return Path(map_path).name.startswith(ENABLED)


# ---------------- utilitarios numpy ----------------
def _blur(a: np.ndarray, r: int, passes: int = 2) -> np.ndarray:
    """Desfoque de caixa separavel (bordas replicadas)."""
    a = a.astype(np.float32)
    k = 2 * r + 1
    for _ in range(passes):
        for axis in (0, 1):
            pad = [(0, 0), (0, 0)]
            pad[axis] = (r + 1, r)
            c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis)
            a = (np.take(c, range(k, c.shape[axis]), axis=axis) - np.take(c, range(0, c.shape[axis] - k), axis=axis)) / k
    return a


def _noise(rng: np.random.Generator, h: int, w: int, scale: int) -> np.ndarray:
    """Ruido suave 0..1 com manchas do tamanho de `scale` px."""
    coarse = rng.random((h // scale + 3, w // scale + 3)).astype(np.float32)
    big = np.kron(coarse, np.ones((scale, scale), np.float32))[:h, :w]
    n = _blur(big, max(1, scale // 2))
    lo, hi = np.percentile(n, 2), np.percentile(n, 98)
    return np.clip((n - lo) / max(1e-6, hi - lo), 0, 1)


def _dilate(m: np.ndarray, r: int = 1) -> np.ndarray:
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out


def _shift(m: np.ndarray, dx: int, dy: int) -> np.ndarray:
    out = np.zeros_like(m)
    h, w = m.shape[:2]
    out[max(0, dy):h, max(0, dx):w] = m[:h - max(0, dy), :w - max(0, dx)]
    return out


def _to_array(surf: pygame.Surface) -> tuple[np.ndarray, np.ndarray]:
    """(rgb HxWx3 float, alpha HxW float 0..1)."""
    rgb = pygame.surfarray.array3d(surf).transpose(1, 0, 2).astype(np.float32)
    try:
        a = pygame.surfarray.array_alpha(surf).T.astype(np.float32) / 255
    except Exception:
        a = np.ones(rgb.shape[:2], np.float32)
    return rgb, a


# ---------------- recorte da grama dos tiles ----------------
class _Keyer:
    """Remove a grama de fundo dos tiles de objeto (preenchimento a partir da borda, por cor parecida com o chao)."""

    def __init__(self, ground_tiles: list[pygame.Surface]):
        cols = np.concatenate([_to_array(t)[0].reshape(-1, 3) for t in ground_tiles])
        q, counts = np.unique((cols // 6).astype(np.int32), axis=0, return_counts=True)
        order = np.argsort(-counts)
        keep = order[: max(4, int(np.searchsorted(np.cumsum(counts[order]), 0.88 * counts.sum())) + 1)]
        self.palette = (q[keep] * 6 + 3).astype(np.float32)          # so as cores mais comuns do chao
        luma = float(cols.mean())
        self.tol = float(np.clip(0.2 * luma + 6, 12, 30))           # chao escuro (cinza, lama): tolerancia menor
        self.cache: dict[int, tuple[np.ndarray, np.ndarray]] = {}

    def key(self, gid: int, tile: pygame.Surface) -> tuple[np.ndarray, np.ndarray]:
        if gid in self.cache:
            return self.cache[gid]
        rgb, a = _to_array(tile)
        h, w = a.shape
        d = np.min(np.linalg.norm(rgb.reshape(-1, 1, 3) - self.palette[None], axis=2), axis=1).reshape(h, w)
        grassy = d < self.tol
        bg = np.zeros((h, w), bool)
        stack = [(y, x) for y in range(h) for x in (0, w - 1)] + [(y, x) for x in range(w) for y in (0, h - 1)]
        while stack:
            y, x = stack.pop()
            if 0 <= y < h and 0 <= x < w and grassy[y, x] and not bg[y, x]:
                bg[y, x] = True
                stack += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
        # pixels isolados de grama cercados de fundo tambem saem
        alone = grassy & (_dilate(bg) & ~bg)
        bg |= alone & (np.roll(bg, 1, 0) & np.roll(bg, -1, 0) | np.roll(bg, 1, 1) & np.roll(bg, -1, 1))
        if (~bg).mean() < 0.12:            # o recorte comeu o objeto: usa o tile inteiro com borda esfumada
            yy, xx = np.mgrid[0:h, 0:w]
            edge = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)).astype(np.float32)
            alpha = np.clip(edge / 6, 0, 1) * a
            self.cache[gid] = (rgb, alpha)
            return rgb, alpha
        alpha = np.where(bg, 0.0, a).astype(np.float32)
        self.cache[gid] = (rgb, alpha)
        return rgb, alpha


# ---------------- pintura ----------------
def paint(tmx, map_path: str | Path) -> pygame.Surface:
    T = tmx.tilewidth
    W, H = tmx.width, tmx.height
    PW, PH = W * T, H * T
    rng = np.random.default_rng(zlib.crc32(Path(map_path).name.encode()))
    th = THEMES.get(tmx.tilesets[0].name, THEMES["grassland"])
    BLOBS = th["blobs"]
    layer = next(i for i, l in enumerate(tmx.layers) if getattr(l, "name", "") == "ground")

    kind = [[None] * W for _ in range(H)]
    gids = [[0] * W for _ in range(H)]
    ground_tiles = {}
    for y in range(H):
        for x in range(W):
            gid = tmx.get_tile_gid(x, y, layer)
            gids[y][x] = gid
            props = tmx.get_tile_properties(x, y, layer) or {}
            kind[y][x] = props.get("kind")
            if kind[y][x] in ("ground_a", "ground_b") and gid not in ground_tiles:
                ground_tiles[gid] = tmx.get_tile_image(x, y, layer)
    if not ground_tiles:                                  # tileset sem os tiles de chao: usa os 2 primeiros do tileset
        ground_tiles = {g: tmx.get_tile_image_by_gid(g) for g in (1, 2)}
    keyer = _Keyer(list(ground_tiles.values()))

    def cells_of(kinds) -> np.ndarray:
        m = np.zeros((PH, PW), bool)
        for y in range(H):
            for x in range(W):
                if kind[y][x] in kinds:
                    m[y * T:(y + 1) * T, x * T:(x + 1) * T] = True
        return m

    # ---- 1. chao continuo ----
    v = 0.62 * _noise(rng, PH, PW, 112) + 0.38 * _noise(rng, PH, PW, 28)
    v = v + (rng.random((PH, PW)) - 0.5) * 0.07              # pontilhado nas bordas das manchas (cara de pixel art)
    band = np.clip((v * 4.2 - 0.6).astype(np.int32), 0, 3)
    img = th["ground"][band].copy()

    # sombra ambiente perto de florestas e rochas
    solid = cells_of(set().union(*(b[0] for b in BLOBS.values())) & (FOREST | ROCK))
    ao = _blur(solid.astype(np.float32), 10)
    img *= (1 - 0.32 * ao)[..., None]

    # tufos de grama, flores e pedrinhas
    def dot(x, y, col):
        if 0 <= x < PW and 0 <= y < PH:
            img[y, x] = col
    groundish = cells_of(GROUND)
    ys, xs = np.nonzero(groundish)
    for i in rng.choice(len(ys), size=min(len(ys), W * H * 7), replace=False) if len(ys) else []:
        x, y = xs[i], ys[i]
        base = img[y, x]
        col = base * (0.72 if rng.random() < 0.6 else 1.22)
        dot(x, y, col); dot(x - 1, y - 1, col); dot(x + 1, y - 2, col)
        if rng.random() < 0.4:
            dot(x, y - 1, col)
    for y in range(H):
        for x in range(W):
            k = kind[y][x]
            n_fl = 5 if k == "ground_detail_a" else (1 if k in GROUND and rng.random() < 0.25 else 0)
            for _ in range(n_fl):
                px, py = x * T + rng.integers(3, T - 3), y * T + rng.integers(3, T - 3)
                c = th["sprinkle"][rng.integers(len(th["sprinkle"]))]
                dot(px, py, c); dot(px + 1, py, np.array(c) * 0.8); dot(px, py + 1, (60, 110, 40))
            if k == "ground_detail_b":
                for _ in range(3):
                    px, py = x * T + rng.integers(3, T - 4), y * T + rng.integers(3, T - 4)
                    for ox, oy, c in ((0, 0, (150, 146, 136)), (1, 0, (128, 124, 116)), (0, 1, (110, 106, 98)),
                                      (1, 1, (96, 92, 86)), (0, -1, (186, 182, 172))):
                        dot(px + ox, py + oy, c)

    # ---- 2. estradas ----
    road_cells = {(x, y) for y in range(H) for x in range(W) if kind[y][x] in ROAD or
                  (kind[y][x] in ("bridge_h", "bridge_v") and not any(
                      0 <= x + dx < W and 0 <= y + dy < H and kind[y + dy][x + dx] in WATER
                      for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))))}
    if road_cells:
        rs = pygame.Surface((PW, PH))
        rs.fill((0, 0, 0))
        half = T // 2
        for x, y in road_cells:
            c = (x * T + half, y * T + half)
            pygame.draw.circle(rs, (255, 255, 255), c, 8)
            for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                nx, ny = x + dx, y + dy
                inside = 0 <= nx < W and 0 <= ny < H
                if not inside or kind[ny][nx] in LINKS_ROAD | WATER:
                    far = T if inside and kind[ny][nx] not in ROAD else half + 2
                    end = (c[0] + dx * far, c[1] + dy * far)
                    pygame.draw.line(rs, (255, 255, 255), c, end, 15)
            if {(x + 1, y), (x, y + 1), (x + 1, y + 1)} <= road_cells:    # estrada larga: preenche o meio do bloco 2x2
                pygame.draw.rect(rs, (255, 255, 255), (c[0], c[1], T, T))
            if kind[y][x] == "decor_8":                     # curva de baixo para a direita
                pygame.draw.line(rs, (255, 255, 255), c, (c[0], c[1] + half), 15)
                pygame.draw.line(rs, (255, 255, 255), c, (c[0] + half, c[1]), 15)
        rm = pygame.surfarray.array_red(rs).T.astype(np.float32) / 255
        field = _blur(rm, 3) + (_noise(rng, PH, PW, 6) - 0.5) * 0.3
        road = field > 0.5
        edge = _dilate(road, 1) & ~road
        dv = _noise(rng, PH, PW, 18) + (rng.random((PH, PW)) - 0.5) * 0.15
        dirt = np.where((dv > 0.55)[..., None], th["dirt"][1], th["dirt"][0])
        img[road] = dirt[road]
        img[edge] = img[edge] * 0.55 + th["edge"] * 0.45
        # pedrinhas e marcas de roda
        ry, rx = np.nonzero(road)
        for i in rng.choice(len(ry), size=len(ry) // 70, replace=False):
            img[ry[i], rx[i]] = (150, 124, 84) if rng.random() < 0.7 else (232, 214, 170)

    # ---- 2b. agua pintada (margem de areia, raso e fundo com transicao suave, reflexos) ----
    def wet(x, y):
        return any(0 <= x + dx < W and 0 <= y + dy < H and kind[y + dy][x + dx] in WATER
                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    wcells = cells_of(WATER)
    for y in range(H):
        for x in range(W):
            if kind[y][x] in ("bridge_h", "bridge_v") and wet(x, y):   # ponte sobre agua: a agua passa por baixo
                wcells[y * T:(y + 1) * T, x * T:(x + 1) * T] = True
    if wcells.any():
        wmask = (_blur(wcells.astype(np.float32), 8) + (_noise(rng, PH, PW, 8) - 0.5) * 0.25) > 0.5
        sand = _dilate(wmask, 3) & ~wmask
        sand_out = _dilate(sand | wmask, 1) & ~(sand | wmask)
        img[sand_out] = img[sand_out] * 0.6 + np.array((110, 96, 60), np.float32) * 0.4
        sv = _noise(rng, PH, PW, 10)
        img[sand] = th["shore"] * (0.93 + 0.1 * sv[sand])[..., None]
        deep = _blur(cells_of(DEEP).astype(np.float32), 14) + (_noise(rng, PH, PW, 16) - 0.5) * 0.2
        depth = np.clip((deep - 0.25) / 0.5, 0, 1)
        depth = np.round(depth * 4 + (rng.random((PH, PW)) - 0.5) * 0.6) / 4      # degraus pontilhados
        water = th["shallow"][None, None] * (1 - depth[..., None]) + th["deep"][None, None] * depth[..., None]
        water *= (0.94 + 0.12 * _noise(rng, PH, PW, 20))[..., None]
        if th["lava"]:                                   # crosta escura na lava e brilho no chao em volta
            crust = _noise(rng, PH, PW, 7) > 0.68
            water[crust] = water[crust] * 0.35 + np.array((60, 20, 10), F) * 0.65
            glow = _blur(wmask.astype(F), 9) * 0.55
            img += (np.array((255, 110, 30), F) - img) * glow[..., None] * ~wmask[..., None]
        img[wmask] = water[wmask]
        inner = wmask & ~_shift(wmask, 0, 2)                  # faixa clara rente a margem de cima
        img[inner] = np.minimum(255, img[inner] * 1.25)
        wy, wx = np.nonzero(wmask & ~_dilate(~wmask, 3))
        for i in rng.choice(len(wy), size=len(wy) // 260, replace=False) if len(wy) else []:
            y, x = wy[i], wx[i]
            ln = int(rng.integers(3, 7))
            img[y, x:min(PW, x + ln)] = np.minimum(255, img[y, x:min(PW, x + ln)] * 1.22)

    # pontes desenhadas por cima da agua: tabuas com corrimao
    for y in range(H):
        for x in range(W):
            if kind[y][x] not in ("bridge_h", "bridge_v"):
                continue
            horiz = kind[y][x] == "bridge_h"
            deck = np.zeros((T, T, 3), np.float32)
            for i in range(T):
                deck[:, i] = th["bridge"] if (i // 4) % 2 else tuple(int(c * 0.88) for c in th["bridge"])
                if i % 4 == 0:
                    deck[:, i] = (96, 62, 34)
            if not horiz:
                deck = deck.transpose(1, 0, 2)
            m = np.zeros((T, T), bool)
            if horiz:
                m[7:T - 7, :] = True
                deck[7:9, :] = (78, 50, 28); deck[T - 9:T - 7, :] = (78, 50, 28)
            else:
                m[:, 7:T - 7] = True
                deck[:, 7:9] = (78, 50, 28); deck[:, T - 9:T - 7] = (78, 50, 28)
            x0, y0 = x * T, y * T
            sh = _shift(m, 2, 3) & ~m
            reg = img[y0:y0 + T, x0:x0 + T]
            reg[sh] *= 0.6
            reg[m] = deck[m]

    # ---- 3. manchas organicas (floresta, rocha, mato alto, plantacao) ----
    def tile_rgb(gid):
        return _to_array(tmx.get_tile_image_by_gid(gid))[0]

    for name, (kinds, radius, outline) in BLOBS.items():
        cells = [(x, y) for y in range(H) for x in range(W) if kind[y][x] in kinds]
        if not cells:
            continue
        cm = cells_of(kinds).astype(np.float32)
        field = _blur(cm, radius) + (_noise(rng, PH, PW, 9) - 0.5) * 0.32
        mask = field > 0.5
        # textura: o tile mais comum repetido no mapa inteiro, com os tiles reais por cima nas proprias celulas
        common = max({gids[y][x] for x, y in cells}, key=lambda g: sum(gids[y][x] == g for x, y in cells))
        tex = np.tile(tile_rgb(common), (H, W, 1))
        for x, y in cells:
            tex[y * T:(y + 1) * T, x * T:(x + 1) * T] = tile_rgb(gids[y][x])
        shadow = _shift(mask, 4, 6) & ~mask
        img[shadow] *= 0.62
        img[mask] = tex[mask]
        # luz no topo da mancha e contorno escuro
        top = mask & ~_shift(mask, 0, 2)
        img[top] = np.minimum(255, img[top] * 1.18)
        ring = _dilate(mask, 1) & ~mask
        img[ring] = img[ring] * 0.35 + np.array(outline, np.float32) * 0.65

    # ---- 4. objetos e agua (tiles sem a grama de fundo) ----
    skip = GROUND | ROAD | WATER | {"bridge_h", "bridge_v"} | set().union(*(b[0] for b in BLOBS.values()))
    for y in range(H):
        for x in range(W):
            k, gid = kind[y][x], gids[y][x]
            if not gid or k in skip:
                continue
            rgb, a = keyer.key(gid, tmx.get_tile_image(x, y, layer))
            x0, y0 = x * T, y * T
            if k not in th["flat"]:                                   # sombra projetada para baixo-direita
                sh = _blur(a, 1, 1) * 0.42
                sx, sy = x0 + 3, y0 + 4
                h2, w2 = min(T, PH - sy), min(T, PW - sx)
                img[sy:sy + h2, sx:sx + w2] *= (1 - sh[:h2, :w2])[..., None]
            sub = img[y0:y0 + T, x0:x0 + T]
            img[y0:y0 + T, x0:x0 + T] = sub * (1 - a[..., None]) + rgb * a[..., None]

    # ---- 5. luz e vinheta ----
    yy, xx = np.mgrid[0:PH, 0:PW].astype(np.float32)
    light = 1.07 - 0.13 * (xx / PW * 0.45 + yy / PH * 0.55)
    d = np.sqrt(((xx - PW / 2) / (PW / 2)) ** 2 + ((yy - PH / 2) / (PH / 2)) ** 2)
    vign = 1 - 0.16 * np.clip(d - 0.55, 0, 1) ** 1.4
    img = img * (light * vign)[..., None]
    warm = np.array((1.03, 1.0, 0.94), np.float32)          # tom quente leve, como nos fundos
    img = np.clip(img * warm, 0, 255).astype(np.uint8)

    surf = pygame.Surface((PW, PH))
    pygame.surfarray.blit_array(surf, img.transpose(1, 0, 2))
    return surf
