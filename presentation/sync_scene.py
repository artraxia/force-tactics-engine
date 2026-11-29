"""Cena do Ataque Sincrono (tela lateral): o abridor age, o finalizador golpeia em camera lenta.

~4.6 s: nome da combinacao -> acao do abridor (magia, flecha, cura, cancao, golpe) -> golpe final com faixas de
cinema, clarao e numero de dano -> resultado (derrotado / atordoado). Mesma interface da BattleCutscene.
"""
from __future__ import annotations

from core.i18n import tr

import math
import random

import pygame

from presentation.text import Font

from presentation import ranged, vfx
from presentation.battle_cutscene import GROUND
from presentation.sfx import SFX
from presentation.sprites import (
    POSE_BREATH, POSE_DEFEATED, POSE_FOLLOW, POSE_HURT, POSE_IDLE, POSE_RUN, POSE_SPECIAL, POSE_STRIKE,
    POSE_WINDUP,
)

INTRO, OPEN_T, FINAL_T, END_T = 0.7, 1.4, 1.6, 0.9
RANGED_TYPES = {"bow": "arrow", "crossbow": "bolt"}


class SyncScene:
    def __init__(self, size, sprites, battle_map, outcome):
        self.w, self.h = size
        self.sprites, self.out = sprites, outcome
        self.t = 0.0
        self.done = False
        self.total = INTRO + OPEN_T + FINAL_T + END_T
        self.ground = int(self.h * 0.70)
        self.tx = int(self.w * 0.72)
        self.terrain = battle_map.terrain_at(outcome.target.pos).id
        base, detail = GROUND.get(self.terrain, GROUND["plain"])
        self.ground_col, self.detail_col = base, detail
        self.big = Font(50)
        self.mid = Font(32)
        o = outcome.steps[0] if outcome.steps else None
        f = outcome.steps[-1] if len(outcome.steps) > 1 else None
        self.open_step, self.fin_step = o, f
        self.sounds = [(0.1, "alert"), (INTRO + 0.5, "cast" if o and o.kind in ("spell", "heal", "song", "drain") else "swing_blade"),
                       (INTRO + 0.9, "hit" if o and o.amount else "heal"), (INTRO + OPEN_T + 0.7, "swing_heavy"),
                       (INTRO + OPEN_T + 1.0, "crit"), (INTRO + OPEN_T + FINAL_T + 0.1, "kill" if outcome.killed else "hit")]
        if o and o.kind == "song":            # Cancao de Guerra: a bardo canta o Rosc Catha na abertura
            self.sounds = [(0.1, "alert"), (INTRO + 0.15, "song")] + self.sounds[3:]

    # ---------- interface da BattleCutscene ----------
    @property
    def results_at(self) -> float:
        return self.total - 0.02

    def skip(self) -> None:
        self.done = True

    def play_summary(self) -> None:
        SFX.play("crit")

    def update(self, dt: float) -> None:
        prev = self.t
        self.t += dt
        for when, name in self.sounds:
            if prev < when <= self.t:
                SFX.play(name)
        if self.t >= self.total:
            self.done = True

    # ---------- desenho ----------
    def _bg(self, screen, shake=0):
        from presentation import backdrops
        img = backdrops.image(self.terrain, (self.w, self.h))
        if img is not None:
            screen.blit(img, (0, shake))
            return
        for y in range(self.ground):
            k = y / self.ground
            pygame.draw.line(screen, (int(60 + 70 * k), int(80 + 70 * k), int(140 + 40 * k)), (0, y), (self.w, y))
        pygame.draw.rect(screen, self.ground_col, (0, self.ground + shake, self.w, self.h - self.ground))
        r = random.Random(4)
        for _ in range(30):
            pygame.draw.rect(screen, self.detail_col, (r.randint(0, self.w), r.randint(self.ground + 8, self.h), 10, 4))

    def _unit(self, screen, unit, pose, x, flip, team, alpha=255, flash=False, dy=0):
        sid = self.sprites.id_for(unit.character)
        img = self.sprites.pose(sid, team, pose, flip, 4)
        rect = img.get_rect(midbottom=(x, self.ground + 30 + dy))
        if alpha < 255:
            img = img.copy(); img.set_alpha(alpha)
        screen.blit(img, rect)
        if flash:
            white = img.copy(); white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX); screen.blit(white, rect)
        return rect

    def _target(self, screen, pose=POSE_IDLE, shake=0, flash=False, alpha=255):
        u = self.out.target
        return self._unit(screen, u, pose, self.tx + shake, True, u.team, alpha, flash)

    def _front(self) -> int:
        img = self.sprites.pose(self.sprites.id_for(self.out.target.character), self.out.target.team, POSE_IDLE, True, 4)
        left = img.get_rect(midbottom=(self.tx, 0)).left
        return left + img.get_bounding_rect().left

    def _text(self, screen, text, y, font=None, color=(255, 230, 140)):
        font = font or self.big
        s = font.render(text, True, color); sh = font.render(text, True, (0, 0, 0))
        r = s.get_rect(center=(self.w // 2, y)); screen.blit(sh, r.move(3, 3)); screen.blit(s, r)

    def _number(self, screen, rect, amount, k, crit=False):
        if not amount:
            return
        txt = f"{amount}" + (tr('  CRITICO!') if crit else "")
        s = self.mid.render(txt, True, (255, 220, 60) if crit else (255, 90, 80))
        screen.blit(s, s.get_rect(center=(rect.centerx, rect.top - 10 - int(30 * k))))

    def draw(self, screen: pygame.Surface) -> None:
        t = self.t
        out = self.out
        if t < INTRO:
            self._bg(screen)
            self._target(screen, POSE_BREATH if int(t * 3) % 2 else POSE_IDLE)
            k = min(1, t / 0.3)
            band = pygame.Surface((self.w, 90), pygame.SRCALPHA); band.fill((0, 0, 0, 170))
            screen.blit(band, (int((1 - k) * -self.w), int(self.h * 0.12)))
            foe = out.opener.team == "enemy"
            self._text(screen, tr('ATAQUE SINCRONO INIMIGO!') if foe else tr('ATAQUE SINCRONO!'), int(self.h * 0.16) - 12,
                       self.mid, (255, 120, 100) if foe else (180, 220, 255))
            self._text(screen, out.combo.name, int(self.h * 0.16) + 20)
            return
        t -= INTRO
        if t < OPEN_T:
            return self._draw_opener(screen, t)
        t -= OPEN_T
        if t < FINAL_T:
            return self._draw_finisher(screen, t)
        self._draw_end(screen, t - FINAL_T)

    def _draw_opener(self, screen, t):
        out, st = self.out, self.open_step
        self._bg(screen)
        hit_at = 0.85
        hurt = st and st.amount and hit_at <= t < hit_at + 0.4
        trect = self._target(screen, POSE_HURT if hurt else POSE_IDLE, int(6 * math.sin(t * 60)) if hurt else 0, hurt and t < hit_at + 0.1)
        opener = out.opener
        w = opener.character.weapon
        kind = st.kind if st else "strike"
        if kind == "strike" and w is not None and w.type not in RANGED_TYPES:     # corpo a corpo: corre ate o alvo
            x = int(-self.w * 0.15 + (self._front() - 70 + self.w * 0.15) * min(1, t / 0.4))
            pose = POSE_RUN if t < 0.4 else (POSE_WINDUP if t < hit_at - 0.1 else (POSE_STRIKE if t < hit_at + 0.3 else POSE_FOLLOW))
        else:
            x = int(self.w * 0.22)
            if kind == "strike":
                pose = POSE_WINDUP if t < hit_at - 0.35 else (POSE_STRIKE if t < hit_at + 0.2 else POSE_FOLLOW)
            else:
                pose = POSE_SPECIAL if t < hit_at + 0.4 else POSE_IDLE
        orect = self._unit(screen, opener, pose, x, False, opener.team)
        if kind == "strike" and w is not None and w.type in RANGED_TYPES and hit_at - 0.35 < t < hit_at:
            k = (t - (hit_at - 0.35)) / 0.35
            img = ranged.projectile(RANGED_TYPES[w.type], t, 0, False)
            screen.blit(img, img.get_rect(center=(orect.right - 40 + (trect.centerx - orect.right + 40) * k, orect.top + orect.h * 0.45)))
        if kind in ("spell", "drain") and t >= hit_at - 0.2:
            effect = "drain_hit" if out.combo.opener_kind == "drain" else "fire"
            idx = min(vfx.N - 1, int((t - hit_at + 0.2) / 0.55 * vfx.N))
            img = vfx.frame(effect, max(0, idx), scale=4)
            screen.blit(img, img.get_rect(midbottom=(trect.centerx, trect.bottom + 4)))
            if out.combo.lifesteal_to_finisher and t > hit_at + 0.1:     # energia voltando ao parceiro
                k = min(1, (t - hit_at - 0.1) / 0.4)
                for j in range(6):
                    px = trect.centerx + (orect.centerx - 180 - trect.centerx) * (k - j * 0.05)
                    pygame.draw.circle(screen, (190, 120, 255), (int(px), int(trect.centery - 30 + 20 * math.sin(j + t * 10))), 6)
        if kind in ("heal", "song") and t >= 0.3:
            r = random.Random(int(t * 10))
            for _ in range(14):
                c = (255, 240, 150) if kind == "heal" else (255, 220, 90)
                pygame.draw.rect(screen, c, (orect.centerx + r.randint(-90, 140), orect.top + r.randint(-20, 120), 5, 5))
            label = tr('Bencao!') if kind == "heal" else tr('Cancao de Guerra!')
            self._text(screen, label, int(self.h * 0.14), self.mid, (255, 240, 170))
        if st and st.amount and kind not in ("heal",) and t >= hit_at:
            self._number(screen, trect, st.amount, (t - hit_at), st.crit)
        if st and st.kind == "strike" and not st.hit and t >= hit_at:
            self._text(screen, tr('Errou!'), trect.top - 20, self.mid, (200, 200, 210))
        if out.stunned and t >= hit_at:
            self._text(screen, tr('ATORDOADO!'), int(self.h * 0.22), self.mid, (200, 220, 255))
        self._text(screen, opener.name, int(self.h * 0.92), self.mid, (230, 230, 240))

    def _draw_finisher(self, screen, t):
        out, st = self.out, self.fin_step
        hit_at = 0.95
        shake = int(10 * math.sin(t * 70)) if hit_at <= t < hit_at + 0.3 else 0
        self._bg(screen, shake // 3)
        trect = self._target(screen, POSE_HURT if t >= hit_at else POSE_IDLE, shake, hit_at <= t < hit_at + 0.12)
        fin = out.finisher
        w = fin.character.weapon
        ranged_fin = w is not None and w.type in RANGED_TYPES
        if ranged_fin:
            x = int(self.w * 0.24)
            pose = POSE_WINDUP if t < hit_at - 0.2 else (POSE_STRIKE if t < hit_at + 0.3 else POSE_FOLLOW)
        else:
            x = int(-self.w * 0.15 + (self._front() - 70 + self.w * 0.15) * min(1, t / 0.4))
            pose = POSE_RUN if t < 0.4 else (POSE_WINDUP if t < hit_at else (POSE_STRIKE if t < hit_at + 0.35 else POSE_FOLLOW))
        if hit_at - 0.5 < t < hit_at:                       # camera lenta: faixas de cinema
            bar = int(40 * min(1, (t - hit_at + 0.5) / 0.2))
            pygame.draw.rect(screen, (0, 0, 0), (0, 0, self.w, bar)); pygame.draw.rect(screen, (0, 0, 0), (0, self.h - bar, self.w, bar))
        frect = self._unit(screen, fin, pose, x, False, fin.team)
        if ranged_fin and hit_at - 0.2 < t < hit_at:
            k = (t - hit_at + 0.2) / 0.2
            img = ranged.projectile(RANGED_TYPES[w.type], t, 0, False)
            screen.blit(img, img.get_rect(center=(frect.right - 40 + (trect.centerx - frect.right + 40) * k, frect.top + frect.h * 0.45)))
        if hit_at <= t < hit_at + 0.3:                       # clarao
            f = pygame.Surface((self.w, self.h), pygame.SRCALPHA); f.fill((255, 255, 255, int(220 * (1 - (t - hit_at) / 0.3))))
            screen.blit(f, (0, 0))
        if st and t >= hit_at:
            self._number(screen, trect, st.amount, t - hit_at, st.crit)
        if t < hit_at:
            self._text(screen, f"{fin.name}: {out.combo.name}!", int(self.h * 0.12), self.mid, (255, 240, 180))
        for u, hp in out.healed.items():
            if u is fin and t < 0.6:
                s = self.mid.render(f"+{hp}", True, (120, 230, 120)); screen.blit(s, s.get_rect(center=(frect.centerx, frect.top)))

    def _draw_end(self, screen, t):
        out = self.out
        self._bg(screen)
        if out.killed:
            self._target(screen, POSE_DEFEATED, alpha=int(255 * max(0, 1 - t / END_T)))
            self._text(screen, tr('{name} foi derrotado!', name=out.target.name), int(self.h * 0.16))
        else:
            self._target(screen, POSE_IDLE)
            total = sum(s.amount for s in out.steps if s.kind in ("spell", "strike"))
            self._text(screen, tr('{total} de dano no total', total=total), int(self.h * 0.16), self.mid)
            if out.stunned:
                self._text(screen, tr('ATORDOADO: perde o proximo turno'), int(self.h * 0.22), self.mid, (200, 220, 255))
