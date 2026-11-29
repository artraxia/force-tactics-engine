"""Tela lateral das magias de suporte: cura, reforco (buff) e ressurreicao (e a Pena da Fenix).

Quem conjura fica do lado do seu time (aliado a direita, inimigo a esquerda) e o aliado alvo do outro lado, de
frente, com as cores normais do time. Em si mesmo (Ibuki, Foco Total, Voar...) so o conjurador aparece, no centro.
Varios alvos: o efeito cai em um de cada vez, com o mesmo corte de velocidade das magias de dano, sem conjurar de novo.

Mesma interface da BattleCutscene: update/draw/skip/play_summary, t, total, done e results_at.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

import pygame

from core.i18n import tr
from presentation import vfx
from presentation.hud import COLORS
from presentation.sfx import SFX
from presentation.sprites import POSE_BREATH, POSE_DEFEATED, POSE_IDLE, POSE_SPECIAL, SpriteBank
from presentation.text import Font

INTRO = 0.35
CAST = 0.45          # preparo do conjurador (so no primeiro alvo)
EFFECT = 0.9         # efeito caindo no alvo (HP enchendo / halo)
PAUSE = 0.3
DASH = 0.42          # corte de velocidade ate o proximo alvo
OUTRO = 0.4
SCALE = 4
HALO = {"defense": (110, 160, 255), "agility": (110, 230, 140), "attack": (255, 110, 90), "focus": (255, 255, 255),
        "flight": (200, 235, 255), "reflect": (225, 225, 240), "stealth": (160, 160, 180), "mov": (110, 230, 140),
        "chant": (120, 240, 160)}
CHANTS = {"song", "bard_dance", "healing_chant"}   # cantos da bardo: tocam quando ela conjura (tools/chant16.py)


@dataclass
class SupportBeat:
    target: object           # BattleUnit
    kind: str                # "heal" | "revive" | "buff"
    hp_before: int
    hp_after: int
    label: str               # "+18", "+30% DEF  3 turnos", "Volta a luta!"...
    color: tuple
    vfx: str | None = None   # efeito sobre o alvo (presentation/vfx.py)
    stat: str = ""           # buff: atributo (cor do halo; "flight" levanta o alvo)
    sound: str = "heal"


class SupportScene:
    def __init__(self, screen_size, hud, sprites: SpriteBank, battle_map, caster, beats: list[SupportBeat],
                 title: str):
        self.w, self.h = screen_size
        self.hud, self.sprites, self.map = hud, sprites, battle_map
        self.caster = caster
        self.title = title
        self.big = Font(44)
        # o proprio conjurador primeiro (o efeito cai nele durante o preparo), depois os outros alvos
        self.beats = sorted(beats, key=lambda b: b.target is not caster)
        self.solo = all(b.target is caster for b in self.beats)
        self.caster_side = "right" if caster.team == "ally" else "left"
        self.other_side = "left" if self.caster_side == "right" else "right"
        self._hp = {caster: float(caster.character.hp)}
        for b in self.beats:
            self._hp[b.target] = float(b.hp_before)
        # linha do tempo: (inicio do corte ou None, inicio do efeito) por alvo
        self.times: list[tuple[float | None, float]] = []
        t, prev_other = INTRO + CAST, None
        for b in self.beats:
            dash = None
            if b.target is not caster and prev_other is not None:
                dash, t = t, t + DASH
            self.times.append((dash, t))
            t += EFFECT + PAUSE
            if b.target is not caster:
                prev_other = b.target
        self.total = t + OUTRO
        self.t = 0.0
        self.done = False
        chant = next((b.sound for b in self.beats if b.sound in CHANTS), None)
        if chant:                                   # canto: comeca junto com a conjuracao e cobre o efeito
            self.sounds = [(INTRO, chant)]
        else:
            self.sounds = [(INTRO, "cast")] + [(eff + 0.1, b.sound) for b, (_, eff) in zip(self.beats, self.times)]

    # ---------- interface ----------
    @property
    def results_at(self) -> float:
        return self.total - OUTRO

    def skip(self) -> None:
        self.done = True

    def play_summary(self) -> None:
        SFX.play(self.beats[0].sound if self.beats else "heal")

    def update(self, dt: float) -> None:
        prev, self.t = self.t, self.t + dt
        for when, name in self.sounds:
            if prev < when <= self.t:
                SFX.play(name)
        for b, (_, eff) in zip(self.beats, self.times):
            k = max(0.0, min(1.0, (self.t - eff) / (EFFECT * 0.8)))
            if self.t >= eff:
                self._hp[b.target] = b.hp_before + (b.hp_after - b.hp_before) * k
        if self.t >= self.total:
            self.done = True

    # ---------- estado ----------
    def _target_unit(self):
        """Aliado mostrado do outro lado agora (troca no meio do corte)."""
        unit = None
        for b, (dash, eff) in zip(self.beats, self.times):
            if b.target is self.caster:
                continue
            if unit is None or dash is None or self.t >= dash + DASH / 2:
                unit = b.target
            else:
                break
        return unit

    def _current(self):
        """(indice, tempo desde o inicio do efeito) do alvo da vez, ou None."""
        cur = None
        for i, (_, eff) in enumerate(self.times):
            if self.t >= eff - 0.12:
                cur = (i, self.t - eff)
        return cur

    def _dash(self):
        for dash, _ in self.times:
            if dash is not None and dash <= self.t < dash + DASH:
                return (self.t - dash) / DASH
        return None

    # ---------- desenho ----------
    def draw(self, screen: pygame.Surface) -> None:
        w, h = self.w, self.h
        ground_y = int(h * 0.62)
        other = self._target_unit()
        dash_u = self._dash()
        self._background(screen, other, dash_u, ground_y)
        slide = min(1.0, self.t / INTRO)
        cur = self._current()
        idle = POSE_BREATH if int(self.t * 3) % 2 else POSE_IDLE
        last_effect_end = self.times[-1][1] + EFFECT if self.times else 0
        rects = {}
        # conjurador
        cx = int(w * (0.5 if self.solo else (0.73 if self.caster_side == "right" else 0.27)))
        cx += int((1 - slide) * (w * 0.4 if self.caster_side == "right" else -w * 0.4))
        pose = POSE_SPECIAL if INTRO <= self.t < last_effect_end else idle
        rects[self.caster] = self._fighter(screen, self.caster, pose, cx, ground_y,
                                           face_left=self.caster.team == "ally" if self.solo else self.caster_side == "right")
        if INTRO <= self.t < INTRO + CAST + 0.3:            # aura de conjuracao
            k = (self.t - INTRO) / (CAST + 0.3)
            pygame.draw.circle(screen, (255, 230, 150), rects[self.caster].center, 20 + int(40 * k), 3)
        # aliado alvo
        if other is not None and not self.solo:
            tx = int(w * (0.27 if self.other_side == "left" else 0.73))
            tx += int((1 - slide) * (-w * 0.4 if self.other_side == "left" else w * 0.4))
            alpha, off = 255, 0
            if dash_u is not None:                           # o anterior fica para tras; o proximo chega pela borda
                inward = 1 if self.other_side == "left" else -1
                if dash_u < 0.5:
                    off = int(w * 0.08 * dash_u / 0.5) * inward
                    alpha = int(255 * max(0.0, 1 - dash_u / 0.35))
                else:
                    off = -int(w * 0.6 * (1 - (dash_u - 0.5) / 0.5) ** 2) * inward
            beat = next((b for b in self.beats if b.target is other), None)
            eff = next((e for b, (_, e) in zip(self.beats, self.times) if b.target is other), 0)
            pose = idle
            if beat is not None and beat.kind == "revive":    # caido ate a luz o levantar
                if self.t < eff + EFFECT * 0.5:
                    pose, alpha = POSE_DEFEATED, min(alpha, 150)
            rects[other] = self._fighter(screen, other, pose, tx + off, ground_y,
                                         face_left=self.other_side == "right", alpha=alpha, beat=beat, eff=eff)
        if cur is not None:
            i, bt = cur
            b = self.beats[i]
            rect = rects.get(b.target)
            if rect is not None:
                self._effect(screen, b, rect, bt)
        if dash_u is not None:
            _speed_lines(screen, self.t, math.sin(math.pi * dash_u))
        self._title(screen)
        self._status(screen, self.caster, self.caster_side if not self.solo else "right")
        if other is not None and not self.solo:
            self._status(screen, other, self.other_side)

    def _background(self, screen, other, dash_u, ground_y) -> None:
        from presentation import backdrops
        w, h = self.w, self.h
        mine = self.map.terrain_at(self.caster.pos).id
        theirs = self.map.terrain_at(other.pos).id if other is not None else mine
        left, right = (theirs, mine) if self.caster_side == "right" else (mine, theirs)
        sub = screen.subsurface((0, 0, w, h))
        if dash_u is not None:
            ease = dash_u * dash_u * (3 - 2 * dash_u)
            cam = ease * w * 1.6 * (-1 if self.other_side == "left" else 1)
            if backdrops.draw_scroll(sub, left, right, cam, lambda x: max(0.0, min(1.0, (x - w / 2) / 120 + 0.5))):
                return
        if backdrops.draw_split(sub, left, right):
            return
        for y in range(ground_y):
            k = y / ground_y
            pygame.draw.line(screen, (int(90 + 80 * k), int(140 + 70 * k), int(220 - 20 * k)), (0, y), (w, y))
        pygame.draw.rect(screen, (96, 168, 80), (0, ground_y, w, h - ground_y))

    def _fighter(self, screen, unit, pose, x, ground_y, face_left, alpha=255, beat=None, eff=0.0) -> pygame.Rect:
        from core.combat.flight import airborne
        img = self.sprites.pose(self.sprites.id_for(unit.character), unit.team, pose, face_left, SCALE)
        flying = airborne(unit) and pose != POSE_DEFEATED
        lift = 30 + int(5 * math.sin(self.t * 3)) if flying else 0
        if beat is None:
            beat = next((b for b in self.beats if b.target is unit), None)
            eff = next((e for b, (_, e) in zip(self.beats, self.times) if b.target is unit), 0)
        if beat is not None and beat.stat == "flight":           # Voar: sobe durante o efeito
            k = max(0.0, min(1.0, (self.t - eff) / (EFFECT * 0.6)))
            lift = int(lift * k)
        sw, sh, sa = (84, 18, 60) if lift else (120, 26, 90)
        shadow = pygame.Surface((sw, sh), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, sa if alpha >= 255 else sa // 2), shadow.get_rect())
        screen.blit(shadow, (x - sw // 2, ground_y + 40 + (26 - sh) // 2))
        rect = img.get_rect(midbottom=(x, ground_y + 56 - lift))
        if alpha < 255:
            img = img.copy()
            img.set_alpha(alpha)
        screen.blit(img, rect)
        return rect

    def _effect(self, screen, b: SupportBeat, rect: pygame.Rect, bt: float) -> None:
        k = bt / EFFECT
        if b.kind == "buff":                                     # halo da cor do reforco, pulsando
            color = HALO.get(b.stat, (255, 230, 150))
            if 0 <= k <= 1.2:
                layer = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
                for j in range(3):
                    r = int(rect.h * 0.35 + 40 * ((k * 1.5 + j / 3) % 1))
                    a = int(160 * (1 - ((k * 1.5 + j / 3) % 1)))
                    pygame.draw.ellipse(layer, (*color, a), pygame.Rect(0, 0, r * 2, int(r * 2.3)).move(
                        rect.centerx - r, rect.centery - int(r * 1.15)), 4)
                screen.blit(layer, (0, 0))
        if b.vfx and 0 <= k <= 1:
            idx = min(vfx.N - 1, int(k * vfx.N))
            img = vfx.frame(b.vfx, idx, scale=SCALE)
            screen.blit(img, img.get_rect(midbottom=(rect.centerx, rect.bottom + 4)))
        if bt >= 0.1:
            kk = min(1.0, (bt - 0.1) / (EFFECT + PAUSE))
            surf = self.big.render(b.label, True, b.color)
            shadow = self.big.render(b.label, True, (0, 0, 0))
            pos = surf.get_rect(midbottom=(rect.centerx, rect.top - int(20 * kk)))
            pos.clamp_ip(screen.get_rect().inflate(-16, -16))
            screen.blit(shadow, pos.move(2, 2))
            screen.blit(surf, pos)

    def _title(self, screen) -> None:
        surf = self.hud.title.render(self.title, True, COLORS["text"])
        box = surf.get_rect(midtop=(self.w // 2, 14)).inflate(24, 14)
        self.hud.box(screen, box)
        screen.blit(surf, surf.get_rect(center=box.center))

    def _status(self, screen, unit, side) -> None:
        ch = unit.character
        x = 16 if side == "left" else self.w - 16 - 260
        box = pygame.Rect(x, self.h - 84, 260, 68)
        self.hud.box(screen, box)
        self.hud.text(screen, tr('{name}  {name2} Nv {level}', name=ch.name, name2=ch.char_class.name, level=ch.level),
                      (box.x + 12, box.y + 10))
        hp = max(0, round(self._hp.get(unit, ch.hp)))
        self.hud.text(screen, tr('HP {hp}/{max_hp}', hp=hp, max_hp=ch.stats.max_hp), (box.x + 12, box.y + 36))
        self.hud.bar(screen, pygame.Rect(box.x + 110, box.y + 40, 136, 10), hp / max(1, ch.stats.max_hp), COLORS["hp"])


def _speed_lines(screen: pygame.Surface, t: float, intensity: float) -> None:
    if intensity <= 0.05:
        return
    w, h = screen.get_size()
    layer = pygame.Surface((w, h), pygame.SRCALPHA)
    r = random.Random(int(t * 40))
    for _ in range(int(14 + 22 * intensity)):
        y = r.randint(20, h - 20)
        ln = r.randint(80, 260) * (0.5 + intensity)
        x = r.randint(-100, w)
        pygame.draw.line(layer, (255, 255, 255, int(r.randint(80, 170) * intensity)), (x, y), (x + ln, y), 2)
    screen.blit(layer, (0, 0))
