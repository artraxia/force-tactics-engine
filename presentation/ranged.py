"""Ataque a distancia na tela lateral: a camera acompanha o projetil do atacante ate o alvo.

Tudo desenhado por codigo (sem assets novos). Tres tempos:
  1. disparo  - a camera mostra so o atacante; ele prepara e solta o projetil;
  2. trajeto  - o cenario corre (parallax + linhas de velocidade) com o projetil quase parado no centro;
  3. impacto  - a camera chega no alvo: acerto (tremor, clarao, numero, efeito da magia) ou esquiva
                (o projetil passa direto e cai/se desfaz).

Projeteis: arrow (arcos), bolt (bestas), javelin (dardo / lanca leve arremessada), fireball, ice, drain
(sai do alvo e volta ao conjurador), spit (ataque natural de monstro).
"""
from __future__ import annotations

from core.i18n import tr

import math
import random
from dataclasses import dataclass

import pygame

from presentation.text import Font

from presentation import vfx
from presentation.sprites import (
    POSE_BREATH, POSE_CROUCH, POSE_DEFEATED, POSE_HURT, POSE_IDLE, POSE_SPECIAL, POSE_STRIKE, POSE_WINDUP, POSE_FOLLOW, SpriteBank,
)

THROW_FRAME = {POSE_WINDUP: 0, POSE_STRIKE: 1, POSE_FOLLOW: 2}
ART = 2                    # ampliacao dos projeteis: resolucao fina, igual aos sprites de 128 (x2)
FIRE_T = 0.32              # duracao do disparo
LAUNCH = 0.20              # instante em que o projetil sai
IMPACT_T = 0.80            # impacto + pausa
MAGIC = {"fireball", "ice", "drain", "spit"}
ARC = {"arrow": 0.55, "javelin": 0.7, "bolt": 0.12, "spit": 0.4, "fireball": 0.0, "ice": 0.0, "drain": 0.0}

WOOD, WOOD_D = (176, 128, 74), (112, 76, 40)
STEEL, STEEL_D = (226, 230, 236), (128, 134, 150)


def travel_time(dist: int) -> float:
    return 0.22 + 0.12 * max(2, dist)


def shot_length(dist: int) -> float:
    """Duracao total de um golpe a distancia (disparo + trajeto + impacto)."""
    return FIRE_T + travel_time(dist) + IMPACT_T


def hit_time(dist: int) -> float:
    """Instante (desde o inicio do golpe) em que o projetil chega ao alvo."""
    return FIRE_T + travel_time(dist)


SPELL_PROJECTILE = {"fire": "fireball", "ice": "ice", "drain": "drain", "ki_burst": "fireball"}   # raio continua instantaneo
SPELL_IMPACT = {"drain": "drain_hit"}                                     # efeito no alvo ao chegar


def weapon_projectile(unit, attacker_pos, target_pos) -> str | None:
    """Projetil de um ataque fisico, ou None se o golpe e corpo a corpo / estocada de alcance.

    Arco e besta sempre atiram. Lancas (leve e pesada) e ataque natural de monstro so arremessam / cospem
    quando o alvo esta a 2+ casas em linha (na diagonal colada continua golpe). A Perfuracao da lanca pesada
    a 2+ casas e mostrada como arremesso."""
    from presentation.sfx import CLASS_WEAPON_ORDER
    from core.combat.targeting import weapon_at
    ch = unit.character
    w = weapon_at(unit, abs(attacker_pos[0] - target_pos[0]) + abs(attacker_pos[1] - target_pos[1]))
    kind = w.type if w else next((t for t in CLASS_WEAPON_ORDER if t in ch.char_class.weapon_types), "natural")
    dx, dy = abs(attacker_pos[0] - target_pos[0]), abs(attacker_pos[1] - target_pos[1])
    far = max(dx, dy) >= 2
    if kind == "bow":
        return "arrow"
    if kind == "crossbow":
        return "bolt"
    if kind in ("spear", "lance") and far:
        return "javelin"
    if kind == "natural" and far:
        return "spit"
    return None


def throw_sprite(sprites, sprite_id: str) -> str | None:
    """Tira de arremesso da variante: <id>__throw; centauro de lanca pesada usa a do venabulo com a mesma
    armadura e escudo (knight -> knight__spear__base, knight__lance__heavy__empty -> knight__spear__heavy__empty)."""
    cands = [f"{sprite_id}__throw"]
    if sprite_id in ("knight", "paladin"):
        cands.append(f"{sprite_id}__spear__base__throw")
    elif "__lance__" in sprite_id:
        cands.append(sprite_id.replace("__lance__", "__spear__") + "__throw")
    return next((c for c in cands if sprites.has_poses(c)), None)


# ---------------------------------------------------------------- desenho dos projeteis (apontando para a direita)
def _arrow() -> pygame.Surface:
    """Flecha detalhada em resolucao fina (2x, igual aos sprites de 128): haste com veio, penas
    listradas, amarracoes e ponta pequena com brilho."""
    s = pygame.Surface((50, 10), pygame.SRCALPHA)
    px = s.set_at
    # haste (2 px: luz em cima, sombra embaixo) com veios
    for x in range(3, 42):
        px((x, 4), (196, 150, 96) if x % 7 else (156, 112, 64))
        px((x, 5), (128, 88, 48) if x % 5 else (104, 70, 38))
    # nock (encaixe da corda) com o entalhe
    for x, y, c in ((0, 3, (70, 46, 28)), (1, 3, (70, 46, 28)), (0, 6, (70, 46, 28)), (1, 6, (70, 46, 28)),
                    (2, 4, (90, 60, 34)), (2, 5, (70, 46, 28)), (1, 4, (40, 28, 18)), (1, 5, (40, 28, 18))):
        px((x, y), c)
    # penas: aletas baixas, mais altas atras e afinando para a frente (corte "escudo"), com listras inclinadas
    rows_top = {3: (3, 16), 2: (4, 13), 1: (5, 9)}          # aletas baixas: so 3 px de cada lado
    for y, (x0, x1) in rows_top.items():
        for x in range(x0, x1 + 1):
            band = (x + y) % 5 == 0                                   # listras na diagonal (pena barrada)
            edge = x == x1                                            # borda da frente, mais clara
            col = (244, 232, 214) if band else ((236, 96, 74) if y <= 1 or edge else (200, 58, 46))
            px((x, y), col)
            yb = 9 - y                                                # aleta de baixo (espelhada, na sombra)
            colb = (204, 192, 176) if band else ((176, 46, 40) if yb >= 8 or edge else (146, 34, 32))
            px((x, yb), colb)
    for y in (1, 2, 3):                                               # corte traseiro escuro
        x0 = rows_top[y][0]
        px((x0, y), (118, 30, 26)); px((x0, 9 - y), (90, 22, 20))
    for x in range(4, 17):                                            # aleta do meio: fio claro sobre a haste
        px((x, 4), (238, 226, 206) if (x + 4) % 5 else (200, 58, 46))
    # amarracoes de linha
    for x in (16, 17, 40, 41):
        px((x, 4), (90, 70, 56)); px((x, 5), (58, 44, 34))
    px((16, 4), (200, 186, 160)); px((40, 4), (200, 186, 160))
    # ponta pequena (folha) com aresta brilhante em cima e sombra embaixo
    head = {42: (3, 6), 43: (3, 6), 44: (3, 6), 45: (4, 5), 46: (4, 5), 47: (4, 5), 48: (4, 4)}
    for x, (y0, y1) in head.items():
        for y in range(y0, y1 + 1):
            px((x, y), (206, 212, 222) if y <= 4 else (120, 128, 146))
    for x in (42, 43, 44):
        px((x, 2), (150, 156, 170)); px((x, 7), (88, 94, 110))
    px((45, 3), (240, 244, 250)); px((44, 3), (250, 252, 255)); px((49, 4), (230, 234, 242))
    px((42, 4), (70, 74, 86)); px((42, 5), (70, 74, 86))             # alvado (encaixe na haste)
    return s


def _bolt() -> pygame.Surface:
    """Virote de besta em resolucao fina: haste curta e grossa, aletas rigidas de couro, anel de metal
    e ponta piramidal pequena."""
    s = pygame.Surface((36, 10), pygame.SRCALPHA)
    px = s.set_at
    for x in range(2, 29):                                            # haste de 3 px (luz, meio, sombra)
        px((x, 3), (170, 124, 72) if x % 6 else (140, 98, 54))
        px((x, 4), (128, 88, 48) if x % 4 else (110, 74, 40))
        px((x, 5), (86, 58, 32))
    for y in (3, 4, 5):                                               # base reta, escura
        px((1, y), (60, 40, 24))
    # aletas de couro: triangulos curtos e rigidos, com costura
    for y, (x0, x1) in {2: (2, 10), 1: (3, 8), 0: (4, 6)}.items():
        for x in range(x0, x1 + 1):
            px((x, y), (196, 176, 136) if y == 2 else (166, 144, 104))
            yb = 8 - y
            px((x, yb), (136, 116, 82) if yb == 6 else (112, 94, 66))
    for x in (4, 7):
        px((x, 2), (96, 76, 50)); px((x, 6), (80, 62, 40))                 # pontos de costura
    for x in (3, 4, 5, 6, 7, 8, 9):
        px((x, 4), (210, 194, 160) if x % 2 else (128, 88, 48))            # aleta do meio
    # anel de metal
    for x in (24, 25):
        px((x, 2), (150, 156, 170)); px((x, 3), (220, 226, 236)); px((x, 4), (160, 166, 180))
        px((x, 5), (110, 116, 130)); px((x, 6), (90, 96, 110))
    # ponta piramidal pequena
    head = {29: (2, 6), 30: (2, 6), 31: (3, 5), 32: (3, 5), 33: (4, 4), 34: (4, 4)}
    for x, (y0, y1) in head.items():
        for y in range(y0, y1 + 1):
            px((x, y), (214, 220, 230) if y < 4 else ((176, 182, 196) if y == 4 else (110, 118, 134)))
    px((29, 4), (70, 74, 86)); px((30, 3), (245, 248, 252)); px((32, 3), (250, 252, 255))
    return s


def _javelin() -> pygame.Surface:
    """Dardo / lanca leve em resolucao fina: haste longa com veios, empunhadura de couro, ponteira,
    amarracao vermelha com borla e ponta em folha pequena com nervura."""
    s = pygame.Surface((64, 9), pygame.SRCALPHA)
    px = s.set_at
    for x in range(2, 52):                                            # haste (luz / sombra) com veios
        px((x, 4), (198, 152, 98) if x % 9 else (158, 114, 66))
        px((x, 5), (130, 90, 50) if x % 6 else (104, 70, 38))
    for x in (0, 1):                                                  # ponteira de metal no cabo
        px((x, 4), (150, 156, 170)); px((x, 5), (96, 102, 116))
    px((2, 4), (210, 216, 226))
    for x in range(22, 30):                                           # empunhadura de couro trancado
        px((x, 4), (92, 60, 40) if x % 2 else (122, 84, 56))
        px((x, 5), (70, 44, 28) if x % 2 else (92, 60, 40))
    for x in (21, 30):
        px((x, 3), (70, 44, 28)); px((x, 6), (56, 34, 22)); px((x, 4), (70, 44, 28)); px((x, 5), (56, 34, 22))
    for x in (49, 50, 51):                                            # amarracao vermelha + borla pendendo
        px((x, 3), (150, 36, 30)); px((x, 4), (214, 70, 54)); px((x, 5), (170, 44, 36)); px((x, 6), (120, 28, 24))
    for x, y in ((48, 7), (49, 7), (47, 8), (49, 8)):
        px((x, y), (196, 56, 44))
    # ponta em folha pequena com nervura central
    head = {52: (3, 6), 53: (2, 7), 54: (2, 7), 55: (2, 7), 56: (3, 6), 57: (3, 6), 58: (3, 6), 59: (4, 5), 60: (4, 5), 61: (4, 4)}
    for x, (y0, y1) in head.items():
        for y in range(y0, y1 + 1):
            px((x, y), (214, 220, 230) if y < 4 else ((120, 128, 146) if y > 5 else (168, 174, 188)))
    for x in range(53, 60):
        px((x, 4), (246, 248, 252))                                   # nervura brilhante
    px((52, 4), (70, 74, 86)); px((52, 5), (70, 74, 86))
    return s


def _fireball(phase: float) -> pygame.Surface:
    """Bola de fogo pequena em forma de cometa: nucleo branco-amarelo e linguas de chama para tras."""
    s = pygame.Surface((30, 16), pygame.SRCALPHA)
    hx, hy = 22, 8
    for i, (ln, dy) in enumerate(((13, 0), (10, -3), (10, 3), (7, -5), (7, 5))):     # linguas de chama
        ln = ln + int(2 * math.sin(phase * 40 + i * 1.7))
        for j in range(ln):
            k = j / ln
            y = hy + dy * k + math.sin(phase * 50 + j * 0.9 + i) * k * 1.2
            col = vfx._ramp(vfx.FIRE, 0.35 + 0.65 * k)
            w = 2.6 * (1 - k) + 0.6
            vfx._blob(s, hx - 3 - j, y, w, col)
    wob = math.sin(phase * 30) * 0.4
    for r, col in ((5.2 + wob, vfx.FIRE[3]), (4.2, vfx.FIRE[2]), (3.0, vfx.FIRE[1]), (1.6, vfx.FIRE[0])):
        vfx._blob(s, hx, hy, r, col)
    s.set_at((hx + 1, hy - 1), (255, 255, 255))
    return s


def _ice(phase: float) -> pygame.Surface:
    """Estilhaco de gelo facetado (4 faces de tons diferentes), com cristais menores grudados e brilho."""
    s = pygame.Surface((30, 13), pygame.SRCALPHA)
    tip, back, cy = (29, 6), (4, 6), 6
    pygame.draw.polygon(s, vfx.ICE[2], [back, (12, 1), tip])                          # face de cima (luz)
    pygame.draw.polygon(s, vfx.ICE[3], [back, (12, 11), tip])                         # face de baixo (sombra)
    pygame.draw.polygon(s, vfx.ICE[1], [(8, 6), (12, 2), (22, 5)])                    # faceta clara
    pygame.draw.polygon(s, vfx.ICE[4], [(8, 7), (12, 10), (22, 7)])                   # faceta escura
    pygame.draw.line(s, vfx.ICE[0], (12, 2), (28, 6))                                 # aresta brilhante
    pygame.draw.line(s, vfx.ICE[4], back, (12, 11))
    for (x, y, h) in ((3, 2, 3), (2, 9, 3), (6, 0, 2)):                               # cristais menores atras
        pygame.draw.polygon(s, vfx.ICE[2], [(x, y), (x + h, y + 1), (x, y + 2)])
        s.set_at((x + h - 1, y + 1), vfx.ICE[0])
    if int(phase * 16) % 2:                                                            # cintilar
        for p in ((18, 3), (18, 2), (17, 3), (19, 3), (18, 4)):
            s.set_at(p, (255, 255, 255))
    else:
        s.set_at((24, 5), (255, 255, 255))
    return s


def _orb(phase: float, pal) -> pygame.Surface:
    """Orbe pequeno: nucleo escuro com anel brilhante e duas faiscas orbitando."""
    s = pygame.Surface((14, 14), pygame.SRCALPHA)
    c = 7
    pygame.draw.circle(s, pal[3], (c, c), 5)
    pygame.draw.circle(s, pal[1], (c, c), 5, 1)
    pygame.draw.circle(s, pal[2], (c, c), 3)
    pygame.draw.circle(s, pal[3], (c, c), 1)
    s.set_at((c - 2, c - 2), pal[0]); s.set_at((c - 1, c - 3), pal[0])
    for o in (0, math.pi):
        a = phase * 18 + o
        s.set_at((int(c + math.cos(a) * 6.4), int(c + math.sin(a) * 6.4)), pal[0])
    return s


SPIT = [(240, 255, 200), (170, 230, 90), (100, 170, 50), (50, 100, 30)]


def projectile(kind: str, phase: float, angle: float, face_left: bool) -> pygame.Surface:
    """Projetil ja ampliado e girado. angle em graus (0 = horizontal, + = subindo)."""
    art = {"arrow": _arrow, "bolt": _bolt, "javelin": _javelin}.get(kind)
    if art:
        s = art()
    elif kind == "fireball":
        s = _fireball(phase)
    elif kind == "ice":
        s = _ice(phase)
    elif kind == "drain":
        s = _orb(phase, vfx.DRAIN)
    else:
        s = _orb(phase, SPIT)
    z = ART
    s = pygame.transform.scale(s, (s.get_width() * z, s.get_height() * z))
    if face_left:
        s = pygame.transform.flip(s, True, False)
    if angle and kind in ARC and ARC[kind]:
        s = pygame.transform.rotate(s, -angle if face_left else angle)
    return s


# ---------------------------------------------------------------- a cena
@dataclass
class Fighter:
    sprite_id: str
    team: str
    side: str               # "left" | "right" na tela final (aliado a direita)
    terrain_colors: tuple   # (base, detalhe) do chao
    terrain: str = "plain"  # id do terreno (fundo ilustrado, presentation/backdrops.py)


class RangedShot:
    def __init__(self, size, sprites: SpriteBank, shooter: Fighter, target: Fighter, kind: str, dist: int,
                 result: str = "hit", label: str = "", spell_vfx: str | None = None, scale: int = 4,
                 killed: bool = False):
        self.w, self.h = size
        self.killed = killed
        self.sprites, self.shooter, self.target = sprites, shooter, target
        self.kind, self.dist, self.result, self.label = kind, max(2, dist), result, label
        self.spell_vfx, self.scale = spell_vfx, scale
        self.ground_y = int(self.h * 0.62)
        self.stage_w = int(self.w * (1.0 + 0.75 * (self.dist - 1)))          # palco mais largo que a tela
        self.travel = travel_time(self.dist)
        # posicoes no palco (x de mundo): esquerda e direita
        self.x_left, self.x_right = int(self.w * 0.27), self.stage_w - int(self.w * 0.27)
        self.font = Font(44)
        self.flip_path = False                                               # (reservado: projeteis que voltam ao conjurador)

    @property
    def total(self) -> float:
        return FIRE_T + self.travel + IMPACT_T

    def _x(self, f: Fighter) -> int:
        return self.x_left if f.side == "left" else self.x_right

    def _dir(self) -> int:
        return 1 if self.shooter.side == "left" else -1

    # ---- trajetoria
    def _path(self, k: float) -> tuple[float, float, float]:
        """Posicao (mundo) e angulo do projetil em k (0 saida .. 1 alvo; >1 passou direto)."""
        d = self._dir()
        sh_y = self.ground_y + 56 - 256 * 0.55
        tg_y = self.ground_y + 56 - 256 * 0.48
        x0 = self._x(self.shooter) + d * 70
        x1 = self._x(self.target) - d * 20
        a, b = (x0, sh_y), (x1, tg_y)
        if self.flip_path:
            a, b = (x1, tg_y), (x0, sh_y)
        arc = ARC.get(self.kind, 0) * 60 * (self.dist - 1)
        x = a[0] + (b[0] - a[0]) * k
        y = a[1] + (b[1] - a[1]) * k - arc * 4 * k * (1 - k)
        if k > 1:                                                           # esquiva: segue e cai
            over = k - 1
            y = b[1] + 900 * over * over
        if self.kind in ("fireball", "ice", "drain"):
            y += math.sin(k * 14) * 5
        dy = (b[1] - a[1]) - arc * 4 * (1 - 2 * k) if k <= 1 else 1800 * (k - 1)
        dx = (b[0] - a[0]) or 1
        ang = math.degrees(math.atan2(-dy, abs(dx)))
        return x, y, ang

    def _k(self, t: float) -> float | None:
        if t < LAUNCH:
            return None
        k = (t - LAUNCH) / (FIRE_T - LAUNCH + self.travel)
        return k

    def _camera(self, t: float) -> float:
        start = 0 if self.shooter.side == "left" else self.stage_w - self.w
        end = self.stage_w - self.w - start
        k = self._k(t)
        if k is None:
            return start
        span = FIRE_T - LAUNCH + self.travel
        u = min(1.0, (t - LAUNCH) / span)
        u = u * u * (3 - 2 * u)                                              # suave: acelera e freia
        return start + (end - start) * u

    def _cam_speed(self, t: float) -> float:
        a, b = self._camera(max(0, t - 0.02)), self._camera(t)
        return abs(b - a) / 0.02

    # ---- desenho
    def _background(self, screen: pygame.Surface, cam: float, t: float) -> None:
        w, h, gy = self.w, self.h, self.ground_y
        from presentation import backdrops
        left = self.shooter if self.shooter.side == "left" else self.target
        right = self.target if left is self.shooter else self.shooter
        mid = self.stage_w / 2                     # troca de fundo no meio do palco, numa faixa de 240 px
        if backdrops.draw_scroll(screen.subsurface((0, 0, w, h)), left.terrain, right.terrain, cam,
                                 lambda x: (x + cam - mid) / 240 + 0.5):
            return
        for y in range(gy):
            k = y / gy
            pygame.draw.line(screen, (int(90 + 80 * k), int(140 + 70 * k), int(220 - 20 * k)), (0, y), (w, y))
        # colinas distantes (parallax lento)
        far = cam * 0.3
        pts = [(0, gy)]
        for x in range(0, w + 41, 40):
            wx = x + far
            pts.append((x, gy - 50 - 28 * math.sin(wx * 0.011) - 14 * math.sin(wx * 0.027)))
        pts.append((w, gy))
        pygame.draw.polygon(screen, (120, 150, 190), pts)
        mid = cam * 0.6
        pts = [(0, gy)]
        for x in range(0, w + 41, 40):
            wx = x + mid
            pts.append((x, gy - 18 - 16 * abs(math.sin(wx * 0.017))))
        pts.append((w, gy))
        pygame.draw.polygon(screen, (90, 130, 110), pts)
        # chao: mistura do terreno do atirador ao do alvo ao longo do palco
        left = self.shooter if self.shooter.side == "left" else self.target
        right = self.target if left is self.shooter else self.shooter
        for x in range(0, w, 8):
            k = min(1.0, max(0.0, (x + cam - w * 0.4) / max(1, self.stage_w - w * 0.8)))
            base = [int(a + (b - a) * k) for a, b in zip(left.terrain_colors[0], right.terrain_colors[0])]
            pygame.draw.rect(screen, base, (x, gy, 8, h - gy))
        # tufos no chao (rolam na velocidade da camera -> sensacao de deslocamento)
        for i in range(-1, w // 70 + 2):
            wx = (int(cam) // 70 + i) * 70
            x = wx - cam
            k = min(1.0, max(0.0, (wx - w * 0.4) / max(1, self.stage_w - w * 0.8)))
            det = [int(a + (b - a) * k) for a, b in zip(left.terrain_colors[1], right.terrain_colors[1])]
            r = random.Random(wx)
            yy = gy + 10 + r.randint(0, h - gy - 30)
            pygame.draw.rect(screen, det, (x, yy, 14 + r.randint(0, 12), 6))

    def _speed_lines(self, screen: pygame.Surface, t: float, intensity: float) -> None:
        if intensity <= 0.05:
            return
        layer = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        r = random.Random(int(t * 40))
        for _ in range(int(10 + 16 * intensity)):
            y = r.randint(20, self.h - 20)
            ln = r.randint(60, 220) * (0.5 + intensity)
            x = r.randint(-100, self.w)
            a = int(r.randint(70, 150) * intensity)
            pygame.draw.line(layer, (255, 255, 255, a), (x, y), (x + ln, y), r.choice((2, 2, 3)))
        screen.blit(layer, (0, 0))

    def _pose(self, who: Fighter, t: float) -> int:
        idle = POSE_BREATH if int(t * 3) % 2 else POSE_IDLE
        arrive = FIRE_T + self.travel
        if who is self.shooter:
            if self.kind in MAGIC and self.kind != "spit":
                return POSE_SPECIAL if t < arrive else idle
            if t < LAUNCH - 0.08:
                return POSE_WINDUP
            if t < LAUNCH + 0.18:
                return POSE_STRIKE
            if t < LAUNCH + 0.40:
                return POSE_FOLLOW
            return idle
        if arrive <= t < arrive + 0.45:
            return POSE_CROUCH if self.result == "miss" else POSE_HURT
        if self.killed and t >= arrive:
            return POSE_DEFEATED
        return idle

    def draw(self, screen: pygame.Surface, t: float) -> None:
        cam = self._camera(t)
        speed = self._cam_speed(t)
        self._background(screen, cam, t)
        arrive = FIRE_T + self.travel
        rects = {}
        for f in (self.shooter, self.target):
            face_left = f.side == "right"
            idx = self._pose(f, t)
            throw = throw_sprite(self.sprites, f.sprite_id)   # arremesso: 3 poses proprias (a ultima com a mao vazia)
            if (f is self.shooter and self.kind == "javelin" and idx in THROW_FRAME and throw):
                img = self.sprites.pose(throw, f.team, THROW_FRAME[idx], face_left, self.scale)
            else:
                img = self.sprites.pose(f.sprite_id, f.team, idx, face_left, self.scale)
            x = self._x(f) - cam
            off = 0
            if f is self.target and arrive <= t < arrive + 0.45:
                if self.result == "miss":
                    off = 30 * (-1 if f.side == "left" else 1)
                else:
                    off = int(5 * (1 - (t - arrive) / 0.45)) * (1 if int(t * 40) % 2 else -1)
            rect = img.get_rect(midbottom=(x + off, self.ground_y + 56))
            if rect.right < -50 or rect.left > self.w + 50:
                continue
            shadow = pygame.Surface((120, 26), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, (0, 0, 0, 90), shadow.get_rect())
            screen.blit(shadow, (x - 60, self.ground_y + 40))
            screen.blit(img, rect)
            if f is self.target and self.result != "miss" and arrive <= t < arrive + 0.12:
                white = img.copy()
                white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
                screen.blit(white, rect)
            if f is self.shooter and self.kind in MAGIC and self.kind != "spit" and t < arrive:
                col = {"fireball": vfx.FIRE[2], "ice": vfx.ICE[2], "drain": vfx.DRAIN[1]}[self.kind]
                pygame.draw.circle(screen, col, rect.center, 20 + int(30 * min(1, t / LAUNCH)), 3)
            rects[f.side] = rect

        self._speed_lines(screen, t, min(1.0, speed / (self.w * 2.2)))
        self._projectile(screen, t, cam, arrive)

        # impacto
        trect = rects.get(self.target.side)
        if trect and t >= arrive:
            k = (t - arrive) / IMPACT_T
            if self.result != "miss" and self.spell_vfx:
                idx = min(vfx.N - 1, int(min(1.0, k * 1.3) * vfx.N))
                img = vfx.frame(self.spell_vfx, idx, scale=4)
                screen.blit(img, img.get_rect(midbottom=(trect.centerx, trect.bottom + 4)))
            elif self.result != "miss" and k < 0.35:                         # faisca do impacto fisico
                cx, cy = trect.centerx + 20 * self._dir() * -1, trect.top + int(trect.h * 0.48)
                for j in range(8):
                    a = j * math.pi / 4 + 0.3
                    r0, r1 = 10 + 60 * k, 30 + 110 * k
                    pygame.draw.line(screen, (255, 250, 200), (cx + math.cos(a) * r0, cy + math.sin(a) * r0),
                                     (cx + math.cos(a) * r1, cy + math.sin(a) * r1), 4)
            color = (200, 200, 210) if self.result == "miss" else ((255, 220, 60) if self.result == "crit" else (255, 90, 80))
            text = self.label or (tr('Esquivou!') if self.result == "miss" else "")
            if text:
                surf = self.font.render(text, True, color)
                sh = self.font.render(text, True, (0, 0, 0))
                pos = surf.get_rect(midbottom=(trect.centerx, trect.top - int(20 * k)))
                screen.blit(sh, pos.move(2, 2))
                screen.blit(surf, pos)

    def _projectile(self, screen, t, cam, arrive) -> None:
        k = self._k(t)
        if k is None:
            return
        hit_end = 1.0 if self.result != "miss" else 1.45
        if k > hit_end:
            if self.kind in ("arrow", "bolt", "javelin") and self.result == "miss":
                k = hit_end                                                  # fica cravado no chao
            else:
                return
        if self.result != "miss" and k >= 1.0 and self.kind not in ("arrow", "bolt", "javelin"):
            return
        if self.result != "miss" and k >= 1.0:
            if t > arrive + 0.35:
                return
            k = 1.0                                                          # cravado no alvo
        # rastro
        span = FIRE_T - LAUNCH + self.travel
        for j in range(9, 0, -1):
            kj = k - j * 0.018 / span * 1.0
            if kj < 0:
                continue
            x, y, _ = self._path(kj)
            sx, sy = x - cam, y
            fade = 1 - j / 10
            if self.kind == "fireball":
                col = vfx._ramp(vfx.FIRE, 0.2 + 0.8 * (1 - fade))
                r = int(2 + 4 * fade)
                rr = random.Random(int(kj * 1000))
                pygame.draw.rect(screen, col, (sx - 30 * self._dir() - r + rr.randint(-5, 5), sy - r + rr.randint(-5, 5), r * 2, r * 2))
            elif self.kind == "ice":
                rr = random.Random(int(kj * 1000))
                c = vfx.ICE[1 if j % 2 else 2]
                pygame.draw.rect(screen, c, (sx - 20 * self._dir() + rr.randint(-8, 8), sy + rr.randint(-10, 10), 4, 4))
                if j % 3 == 0:
                    screen.set_at((int(sx) + rr.randint(-12, 12), int(sy) + rr.randint(-12, 12)), (255, 255, 255))
            elif self.kind in ("drain", "spit"):
                pal = vfx.DRAIN if self.kind == "drain" else SPIT
                for o in (-1, 1):
                    oy = math.sin(kj * 30 + o) * 10 * o
                    pygame.draw.rect(screen, pal[1 if j % 2 else 2], (sx - 2, sy + oy - 2, 4 * fade + 2, 4 * fade + 2))
            elif j <= 5:
                layer = pygame.Surface((24, 4), pygame.SRCALPHA)
                layer.fill((255, 255, 255, int(120 * fade)))
                screen.blit(layer, (sx - 12, sy - 2))
        x, y, ang = self._path(k)
        face_left = (self._dir() < 0) != self.flip_path
        img = projectile(self.kind, t, ang, face_left)
        if self.kind == "drain":                                             # tres orbes em onda
            for o in range(3):
                kk = k - o * 0.06
                if kk < 0:
                    continue
                xo, yo, _ = self._path(kk)
                screen.blit(img, img.get_rect(center=(xo - cam, yo + math.sin(kk * 20 + o * 2) * 16)))
            return
        screen.blit(img, img.get_rect(center=(x - cam, y)))
