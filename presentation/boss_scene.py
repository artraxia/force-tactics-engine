"""Cena de vitoria contra um chefe: o grupo que lutou derrota o chefe numa sequencia de acao (so codigo).

Tempos (segundos):
  ameaca   0.0 - INTRO      chefe grande, pose especial, tremor, nome
  ataques  INTRO - ...      cada heroi entra correndo e golpeia no estilo dele (corpo a corpo, flecha, magia)
  golpe    lider em camera lenta, clarao branco e congelamento
  queda    chefe cai com o efeito exclusivo dele (poeira, folhas, fumaca, areia, fogo)
  vitoria  herois enfileirados e o texto da vitoria
Z/Enter pula.
"""
from __future__ import annotations

from core.i18n import tr

import math
import random

import pygame

from presentation.text import Font

from presentation import ranged, vfx
from presentation.sprites import (
    POSE_BREATH, POSE_DEFEATED, POSE_FOLLOW, POSE_HURT, POSE_IDLE, POSE_RUN, POSE_SPECIAL, POSE_STRIKE,
    POSE_WINDUP, SpriteBank,
)

INTRO = 1.3
HERO_T = 0.75          # tempo de cada heroi no ataque combinado
FINAL_T = 1.3          # golpe final do lider (com camera lenta)
FALL_T = 1.5
WIN_T = 1.8
MAX_ATTACKERS = 4      # alem do lider: cena de 8 a 9 segundos

BOSS_FX = {"orc_warlord": "dust", "corrupted_druid": "leaves", "bog_necromancer": "smoke",
           "skeletal_pharaoh": "sand", "red_dragon": "fire"}
BOSS_SKY = {"dust": ((70, 40, 30), (160, 90, 50)), "leaves": ((20, 40, 25), (70, 110, 60)),
            "smoke": ((25, 20, 40), (70, 60, 90)), "sand": ((90, 60, 30), (210, 160, 90)),
            "fire": ((40, 10, 10), (170, 60, 20))}
BOSS_SCALE = {"red_dragon": 7.2}   # chefe final maior (~460 px) para parecer mais ameacador; os outros 256 px
FALL_TEXT = {"dust": tr('caiu!'), "leaves": tr('foi purificado!'), "smoke": tr('se desfez nas sombras!'),
             "sand": tr('virou po!'), "fire": tr('foi derrotado!')}
MAGIC = {"staff", "rod"}
ART_T = 2.6            # com ilustracao (assets/boss_art/<chefe>.png): fechamento com zoom lento no lugar da fila
ART_DIR = __import__("pathlib").Path(__file__).resolve().parent.parent / "assets" / "boss_art"
RANGED = {"bow": "arrow", "crossbow": "bolt", "spear": "javelin"}


class BossVictoryScene:
    def __init__(self, size, sprites: SpriteBank, boss_class: str, boss_name: str, heroes: list,
                 leader=None, hero_ids: list[str] | None = None):
        """heroes: personagens (Character) que lutaram; leader: quem da o golpe final (padrao: o primeiro)."""
        self.w, self.h = size
        self.sprites = sprites
        self.boss_class, self.boss_name = boss_class, boss_name
        self.leader = leader or heroes[0]
        others = [h for h in heroes if h is not self.leader][:MAX_ATTACKERS]
        self.attackers = others
        self.all = [self.leader] + others
        self.ids = {id(h): (hero_ids[i] if hero_ids else sprites.id_for(h)) for i, h in enumerate(heroes)}
        self.fx = BOSS_FX.get(boss_class, "dust")
        self.t = 0.0
        self.done = False
        self.request: str | None = None          # "boss_done" ao terminar (o Game segue para o mapa)
        self.t_attack_end = INTRO + HERO_T * len(self.attackers)
        self.t_final_end = self.t_attack_end + FINAL_T
        self.t_fall_end = self.t_final_end + FALL_T
        art = ART_DIR / f"{boss_class}.png"
        from presentation.anime_scene import has_anime
        # com motion comic, a ilustracao fecha o motion comic; aqui fica a fila de vitoria do grupo real
        self.art = pygame.image.load(str(art)).convert() if art.exists() and not has_anime(boss_class) else None
        self.total = self.t_fall_end + (ART_T if self.art is not None else WIN_T)
        self.big = Font(56)
        self.mid = Font(34)
        self.ground = int(self.h * 0.72)
        self.boss_scale = BOSS_SCALE.get(boss_class, 4)
        self.boss_x = int(self.w * (0.70 if self.boss_scale == 4 else 0.84))   # o grande pode sair um pouco da tela
        # sons sincronizados: (instante, efeito)
        self.sounds = [(0.35, "alert")]
        for i, h in enumerate(self.attackers):
            kind = self._weapon_kind(h)
            start = INTRO + i * HERO_T
            self.sounds.append((start + 0.2, {"arrow": "swing_bow", "bolt": "swing_bow", "magic": "fire"}.get(kind, "swing_heavy")))
            self.sounds.append((start + 0.42, "hit"))
        self.sounds += [(self.t_attack_end + 0.55, "swing_blade"), (self.t_attack_end + 0.8, "crit"),
                        (self.t_final_end + 0.1, "kill"), (self.t_fall_end + 0.1, "level_up")]

    # ---------- ciclo ----------
    def skip(self) -> None:
        self.done = True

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

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_z, pygame.K_RETURN, pygame.K_SPACE):
            self.skip()

    # ---------- desenho ----------
    def _sky(self, screen, shake=(0, 0)):
        top, bottom = BOSS_SKY[self.fx]
        for y in range(self.h):
            k = y / self.h
            col = [int(a + (b - a) * k) for a, b in zip(top, bottom)]
            pygame.draw.line(screen, col, (0, y), (self.w, y))
        g = [max(0, c - 60) for c in bottom]
        pygame.draw.rect(screen, g, (0, self.ground + shake[1], self.w, self.h - self.ground))
        r = random.Random(3)
        for _ in range(40):                                   # pedrinhas no chao
            x, y = r.randint(0, self.w), r.randint(self.ground + 6, self.h)
            pygame.draw.rect(screen, [max(0, c - 25) for c in g], (x + shake[0], y + shake[1], 6, 3))

    def _boss(self, screen, pose, offset=(0, 0), flash=False, alpha=255):
        img = self._boss_img(pose)
        rect = img.get_rect(midbottom=(self.boss_x + offset[0], self.ground + 30 + offset[1]))
        if alpha < 255:
            img = img.copy(); img.set_alpha(alpha)
        screen.blit(img, rect)
        if flash:
            white = img.copy(); white.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
            screen.blit(white, rect)
        return rect

    def _boss_img(self, pose: int) -> pygame.Surface:
        if float(self.boss_scale).is_integer():
            return self.sprites.pose(self.boss_class, "enemy", pose, True, int(self.boss_scale))
        key = (pose, self.boss_scale)
        cache = self.__dict__.setdefault("_img_cache", {})
        if key not in cache:
            base = self.sprites.pose(self.boss_class, "enemy", pose, True, 2)        # tira HD (128 px)
            size = round(base.get_width() * self.boss_scale / 2)
            cache[key] = pygame.transform.scale(base, (size, size))
        return cache[key]

    def _boss_rect(self) -> pygame.Rect:
        img = self._boss_img(POSE_IDLE)
        return img.get_rect(midbottom=(self.boss_x, self.ground + 30))

    def _boss_front(self) -> int:
        """x da parte visivel mais a esquerda do chefe (cabeca/arma): onde os herois param."""
        img = self._boss_img(POSE_IDLE)
        return self._boss_rect().left + img.get_bounding_rect().left

    def _hero(self, screen, h, pose, x, scale=4):
        img = self.sprites.pose(self.ids[id(h)], "ally", pose, False, scale)
        rect = img.get_rect(midbottom=(x, self.ground + 30))
        screen.blit(img, rect)
        return rect

    def _text(self, screen, text, y, font=None, color=(255, 230, 140)):
        font = font or self.big
        s = font.render(text, True, color); sh = font.render(text, True, (0, 0, 0))
        r = s.get_rect(center=(self.w // 2, y))
        screen.blit(sh, r.move(3, 3)); screen.blit(s, r)

    def _weapon_kind(self, h) -> str:
        w = h.weapon
        if w is None:
            return "melee"
        if w.type in RANGED and not (w.type == "spear"):
            return RANGED[w.type]
        if w.type in MAGIC and h.char_class.uses_magic:
            return "magic"
        return "melee"

    def draw(self, screen: pygame.Surface) -> None:
        t = self.t
        if t < INTRO:
            self._draw_intro(screen, t)
        elif t < self.t_attack_end:
            i = int((t - INTRO) // HERO_T)
            self._draw_attack(screen, self.attackers[i], (t - INTRO) - i * HERO_T, i)
        elif t < self.t_final_end:
            self._draw_final(screen, t - self.t_attack_end)
        elif t < self.t_fall_end:
            self._draw_fall(screen, t - self.t_final_end)
        elif self.art is not None:
            self._draw_art(screen, t - self.t_fall_end)
        else:
            self._draw_victory(screen, t - self.t_fall_end)

    def _draw_intro(self, screen, t):
        k = t / INTRO
        shake = (int(6 * math.sin(t * 60)) if 0.4 < t < 1.2 else 0, 0)
        self._sky(screen, shake)
        pose = POSE_SPECIAL if 0.3 < t < 1.3 else (POSE_BREATH if int(t * 3) % 2 else POSE_IDLE)
        self._boss(screen, pose, shake)
        if t > 0.35:                                          # nome entrando
            self._text(screen, self.boss_name, int(self.h * 0.14), color=(255, 120, 90))
        if k > 0.0:
            veil = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
            veil.fill((0, 0, 0, int(200 * max(0, 1 - t * 3))))
            screen.blit(veil, (0, 0))

    def _hit(self, screen, brect, bt, amount):
        """Reacao do chefe ao golpe + numero de dano."""
        shake = int(8 * (1 - bt / 0.35)) * (1 if int(bt * 40) % 2 else -1) if bt < 0.35 else 0
        self._boss(screen, POSE_HURT if bt < 0.4 else POSE_IDLE, (shake, 0), flash=bt < 0.1)
        if bt < 0.6:
            s = self.mid.render(str(amount), True, (255, 90, 80))
            screen.blit(s, s.get_rect(center=(self.boss_x, brect.top - 10 - int(30 * bt))))

    def _draw_attack(self, screen, h, ht, i):
        self._sky(screen)
        kind = self._weapon_kind(h)
        rng = random.Random(i * 17 + 3)
        amount = rng.randint(18, 46)
        hit_at = 0.42
        stop = min(int(self.w * 0.27), self._boss_front() - 75)     # para na frente do chefe
        x_in = int(-self.w * 0.15 + (stop + self.w * 0.15) * min(1, ht / 0.25)) if kind == "melee" else int(self.w * 0.22)
        if kind != "melee":
            x_in = int(-self.w * 0.15 + (self.w * 0.37) * min(1, ht / 0.2))
        if ht < 0.22:
            pose = POSE_RUN
        elif ht < hit_at - 0.1:
            pose = POSE_SPECIAL if kind == "magic" else POSE_WINDUP
        elif ht < hit_at + 0.2:
            pose = POSE_SPECIAL if kind == "magic" else POSE_STRIKE
        else:
            pose = POSE_FOLLOW if kind != "magic" else POSE_IDLE
        if ht < hit_at:
            self._boss(screen, POSE_IDLE)
        else:
            self._hit(screen, self._boss_rect(), ht - hit_at, amount)
        hrect = self._hero(screen, h, pose, x_in)
        if kind in ("arrow", "bolt") and 0.24 < ht < hit_at:   # projetil voando
            k = (ht - 0.24) / (hit_at - 0.24)
            x = hrect.right - 40 + (self.boss_x - 60 - hrect.right + 40) * k
            img = ranged.projectile(kind, ht, 0, False)
            screen.blit(img, img.get_rect(center=(x, hrect.top + hrect.h * 0.45)))
        elif kind == "magic" and ht >= hit_at - 0.1:
            effect = "ice" if (i % 2) else "fire"
            idx = min(vfx.N - 1, int((ht - hit_at + 0.1) / 0.45 * vfx.N))
            img = vfx.frame(effect, max(0, idx), scale=4)
            screen.blit(img, img.get_rect(midbottom=(self.boss_x, self.ground + 34)))
        elif kind == "melee" and hit_at - 0.05 < ht < hit_at + 0.25:   # arco do golpe
            k = (ht - hit_at + 0.05) / 0.3
            cx, cy = self.boss_x - 70, self.ground - 150
            for j in range(3):
                a0 = -1.9 + k * 2.6 - j * 0.15
                pygame.draw.arc(screen, (255, 250, 220), (cx - 110 + j * 6, cy - 110, 220, 220), a0, a0 + 0.9, 6 - j * 2)
        self._text(screen, h.name, int(self.h * 0.9), self.mid, (230, 230, 240))

    def _draw_final(self, screen, ft):
        slow = 0.55                                       # camera lenta do golpe
        hit_at = 0.8
        self._sky(screen)
        stop = min(int(self.w * 0.30), self._boss_front() - 70)
        x = int(-self.w * 0.15 + (stop + self.w * 0.15) * min(1, ft / 0.35))
        if ft < 0.32:
            pose = POSE_RUN
        elif ft < hit_at:
            pose = POSE_WINDUP
        else:
            pose = POSE_STRIKE
        if ft < hit_at:
            self._boss(screen, POSE_IDLE)
        else:
            self._boss(screen, POSE_HURT, (int(10 * math.sin(ft * 70)), 0), flash=True)
        if hit_at - 0.45 < ft < hit_at:                   # barras de cinema + brilho do golpe carregando
            bar = int(40 * min(1, (ft - (hit_at - 0.45)) / 0.2))
            pygame.draw.rect(screen, (0, 0, 0), (0, 0, self.w, bar)); pygame.draw.rect(screen, (0, 0, 0), (0, self.h - bar, self.w, bar))
        self._hero(screen, self.leader, pose, x)
        if ft < hit_at:
            self._text(screen, tr('{name}: golpe final!', name=self.leader.name), int(self.h * 0.12), self.mid, (255, 240, 180))
        if hit_at <= ft < hit_at + 0.35:                   # clarao branco e congelamento
            a = int(255 * (1 - (ft - hit_at) / 0.35))
            flash = pygame.Surface((self.w, self.h), pygame.SRCALPHA); flash.fill((255, 255, 255, a))
            screen.blit(flash, (0, 0))
        del slow

    def _particles(self, screen, k, base_x, base_y):
        r = random.Random(11)
        fx = self.fx
        for i in range(70):
            ang = r.uniform(-math.pi, 0)
            spd = r.uniform(60, 260)
            life = r.uniform(0.5, 1.0)
            kk = min(1.0, k / life)
            if kk >= 1:
                continue
            x = base_x + math.cos(ang) * spd * kk + r.uniform(-60, 60)
            y = base_y + math.sin(ang) * spd * kk * (0.6 if fx != "leaves" else 0.3) + (120 * kk * kk if fx in ("leaves", "sand") else 0)
            size = int(r.uniform(4, 12) * (1 - kk * 0.6))
            col = {"dust": (150, 120, 90), "leaves": r.choice([(150, 110, 40), (110, 90, 30), (170, 80, 30)]),
                   "smoke": r.choice([(90, 50, 130), (60, 40, 90), (160, 120, 220)]),
                   "sand": r.choice([(220, 190, 120), (200, 160, 90)]),
                   "fire": r.choice([(255, 200, 60), (255, 120, 30), (200, 50, 20)])}[fx]
            if fx == "smoke" and i % 9 == 0:            # almas escapando
                pygame.draw.circle(screen, (200, 230, 255), (int(x), int(y - 80 * kk)), max(2, size // 2))
            pygame.draw.rect(screen, col, (int(x), int(y), size, size))

    def _draw_fall(self, screen, ft):
        k = ft / FALL_T
        shake = (int(10 * math.sin(ft * 50) * max(0, 1 - ft * 2)), 0)
        self._sky(screen, shake)
        alpha = 255 if self.fx in ("dust", "fire") else int(255 * max(0, 1 - max(0, k - 0.25) * 1.6))
        rect = self._boss(screen, POSE_DEFEATED, shake, alpha=alpha)
        self._particles(screen, k * 1.3, rect.centerx, rect.bottom - 40)
        if self.fx == "fire" and ft < 0.6:
            img = vfx.frame("fire", min(vfx.N - 1, int(ft / 0.6 * vfx.N)), scale=6)
            screen.blit(img, img.get_rect(midbottom=(rect.centerx, rect.bottom)))
        if ft > 0.5:
            self._text(screen, f"{self.boss_name} {FALL_TEXT[self.fx]}", int(self.h * 0.16))

    def _draw_art(self, screen, at):
        """Ilustracao da vitoria: entra com clarao, zoom lento (Ken Burns), brilhos e o texto."""
        k = at / ART_T
        zoom = 1.12 - 0.12 * k                                 # aproxima devagar
        size = (int(self.w * zoom), int(self.w * zoom * self.art.get_height() / self.art.get_width()))
        size = (max(size[0], self.w), max(size[1], self.h))
        img = pygame.transform.smoothscale(self.art, size)
        x = -(size[0] - self.w) * (0.3 + 0.4 * k)
        y = -(size[1] - self.h) * 0.5
        screen.blit(img, (x, y))
        if at < 0.35:                                          # clarao de entrada
            a = int(255 * (1 - at / 0.35))
            f = pygame.Surface((self.w, self.h), pygame.SRCALPHA); f.fill((255, 255, 255, a)); screen.blit(f, (0, 0))
        band = pygame.Surface((self.w, 86), pygame.SRCALPHA); band.fill((0, 0, 0, 150))
        screen.blit(band, (0, int(self.h * 0.06)))
        self._text(screen, tr('VITORIA!'), int(self.h * 0.11), color=(255, 220, 90))
        self._text(screen, f"{self.boss_name} {FALL_TEXT[self.fx]}", int(self.h * 0.17), self.mid, (240, 240, 240))
        r = random.Random(int(at * 8))
        for _ in range(18):
            px, py = r.randint(0, self.w), r.randint(0, self.h)
            pygame.draw.rect(screen, (255, 230, 120), (px, py, 3, 3))

    def _draw_victory(self, screen, vt):
        self._sky(screen)
        n = len(self.all)
        span = self.w * 0.86
        for i, h in enumerate(self.all):
            x = int(self.w * 0.07 + span * (i + 0.5) / n)
            hop = int(10 * abs(math.sin(vt * 4 + i))) if vt > 0.3 else 0
            pose = POSE_SPECIAL if (int(vt * 2) + i) % 3 == 0 else POSE_IDLE
            img = self.sprites.pose(self.ids[id(h)], "ally", pose, False, 2)
            screen.blit(img, img.get_rect(midbottom=(x, self.ground + 20 - hop)))
        r = random.Random(int(vt * 8))                       # brilhos dourados
        for _ in range(25):
            x, y = r.randint(0, self.w), r.randint(0, int(self.h * 0.6))
            pygame.draw.rect(screen, (255, 230, 120), (x, y, 3, 3))
        self._text(screen, tr('VITORIA!'), int(self.h * 0.16), color=(255, 220, 90))
        self._text(screen, f"{self.boss_name} {FALL_TEXT[self.fx]}", int(self.h * 0.26), self.mid, (240, 240, 240))
