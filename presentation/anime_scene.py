"""Cena de vitoria em estilo anime (motion comic): quadros-chave ilustrados animados por codigo.

assets/boss_art/<chefe>/k1_charge.png ... k6_fall.png (16:9) + assets/boss_art/<chefe>.png (ilustracao final).
Cada tomada tem duracao, movimento de camera (pan/zoom), tremor e efeitos de anime: linhas de velocidade,
quadro de impacto em preto e branco, clarao, recorte diagonal ("cut-in") do rosto do heroi, poeira e brilhos.
Z/Enter pula.
"""
from __future__ import annotations

from core.i18n import tr

import math
import random
from pathlib import Path

import pygame

from presentation.text import Font

ART = Path(__file__).resolve().parent.parent / "assets" / "boss_art"
# (quadro, duracao, zoom inicial, zoom final, pan x inicial, pan x final, efeitos)
SHOTS = [
    ("k1_charge", 1.2, 1.10, 1.18, 0.0, 1.0, {"speed": "h"}),
    ("k2_roar", 1.0, 1.05, 1.25, 0.5, 0.5, {"shake": 7, "tint": (255, 40, 20)}),
    ("k3_cutin", 1.0, 1.0, 1.06, 0.3, 0.6, {"cutin": True, "glint": True}),
    ("k4_leap", 1.1, 1.20, 1.05, 0.5, 0.5, {"speed": "radial"}),
    ("k5_impact", 0.9, 1.15, 1.22, 0.5, 0.5, {"impact": True, "shake": 10}),
    ("k6_fall", 1.4, 1.0, 1.10, 0.4, 0.6, {"dust": True}),
]
FINAL_T = 2.0


def has_anime(boss_class: str) -> bool:
    """O chefe tem os 6 quadros-chave em assets/boss_art/<chefe>/?"""
    return all((ART / boss_class / f"{s[0]}.png").exists() for s in SHOTS)


class AnimeVictoryScene:
    def __init__(self, size, boss_class: str, boss_name: str, fall_text: str = tr('caiu!')):
        self.w, self.h = size
        folder = ART / boss_class
        self.frames = [pygame.image.load(str(folder / f"{s[0]}.png")).convert() for s in SHOTS]
        final = ART / f"{boss_class}.png"
        self.final = pygame.image.load(str(final)).convert() if final.exists() else None
        self.boss_name, self.fall_text = boss_name, fall_text
        self.starts = []
        t = 0.0
        for s in SHOTS:
            self.starts.append(t)
            t += s[1]
        self.t_final = t
        self.total = t + (FINAL_T if self.final is not None else 0)
        self.t = 0.0
        self.done = False
        self.request: str | None = None
        self.big = Font(60)
        self.mid = Font(34)
        self._cache: dict = {}
        cues = {"k1_charge": (0.05, "swing_heavy"), "k2_roar": (0.05, "alert"), "k3_cutin": (0.1, "cursor"),
                "k4_leap": (0.2, "swing_blade"), "k5_impact": (0.0, "crit"), "k6_fall": (0.1, "kill")}
        self.sounds = [(st + cues[shot[0]][0], cues[shot[0]][1]) for st, shot in zip(self.starts, SHOTS) if shot[0] in cues]
        self.sounds.append((self.t_final + 0.05, "level_up"))

    # ---------- ciclo ----------
    def skip(self) -> None:
        self.done = True

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_z, pygame.K_RETURN, pygame.K_SPACE):
            self.skip()

    def update(self, dt: float) -> None:
        from presentation.sfx import SFX
        prev = self.t
        self.t += dt
        for when, name in self.sounds:
            if prev < when <= self.t:
                SFX.play(name)
        if self.t >= self.total:
            self.done = True
        if self.done and self.request is None:
            self.request = "boss_done"

    # ---------- desenho ----------
    def _scaled(self, img, zoom, key):
        k = (key, round(zoom, 3))
        if k not in self._cache:
            w = int(self.w * zoom)
            h = int(w * img.get_height() / img.get_width())
            self._cache = {kk: v for kk, v in self._cache.items() if kk[0] == key} if len(self._cache) > 40 else self._cache
            self._cache[k] = pygame.transform.smoothscale(img, (w, h))
        return self._cache[k]

    def _blit_shot(self, screen, img, zoom, pan, key, shake=0, letterbox=True):
        sc = self._scaled(img, zoom, key)
        view_h = int(self.w * 9 / 16) if letterbox else self.h
        top = (self.h - view_h) // 2
        x = -(sc.get_width() - self.w) * pan
        y = top - (sc.get_height() - view_h) / 2
        if shake:
            x += random.randint(-shake, shake); y += random.randint(-shake, shake)
        screen.fill((0, 0, 0))
        clip = screen.get_clip()
        screen.set_clip(pygame.Rect(0, top, self.w, view_h))
        screen.blit(sc, (x, y))
        screen.set_clip(clip)
        return pygame.Rect(0, top, self.w, view_h)

    def _speed_lines(self, screen, area, mode, k):
        layer = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        r = random.Random(int(self.t * 30))
        if mode == "h":
            for _ in range(26):
                y = r.randint(area.top, area.bottom)
                x = r.randint(-200, self.w); ln = r.randint(80, 260)
                pygame.draw.line(layer, (255, 255, 255, r.randint(90, 170)), (x, y), (x + ln, y), r.choice((2, 3)))
        else:                                                     # radial (foco no centro)
            cx, cy = self.w // 2, area.centery
            for _ in range(40):
                a = r.uniform(0, math.tau); r0 = r.uniform(140, 220); r1 = r0 + r.uniform(120, 300)
                pygame.draw.line(layer, (255, 255, 255, r.randint(80, 160)),
                                 (cx + math.cos(a) * r0, cy + math.sin(a) * r0), (cx + math.cos(a) * r1, cy + math.sin(a) * r1), 2)
        clip = screen.get_clip(); screen.set_clip(area)
        screen.blit(layer, (0, 0))
        screen.set_clip(clip)

    def draw(self, screen: pygame.Surface) -> None:
        t = self.t
        if t >= self.t_final and self.final is not None:
            return self._draw_final(screen, t - self.t_final)
        i = max(j for j, s in enumerate(self.starts) if s <= t)
        name, dur, z0, z1, p0, p1, fx = SHOTS[i]
        k = min(1.0, (t - self.starts[i]) / dur)
        ease = k * k * (3 - 2 * k)
        zoom, pan = z0 + (z1 - z0) * ease, p0 + (p1 - p0) * ease
        shake = int(fx.get("shake", 0) * max(0, 1 - k * 1.5))
        if fx.get("cutin"):                                       # rugido escurecido ao fundo + faixa diagonal
            area = self._blit_shot(screen, self.frames[1], 1.25, 0.5, "bg2")
            dark = pygame.Surface((self.w, self.h), pygame.SRCALPHA); dark.fill((0, 0, 0, 150)); screen.blit(dark, (0, 0))
            band_h = int(area.h * 0.55)
            slide = int((1 - min(1, k / 0.18)) * self.w)
            cut = self._scaled(self.frames[2], zoom, "cut")
            band = pygame.Surface((self.w, band_h)); band.blit(cut, (-(cut.get_width() - self.w) * pan, -(cut.get_height() - band_h) / 2))
            poly_mask = pygame.Surface((self.w, band_h), pygame.SRCALPHA)
            pygame.draw.polygon(poly_mask, (255, 255, 255, 255), [(40, 0), (self.w, 0), (self.w - 40, band_h), (0, band_h)])
            band = band.convert_alpha(); band.blit(poly_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            y = area.centery - band_h // 2
            screen.blit(band, (slide, y))
            pygame.draw.line(screen, (255, 255, 255), (slide + 40, y), (slide + self.w, y), 4)
            pygame.draw.line(screen, (255, 255, 255), (slide, y + band_h), (slide + self.w - 40, y + band_h), 4)
            if 0.35 < k < 0.6:                                    # brilho na lamina
                gx, gy = int(self.w * 0.62), y + band_h // 2
                s = int(30 * math.sin((k - 0.35) / 0.25 * math.pi))
                pygame.draw.line(screen, (255, 255, 255), (gx - s, gy), (gx + s, gy), 3)
                pygame.draw.line(screen, (255, 255, 255), (gx, gy - s), (gx, gy + s), 3)
            return
        area = self._blit_shot(screen, self.frames[i], zoom, pan, name, shake)
        if fx.get("tint") and k < 0.5:
            f = pygame.Surface((self.w, self.h), pygame.SRCALPHA); f.fill((*fx["tint"], int(90 * (1 - k * 2)))); screen.blit(f, (0, 0))
        if fx.get("speed"):
            self._speed_lines(screen, area, fx["speed"], k)
        if fx.get("impact"):
            if k < 0.08:                                         # clarao branco (so dentro do quadro)
                screen.fill((255, 255, 255), area)
            elif k < 0.2:                                        # quadro de impacto: negativo em preto e branco
                sub = screen.subsurface(area)
                arr = pygame.surfarray.pixels3d(sub)
                g = (arr.mean(axis=2) > 110) * 255
                arr[..., 0] = arr[..., 1] = arr[..., 2] = 255 - g
                del arr
        if fx.get("dust"):                                      # poeira subindo do orc (translucida, marrom)
            r = random.Random(5)
            layer = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
            for _ in range(45):
                x0 = r.uniform(0.62, 0.92) * self.w; life = r.uniform(0.6, 1.0); kk = min(1, k / life)
                x = x0 + r.uniform(-90, 90) * kk; y = area.bottom - 40 - r.uniform(30, 170) * kk
                rad = int(r.uniform(6, 14) * (0.6 + kk))
                pygame.draw.circle(layer, (120, 95, 70, int(110 * (1 - kk))), (int(x), int(y)), rad)
            clip = screen.get_clip(); screen.set_clip(area); screen.blit(layer, (0, 0)); screen.set_clip(clip)
            if k > 0.35:
                self._text(screen, f"{self.boss_name} {self.fall_text}", area.top - 40)

    def _text(self, screen, text, y, font=None, color=(255, 230, 140)):
        font = font or self.big
        s = font.render(text, True, color); sh = font.render(text, True, (0, 0, 0))
        r = s.get_rect(center=(self.w // 2, max(30, y)))
        screen.blit(sh, r.move(3, 3)); screen.blit(s, r)

    def _draw_final(self, screen, ft):
        k = ft / FINAL_T
        zoom = 1.12 - 0.12 * k
        sc = self._scaled(self.final, zoom, "final")
        sc_h = sc.get_height()
        if sc_h < self.h:
            sc = pygame.transform.smoothscale(self.final, (int(self.h * self.final.get_width() / self.final.get_height() * zoom),
                                                            int(self.h * zoom)))
        screen.fill((0, 0, 0))
        screen.blit(sc, (-(sc.get_width() - self.w) * (0.3 + 0.4 * k), -(sc.get_height() - self.h) / 2))
        if ft < 0.3:
            f = pygame.Surface((self.w, self.h), pygame.SRCALPHA); f.fill((255, 255, 255, int(255 * (1 - ft / 0.3)))); screen.blit(f, (0, 0))
        band = pygame.Surface((self.w, 86), pygame.SRCALPHA); band.fill((0, 0, 0, 150)); screen.blit(band, (0, int(self.h * 0.06)))
        self._text(screen, tr('VITORIA!'), int(self.h * 0.11), color=(255, 220, 90))
        self._text(screen, f"{self.boss_name} {self.fall_text}", int(self.h * 0.17), self.mid, (240, 240, 240))
