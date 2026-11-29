"""Efeitos de magia em pixel art, gerados por codigo (sem assets).

Cada efeito e uma sequencia de quadros desenhados numa tela pequena (W x H "pixels de arte") e ampliados
por vizinho-mais-proximo, para casar com os sprites. Uso:

    frames = vfx.frames("fire")                 # lista de pygame.Surface (RGBA), na resolucao de arte
    img = vfx.frame("fire", t, scale=4)         # quadro no instante t (0..1) ja ampliado

Efeitos: fire, ice, bolt, drain (do alvo ate o conjurador; usar flip=True se o conjurador esta a direita),
heal, revive, holy. Paletas limitadas e formas solidas, para ler bem em tamanho pequeno.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

import pygame

W, H = 48, 64          # area de arte de um alvo (o sprite de 128 aparece com 64 px de arte x2)
N = 12                 # quadros por efeito
DRAIN_W = 160          # o dreno atravessa a tela: area larga

FIRE = [(255, 255, 220), (255, 230, 90), (255, 160, 40), (230, 80, 20), (150, 30, 20), (70, 20, 20)]
ICE = [(255, 255, 255), (200, 240, 255), (130, 200, 255), (70, 140, 230), (40, 80, 170)]
BOLT = [(255, 255, 255), (255, 250, 170), (150, 200, 255), (90, 120, 255)]
DRAIN = [(230, 140, 255), (170, 70, 220), (110, 30, 150), (60, 10, 80)]
HEAL = [(255, 255, 230), (255, 240, 140), (240, 200, 80), (190, 150, 50)]


def _canvas(w: int = W, h: int = H) -> pygame.Surface:
    return pygame.Surface((w, h), pygame.SRCALPHA)


def _blob(s: pygame.Surface, x: float, y: float, r: float, color) -> None:
    """Losango/circulo cheio em pixel art (sem antialias)."""
    r = max(0.6, r)
    ri = int(math.ceil(r))
    for dy in range(-ri, ri + 1):
        for dx in range(-ri, ri + 1):
            if abs(dx) + abs(dy) * 0.9 <= r:
                px, py = int(x + dx), int(y + dy)
                if 0 <= px < s.get_width() and 0 <= py < s.get_height():
                    s.set_at((px, py), color)


def _ramp(pal, k: float):
    k = min(0.999, max(0.0, k))
    return pal[int(k * len(pal))]


# ---------------------------------------------------------------- fogo
def _flame(s, cx, base, h, w, phase):
    """Lingua de fogo: camadas de cor do escuro (fora) ao claro (dentro), ponta ondulando."""
    for layer, (scale, col) in enumerate(((1.0, FIRE[4]), (0.8, FIRE[3]), (0.6, FIRE[2]), (0.4, FIRE[1]), (0.22, FIRE[0]))):
        hh, ww = h * scale, w * scale
        if hh < 1:
            continue
        for y in range(int(hh)):
            k = y / max(1.0, hh)                       # 0 na base, 1 na ponta
            half = ww * (1 - k) ** 0.7 * (0.6 + 0.4 * math.sin(k * 3 + phase))
            sway = math.sin(k * 4 + phase) * 2.2 * k
            for x in range(int(cx - half + sway), int(cx + half + sway) + 1):
                py = int(base - y - (1 - scale) * 2)
                if 0 <= x < s.get_width() and 0 <= py < s.get_height():
                    s.set_at((x, py), col)


def _fire(i: int) -> pygame.Surface:
    s = _canvas()
    t = i / (N - 1)
    base_y = H - 3
    grow = math.sin(min(1.0, t * 1.25) * math.pi)          # sobe, pico no meio, apaga
    flames = [(-13, 0.55, 7, 0.0), (-6, 0.85, 9, 1.3), (1, 1.0, 10, 2.1), (8, 0.8, 9, 0.7), (14, 0.5, 6, 2.8)]
    for dx, hk, w, ph in flames:
        h = 46 * hk * grow
        _flame(s, W / 2 + dx, base_y, h, w * (0.7 + 0.3 * grow), ph + i * 0.9)
    rng = random.Random(i * 3 + 1)                          # faiscas e brasas subindo
    for p in range(14):
        k = (t * 1.2 + p / 14) % 1
        x = W / 2 + rng.uniform(-18, 18)
        y = base_y - 10 - k * 48
        if 0 <= y < H and grow > 0.15:
            _blob(s, x, y, 1.2 * (1 - k) + 0.4, FIRE[1 + p % 3])
    return s


# ---------------------------------------------------------------- gelo
def _shard(s, x, y, h, w, color, edge):
    pts = [(x, y - h), (x + w, y - h * 0.35), (x + w * 0.6, y), (x - w * 0.6, y), (x - w, y - h * 0.4)]
    pygame.draw.polygon(s, color, pts)
    pygame.draw.lines(s, edge, True, pts, 1)
    pygame.draw.line(s, ICE[0], (x, y - h + 1), (x, y - 2), 1)


def _ice(i: int) -> pygame.Surface:
    s = _canvas()
    t = i / (N - 1)
    base_y = H - 5
    shards = [(-14, 16, 5), (-7, 26, 6), (0, 34, 7), (8, 24, 6), (15, 15, 5), (-19, 9, 4), (20, 10, 4)]
    if t < 0.6:                                   # cristais crescendo
        g = min(1.0, t / 0.45)
        for k, (dx, h, w) in enumerate(shards):
            gk = max(0.0, min(1.0, g * 1.3 - k * 0.05))
            if gk > 0:
                _shard(s, W / 2 + dx, base_y, h * gk, w * (0.6 + 0.4 * gk), ICE[2], ICE[4])
        # nevoa fria
        for x in range(4, W - 4, 2):
            s.set_at((x, base_y), ICE[1])
    else:                                         # estilhacando: fragmentos voam
        k = (t - 0.6) / 0.4
        rng = random.Random(3)
        for p in range(34):
            ang = rng.uniform(-math.pi, 0)
            spd = rng.uniform(10, 26)
            x = W / 2 + math.cos(ang) * spd * k + rng.uniform(-10, 10)
            y = base_y - 16 + math.sin(ang) * spd * k + 30 * k * k
            if 0 <= y < H:
                _blob(s, x, y, (1 - k) * 2.2 + 0.5, ICE[rng.randrange(0, 4)])
    # brilho branco no impacto
    if 0.38 < t < 0.62:
        for p in range(8):
            a = p * math.pi / 4
            for d in range(2, 6):
                x, y = W / 2 + math.cos(a) * d, base_y - 18 + math.sin(a) * d
                s.set_at((int(x), int(y)), ICE[0])
    return s


# ---------------------------------------------------------------- raio
def _bolt_path(seed: int, x_end: float, y_end: float):
    rng = random.Random(seed)
    pts = [(x_end + rng.uniform(-8, 8), 0)]
    y = 0
    while y < y_end - 6:
        y += rng.uniform(5, 9)
        x = pts[-1][0] + rng.uniform(-7, 7)
        x = x_end + max(-12, min(12, x - x_end)) * (1 - y / y_end)
        pts.append((x, min(y, y_end)))
    pts.append((x_end, y_end))
    return pts


def _bolt(i: int) -> pygame.Surface:
    s = _canvas()
    t = i / (N - 1)
    target = (W / 2, H - 18)
    strikes = [(0.0, 0.42, 11), (0.45, 0.7, 23)]          # dois raios seguidos
    for start, end, seed in strikes:
        if start <= t <= end:
            k = (t - start) / (end - start)
            pts = _bolt_path(seed + (i % 2), *target)
            n = max(2, int(len(pts) * min(1.0, k * 2.2)))
            seg = pts[:n]
            pygame.draw.lines(s, BOLT[3], False, seg, 7)
            pygame.draw.lines(s, BOLT[2], False, seg, 5)
            pygame.draw.lines(s, BOLT[0], False, seg, 2)
            if n == len(pts):                             # tocou o alvo: estrela de impacto + galhos
                rng = random.Random(seed)
                for b in range(5):
                    a = rng.uniform(0, math.tau)
                    l = rng.uniform(5, 11)
                    p0 = target
                    p1 = (p0[0] + math.cos(a) * l * 0.5 + rng.uniform(-2, 2), p0[1] + math.sin(a) * l * 0.5)
                    p2 = (p0[0] + math.cos(a) * l, p0[1] + math.sin(a) * l)
                    pygame.draw.lines(s, BOLT[1], False, [p0, p1, p2], 1)
                _blob(s, target[0], target[1], 7, BOLT[2])
                _blob(s, target[0], target[1], 5, BOLT[1])
                _blob(s, target[0], target[1], 3, BOLT[0])
    # cintilas eletricas no alvo depois do raio
    if t > 0.7:
        rng = random.Random(i)
        for p in range(6):
            x, y = target[0] + rng.uniform(-12, 12), target[1] + rng.uniform(-20, 12)
            pygame.draw.line(s, BOLT[rng.randrange(0, 3)], (x, y), (x + rng.uniform(-3, 3), y + rng.uniform(-3, 3)), 1)
    return s


def bolt_flash(t: float) -> int:
    """Alfa (0-255) do clarao branco na tela inteira no instante t do raio."""
    for peak in (0.4, 0.68):
        if abs(t - peak) < 0.05:
            return 150
    return 0


# ---------------------------------------------------------------- dreno
def _drain(i: int, flip: bool = False) -> pygame.Surface:
    """Particulas saem do alvo (esquerda) e voam ate o conjurador (direita); flip inverte."""
    s = _canvas(DRAIN_W, H)
    t = i / (N - 1)
    src = (W / 2, H - 26)
    dst = (DRAIN_W - W / 2, H - 26)
    rng = random.Random(5)
    for p in range(26):
        start = p / 26 * 0.45
        k = (t - start) / 0.55
        if not 0 <= k <= 1:
            continue
        e = k * k * (3 - 2 * k)
        x = src[0] + (dst[0] - src[0]) * e
        arc = math.sin(e * math.pi) * (10 + (p % 5) * 3) * (1 if p % 2 else -1)
        y = src[1] + arc + math.sin(k * 9 + p) * 2
        r = 3.2 - k * 1.2
        _blob(s, x, y, r + 1, DRAIN[3])
        _blob(s, x, y, r, DRAIN[p % 2 + 1])
        _blob(s, x, y, max(0.6, r - 1.6), DRAIN[0])
        for back in (4, 8):                                 # rastro
            bx = x - (dst[0] - src[0]) * 0.012 * back
            _blob(s, bx, y, max(0.5, r - back * 0.25), DRAIN[3])
    # nuvem escura saindo do alvo e brilho no conjurador
    if t < 0.6:
        for p in range(10):
            a = p / 10 * math.tau + t * 6
            _blob(s, src[0] + math.cos(a) * 10, src[1] + math.sin(a) * 14, 2.4, DRAIN[2])
    if t > 0.55:
        g = (t - 0.55) / 0.45
        for p in range(12):
            a = p / 12 * math.tau
            r = 4 + g * 10
            _blob(s, dst[0] + math.cos(a) * r, dst[1] + math.sin(a) * r * 1.3, 2.2 * (1 - g) + 0.6, DRAIN[0])
    return pygame.transform.flip(s, True, False) if flip else s


# ---------------------------------------------------------------- cura / ressurreicao
def _heal(i: int, revive: bool = False) -> pygame.Surface:
    s = _canvas()
    t = i / (N - 1)
    base_y = H - 4
    if revive:                                    # coluna de luz
        wcol = int(4 + 10 * math.sin(min(1.0, t * 1.4) * math.pi))
        for x in range(int(W / 2 - wcol), int(W / 2 + wcol)):
            for y in range(0, base_y):
                if (x + y + i) % 3 != 0:
                    d = abs(x - W / 2) / max(1, wcol)
                    s.set_at((x, y), _ramp(HEAL, d))
    rng = random.Random(9)
    for p in range(30):
        start = rng.random() * 0.6
        k = (t - start) / 0.4
        if not 0 <= k <= 1:
            continue
        x = W / 2 + rng.uniform(-18, 18)
        y = base_y - k * rng.uniform(25, 50)
        c = HEAL[int(k * 3)]
        s.set_at((int(x), int(y)), c)
        if p % 3 == 0:                            # cruzinhas de brilho
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                s.set_at((int(x + dx), int(y + dy)), HEAL[1])
    return s


def _holy(i: int) -> pygame.Surface:
    """Luz Celestial: um feixe dourado desce do ceu sobre o alvo, explode numa cruz de luz e deixa brilhos."""
    s = _canvas()
    t = i / (N - 1)
    cx, base_y = W / 2, H - 6
    hit = H - 22
    if t < 0.45:                                   # o feixe desce
        k = t / 0.45
        bottom = int(k * hit)
        for half, col in ((5, HEAL[2]), (3, HEAL[1]), (1, HEAL[0])):
            pygame.draw.rect(s, col, (cx - half, 0, half * 2, bottom))
    else:                                          # coluna cheia afinando + cruz de impacto
        k = (t - 0.45) / 0.55
        half = max(1, int(7 * (1 - k)))
        for y in range(0, base_y):
            if (y + i) % 2 == 0:
                for x in range(int(cx - half), int(cx + half) + 1):
                    s.set_at((x, y), _ramp(HEAL, abs(x - cx) / max(1, half)))
        arm = int(20 * math.sin(min(1.0, k * 1.6) * math.pi / 2) * (1 - k * 0.6))
        for w_, col in ((3, HEAL[2]), (2, HEAL[1]), (1, (255, 255, 255))):
            pygame.draw.line(s, col, (cx - arm, hit), (cx + arm, hit), w_)
            pygame.draw.line(s, col, (cx, hit - arm), (cx, hit + arm), w_)
        _blob(s, cx, hit, 6 * (1 - k) + 2, HEAL[1])
        _blob(s, cx, hit, 3 * (1 - k) + 1, (255, 255, 255))
        rng = random.Random(21)
        for p in range(16):                        # brilhos subindo
            x = cx + rng.uniform(-16, 16)
            y = hit + rng.uniform(-6, 14) - k * rng.uniform(10, 30)
            c = HEAL[min(3, int(k * 4))]
            s.set_at((int(x), int(y)), c)
            if p % 4 == 0:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    s.set_at((int(x + dx), int(y + dy)), HEAL[1])
    return s


def _drain_hit(i: int) -> pygame.Surface:
    """Versao compacta do dreno (mapa): orbes roxos girando e subindo do alvo."""
    s = _canvas()
    t = i / (N - 1)
    cx, cy = W / 2, H - 24
    for p in range(14):
        a = p / 14 * math.tau + t * 7
        r = 14 * (1 - t) + 3
        x, y = cx + math.cos(a) * r, cy + math.sin(a) * r * 1.2 - t * 20
        _blob(s, x, y, 2.4 * (1 - t) + 0.6, DRAIN[p % 3])
    return s


def _shock(i: int) -> pygame.Surface:
    """Seiken: estrela de impacto + anel de choque se abrindo na altura do peito."""
    s = _canvas()
    t = i / (N - 1)
    cx, cy = W / 2, H * 0.5
    if t < 0.35:                                              # estrela branca no ponto do soco
        r = 4 + 18 * (t / 0.35)
        for a in range(8):
            ang = a / 8 * math.tau + 0.39
            for d in range(int(r)):
                c = FIRE[0] if d < r * 0.5 else FIRE[1]
                s.set_at((int(cx + math.cos(ang) * d), int(cy + math.sin(ang) * d)), c)
        _blob(s, cx, cy, 4 * (1 - t), FIRE[0])
    r = 5 + 20 * t                                            # anel (achatado) que se abre
    th = max(1, int(3 * (1 - t)))
    for a in range(72):
        ang = a / 72 * math.tau
        for k in range(th):
            x, y = cx + math.cos(ang) * (r - k), cy + math.sin(ang) * (r - k) * 0.75
            if 0 <= x < W and 0 <= y < H:
                s.set_at((int(x), int(y)), (255, 255, 255) if k == 0 else FIRE[1])
    return s


def _kick_arc(i: int) -> pygame.Surface:
    """Mawashi Geri: arco do pe varrendo de baixo-tras para cima-frente, com estalo na altura da cabeca."""
    s = _canvas()
    t = i / (N - 1)
    cx, cy, R = W * 0.2, H * 0.62, 30
    sweep = min(1.0, t / 0.45)
    a0, a1 = math.radians(200), math.radians(200 + 150 * sweep)
    fade = 1.0 if t < 0.5 else max(0.0, 1 - (t - 0.5) / 0.5)
    if fade > 0:
        steps = 60
        for k in range(steps):
            a = a0 + (a1 - a0) * k / steps
            w = 1 + 3.5 * (k / steps) * fade                  # mais grosso na ponta (o pe)
            x, y = cx + math.cos(a) * R * -1, cy + math.sin(a) * R
            col = (255, 255, 255) if k > steps * 0.6 else (200, 230, 255)
            _blob(s, x, y, w * 0.6, col)
    if 0.3 <= t <= 0.75:                                      # estalo do impacto
        k = (t - 0.3) / 0.45
        ix, iy = W * 0.5, H * 0.3
        for a in range(6):
            ang = a / 6 * math.tau
            for d in range(int(3 + 10 * k), int(6 + 14 * k)):
                s.set_at((int(ix + math.cos(ang) * d), int(iy + math.sin(ang) * d)), FIRE[1] if d % 2 else FIRE[0])
    return s


SMOKE = [(236, 236, 240), (200, 200, 210), (160, 160, 175), (120, 120, 135), (85, 85, 100)]


def _disc(s: pygame.Surface, x: float, y: float, r: float, color) -> None:
    """Circulo cheio em pixel art (bolhas de fumaca)."""
    ri = int(math.ceil(r))
    for dy in range(-ri, ri + 1):
        for dx in range(-ri, ri + 1):
            if dx * dx + dy * dy <= r * r:
                px, py = int(x + dx), int(y + dy)
                if 0 <= px < s.get_width() and 0 <= py < s.get_height():
                    s.set_at((px, py), color)


def _smoke(i: int) -> pygame.Surface:
    """Bomba de fumaca: estouro no chao e nuvem cinza que sobe e se espalha."""
    s = _canvas()
    t = i / (N - 1)
    rng = random.Random(7)
    cx, base = W / 2, H - 8
    if t < 0.2:                                               # clarao do estouro
        _disc(s, cx, base - 4, 3 + 8 * t / 0.2, (255, 250, 220))
    for p in range(16):
        ang = rng.uniform(0, math.tau)
        spread = rng.uniform(4, 20) * min(1.0, t * 2.2)
        x = cx + math.cos(ang) * spread
        y = base - 4 - rng.uniform(0, 34) * min(1.0, t * 1.6) + math.sin(ang) * spread * 0.4
        r = (3 + rng.uniform(2, 6)) * min(1.0, 0.3 + t * 1.4) * (1 - max(0.0, t - 0.75) * 2.5)
        if r > 0.5:
            _disc(s, x + 1, y + 1, r, SMOKE[4])
            _disc(s, x, y, r * 0.85, SMOKE[min(3, int(p % 4))])
            _disc(s, x - r * 0.3, y - r * 0.3, r * 0.4, SMOKE[0])
    return s


KI = [(255, 255, 230), (255, 230, 110), (255, 170, 40), (235, 100, 20), (160, 40, 20)]


def _ki_burst(i: int) -> pygame.Surface:
    """Kiai do Dragao: cabeca de dragao de energia chega e explode em chamas de ki."""
    s = _canvas()
    t = i / (N - 1)
    cx, cy = W / 2, H * 0.55
    if t < 0.4:                                               # cabeca de dragao (focinho, chifres, olho) entrando
        k = t / 0.4
        hx = -10 + (cx + 4) * k
        for layer, (rr, col) in enumerate(((11, KI[4]), (9, KI[3]), (7, KI[2]), (4, KI[1]))):
            _blob(s, hx, cy, rr, col)                          # cranio
            _blob(s, hx + rr * 0.9, cy + 2, rr * 0.6, col)     # focinho
        for d in range(9):                                     # chifres
            s.set_at((int(hx - 4 - d), int(cy - 8 - d * 0.6)), KI[0])
            s.set_at((int(hx - 1 - d), int(cy - 10 - d * 0.5)), KI[1])
        _blob(s, hx + 3, cy - 3, 1.2, (40, 20, 20))            # olho
        for d in range(int(10 * k) + 4):                       # rastro
            _blob(s, hx - 10 - d * 1.5, cy + math.sin(d * 0.8 + i) * 2, 3 * (1 - d / 20), KI[2])
    else:                                                     # explosao de ki
        k = (t - 0.4) / 0.6
        rng = random.Random(i)
        for p in range(18):                                    # faiscas subindo
            x = cx + rng.uniform(-16, 16) * (0.4 + k)
            y = cy + rng.uniform(-8, 10) - k * rng.uniform(8, 26)
            _blob(s, x, y, 1.6 * (1 - k) + 0.4, KI[rng.randrange(3)])
        r = 6 + 22 * k
        for a in range(10):
            ang = a / 10 * math.tau + k
            _blob(s, cx + math.cos(ang) * r, cy + math.sin(ang) * r * 0.8, 3.5 * (1 - k) + 0.5, KI[a % 3])
        if k < 0.3:
            _blob(s, cx, cy, 12 * (1 - k / 0.3), KI[0])
    return s


_MAKERS = {"drain_hit": _drain_hit, "fire": _fire, "ice": _ice, "bolt": _bolt, "drain": _drain,
           "heal": _heal, "revive": lambda i: _heal(i, revive=True), "holy": _holy,
           "shock": _shock, "kick_arc": _kick_arc, "ki_burst": _ki_burst, "smoke": _smoke}


@lru_cache(maxsize=64)
def frames(kind: str, flip: bool = False) -> tuple[pygame.Surface, ...]:
    if kind == "drain":
        return tuple(_drain(i, flip) for i in range(N))
    out = tuple(_MAKERS[kind](i) for i in range(N))
    return tuple(pygame.transform.flip(f, True, False) for f in out) if flip else out


@lru_cache(maxsize=512)
def frame(kind: str, index: int, scale: int = 2, flip: bool = False) -> pygame.Surface:
    f = frames(kind, flip)[max(0, min(N - 1, index))]
    return pygame.transform.scale(f, (f.get_width() * scale, f.get_height() * scale))


# magia -> efeito
SPELL_VFX = {"water_jet": "ice", "holy": "holy", "protect": "heal", "blaze": "fire", "dragon_fire": "fire", "freeze": "ice", "bolt": "bolt", "sandstorm": "bolt",
             "drain": "drain", "miasma": "drain", "thorns": "drain", "heal": "heal", "aura": "heal",
             "revive": "revive", "kiai": "ki_burst", "song": "heal", "smoke_bomb": "smoke"}
TECH_VFX = {"seiken": "shock", "mawashi_geri": "kick_arc"}    # tecnicas de golpe: efeito no impacto
