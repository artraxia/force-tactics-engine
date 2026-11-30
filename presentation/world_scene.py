"""Mapa-mundi do capitulo: exploracao livre com o lider do grupo.

Teclas: setas andam casa a casa (segure para continuar); Z entra na cidade / inicia a batalha da rota / abre o bau
onde o lider esta; C acampamento (formacao, equipar); E liga/desliga os encontros aleatorios.
Montanhas, rios e lava bloqueiam (pontes atravessam). Cada passo fora das cidades e paradas pode iniciar um
encontro aleatorio (core/events/encounter.py); perto dos baus a chance e maior.
So as paradas ja liberadas aparecem; so a batalha atual da rota pode ser iniciada.

Pedidos para o Game: "enter_town", "enter_battle", "chest", "camp", "encounter", "toggle_encounters".
"""
from __future__ import annotations

from core.i18n import tr

import math
import random

import pygame
from pytmx.util_pygame import load_pygame

from core.characters import Character
from core.events import CampaignState, WorldMap
from core.events.encounter import DANGER_RADIUS, GRACE_STEPS, step_rate, walkable
from presentation.equip_view import CANCEL, CONFIRM
from presentation.hud import COLORS, Hud
from presentation.sfx import SFX
from presentation.sprites import POSE_WALK_A, POSE_WALK_B, SpriteBank
from presentation.town_scene import _wrap

TILE = 32
WALK_SPEED = 6.0          # casas por segundo
MAP_H = 480               # 15 casas; o resto da tela e o painel de informacoes
ALERT_SECONDS = 0.7       # "!" antes da batalha aleatoria
DIRS = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}


class WorldMapScene:
    def __init__(self, world: WorldMap, state: CampaignState, sprites: SpriteBank, screen_size: tuple[int, int],
                 battle_names: dict[str, str], battle_intros: dict[str, str], terrain,
                 rewards: list[str] | None = None, encounters: bool = True, rng: random.Random | None = None,
                 catalog=None):
        self.world, self.state, self.sprites, self.terrain = world, state, sprites, terrain
        self.catalog = catalog
        self.status = None                     # tela de status do elenco (tecla S)
        self.w, self.h = screen_size
        self.hud = Hud(screen_size)
        self.names, self.intros = battle_names, battle_intros
        self.request: str | None = None
        self.rewards = rewards or []
        self.encounters = encounters
        self.rng = rng or random.Random()
        self.message = ""
        self.t = 0.0
        self.grace = GRACE_STEPS
        self.alert = 0.0                   # contagem do "!" antes do encontro
        self.danger = False                # encontro disparado em zona perigosa
        self._queued: tuple[int, int] | None = None
        self.map_surface = self._paint(world)
        saved = state.world_pos or {}
        pos = tuple(saved["pos"]) if saved.get("world") == world.name else world.start_pos(state.battle_id)
        if not self._walkable(pos):
            pos = world.start_pos(state.battle_id)
        self.pos = pos
        self.prev = pos                    # casa de onde o lider esta saindo (animacao)
        self.move_t = 1.0                  # 1 = parado na casa
        self.face_left = False
        self._remember()

    def _paint(self, world: WorldMap):
        tmx = load_pygame(str(world.map_path))
        from presentation import map_paint
        if map_paint.enabled(world.map_path):
            try:
                return map_paint.paint(tmx, world.map_path)
            except Exception as exc:                     # nunca trava o mapa por causa do visual
                print(f"[map_paint] {world.map_path}: {exc}; usando tiles")
        surf = pygame.Surface((tmx.width * TILE, tmx.height * TILE))
        for layer in tmx.visible_layers:
            if hasattr(layer, "tiles"):
                for x, y, image in layer.tiles():
                    if image is not None:
                        surf.blit(image, (x * TILE, y * TILE))
        return surf

    # ---------- consultas ----------
    @property
    def leader(self) -> Character:
        everyone = self.state.everyone
        return next((c for c in everyone if c.name == self.state.leader), everyone[0])

    @property
    def walking(self) -> bool:
        return self.move_t < 1.0

    @property
    def busy(self) -> bool:
        return bool(self.rewards) or self.alert > 0 or self.request is not None

    def _walkable(self, pos) -> bool:
        return self.terrain.in_bounds(pos) and walkable(self.terrain.terrain_at(pos).id)

    def revealed(self):
        return self.world.revealed(self.state.battle_id)

    def place_here(self):
        """Parada liberada na casa do lider (a mais recente se o lugar se repete na rota)."""
        hits = [s for _, s in self.revealed() if s.pos == self.pos]
        return hits[-1] if hits else None

    def chest_here(self) -> dict | None:
        return next((c for c in self.world.chests if tuple(c["pos"]) == self.pos), None)

    def chest_open(self, chest: dict) -> bool:
        return chest["id"] in self.state.chests

    def in_danger(self, pos=None) -> bool:
        x, y = pos or self.pos
        return any(abs(x - c["pos"][0]) + abs(y - c["pos"][1]) <= DANGER_RADIUS for c in self.world.chests)

    def place_name(self, stop) -> str:
        return stop.town if stop.is_town else self.names.get(stop.battle_id, stop.battle_id)

    def target_stop(self):
        i = self.world.battle_index(self.state.battle_id)
        return self.world.stops[i] if i is not None else None

    def leader_px(self) -> tuple[float, float]:
        f = self.move_t
        (ax, ay), (bx, by) = self.prev, self.pos
        return ((ax + (bx - ax) * f) * TILE + TILE / 2, (ay + (by - ay) * f) * TILE + TILE)

    def _remember(self) -> None:
        self.state.world_pos = {"world": self.world.name, "pos": list(self.pos)}

    # ---------- eventos ----------
    def notify(self, text: str) -> None:
        self.message = text

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if self.rewards:
            if event.key in CONFIRM + CANCEL:
                self.rewards = []
            return
        if self.status is not None:
            self.status.handle_key(event.key)
            if self.status.done:
                self.status = None
            return
        if self.alert > 0:
            return
        if event.key == pygame.K_s and not self.walking and self.catalog is not None:
            from presentation.status_view import StatusBrowser
            self.status = StatusBrowser(self.state.party + self.state.reserve, self.catalog, self.sprites, self.hud)
            return
        if event.key in DIRS:
            self._queued = DIRS[event.key]
        elif event.key in CONFIRM and not self.walking:
            self._interact()
        elif event.key == pygame.K_c and not self.walking:
            self.request = "camp"
        elif event.key == pygame.K_e:
            self.request = "toggle_encounters"

    def _interact(self) -> None:
        chest = self.chest_here()
        if chest and not self.chest_open(chest):
            self.request = "chest"
            return
        stop = self.place_here()
        if stop is None:
            if chest:
                self.notify(tr('Bau vazio.'))
            return
        if stop.is_town:
            self.request = "enter_town"
        elif stop.battle_id == self.state.battle_id:
            self.request = "enter_battle"
        else:
            self.notify(tr('{place_name}: area ja libertada.', place_name=self.place_name(stop)))

    def _try_step(self, d: tuple[int, int]) -> None:
        if d[0]:
            self.face_left = d[0] < 0
        nxt = (self.pos[0] + d[0], self.pos[1] + d[1])
        if not self._walkable(nxt):
            return
        self.prev, self.pos, self.move_t = self.pos, nxt, 0.0
        self.message = ""
        SFX.play("step")

    def _arrive(self) -> None:
        """Chegou numa casa: grava a posicao e talvez dispare um encontro."""
        self._remember()
        if self.place_here() is not None or self.chest_here() is not None:
            return
        if self.grace > 0:
            self.grace -= 1
            return
        if not self.encounters:
            return
        danger = self.in_danger()
        if self.rng.uniform(0, 100) < step_rate(self.terrain.terrain_at(self.pos).id, danger):
            self.danger = danger
            self.alert = ALERT_SECONDS
            self._queued = None
            SFX.play("cancel")

    def update(self, dt: float) -> None:
        self.t += dt
        if self.alert > 0:
            self.alert -= dt
            if self.alert <= 0:
                self.alert = 0
                self.grace = GRACE_STEPS
                self.request = "encounter"
            return
        if self.walking:
            self.move_t = min(1.0, self.move_t + WALK_SPEED * dt)
            if not self.walking:
                self._arrive()
            return
        if self.busy:
            return
        d = self._queued
        self._queued = None
        if d is None:
            try:
                keys = pygame.key.get_pressed()
                d = next((v for k, v in DIRS.items() if keys[k]), None)
            except pygame.error:
                d = None
        if d is not None:
            self._try_step(d)

    # ---------- desenho ----------
    def draw(self, screen) -> None:
        self.draw_world(screen)
        self.draw_ui(screen)

    def draw_world(self, screen) -> None:
        """Camada do mapa (recebe os efeitos de luz quando ligados): terreno, marcadores, baus e lider."""
        screen.fill((12, 14, 24))
        screen.blit(self.map_surface, (0, 0))
        self._draw_markers(screen)
        self._draw_chests(screen)
        self._draw_leader(screen)

    def draw_ui(self, screen) -> None:
        """Camada da interface, sempre nitida por cima: nomes dos lugares, alerta, painel e recompensas."""
        for surf, rect in self._label_surfs:          # nomes por cima do lider
            bg = pygame.Surface((rect.w + 6, rect.h + 2), pygame.SRCALPHA)
            bg.fill((0, 0, 0, 150))
            screen.blit(bg, (rect.x - 3, rect.y - 1))
            screen.blit(surf, rect)
        if self.alert > 0:
            self._draw_alert(screen)
        self._draw_panel(screen)
        if self.rewards:
            self.hud.title_card(screen, tr('Recompensas da batalha'), self.rewards + ["", tr('Z para continuar')])

    def _draw_markers(self, screen) -> None:
        self._labels: list[pygame.Rect] = []
        self._label_surfs: list[tuple[pygame.Surface, pygame.Rect]] = []
        target = self.target_stop()
        for _, s in self.revealed():
            x, y = s.pos[0] * TILE, s.pos[1] * TILE
            current = s is target
            if s.is_town:
                pygame.draw.line(screen, (60, 40, 20), (x + 22, y + 4), (x + 22, y + 26), 2)
                pygame.draw.polygon(screen, COLORS["path"], [(x + 23, y + 4), (x + 31, y + 8), (x + 23, y + 12)])
            elif s.battle_id in self.state.completed:      # bandeira azul: area libertada
                pygame.draw.line(screen, (60, 40, 20), (x + 22, y + 4), (x + 22, y + 26), 2)
                pygame.draw.polygon(screen, (80, 140, 240), [(x + 23, y + 4), (x + 31, y + 8), (x + 23, y + 12)])
            else:                                          # espadas cruzadas: batalha pendente
                pulse = 2 + int(2 * (1 + math.sin(self.t * 5))) if current else 2
                cx, cy = x + 16, y + 14
                pygame.draw.circle(screen, (0, 0, 0), (cx, cy), 11)
                pygame.draw.circle(screen, COLORS["enemy"], (cx, cy), 10, pulse)
                pygame.draw.line(screen, (235, 235, 245), (cx - 6, cy - 6), (cx + 6, cy + 6), 2)
                pygame.draw.line(screen, (235, 235, 245), (cx + 6, cy - 6), (cx - 6, cy + 6), 2)
            self._label(screen, self.place_name(s), (x + 16, y), COLORS["path"] if current else COLORS["text"])

    def _draw_chests(self, screen) -> None:
        for c in self.world.chests:
            x, y = c["pos"][0] * TILE + 6, c["pos"][1] * TILE + 10
            opened = self.chest_open(c)
            shadow = pygame.Surface((22, 6), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow, (0, 0, 0, 100), shadow.get_rect())
            screen.blit(shadow, (x - 1, y + 15))
            body = pygame.Rect(x, y + 6, 20, 12)
            pygame.draw.rect(screen, (60, 36, 18) if opened else (120, 72, 32), body, border_radius=2)
            pygame.draw.rect(screen, (30, 18, 10), body, 1, border_radius=2)
            if opened:                                   # tampa aberta para tras
                pygame.draw.rect(screen, (95, 58, 26), (x, y, 20, 6), border_radius=2)
                pygame.draw.rect(screen, (20, 12, 6), (x + 2, y + 6, 16, 3))
            else:
                lid = pygame.Rect(x, y + 1, 20, 7)
                pygame.draw.rect(screen, (150, 92, 40), lid, border_top_left_radius=5, border_top_right_radius=5)
                pygame.draw.rect(screen, (30, 18, 10), lid, 1, border_top_left_radius=5, border_top_right_radius=5)
                pygame.draw.rect(screen, (230, 190, 70), (x + 8, y + 6, 4, 5))            # fecho dourado
                spark = (math.sin(self.t * 4 + c["pos"][0]) + 1) / 2
                if spark > 0.6:                                                        # brilho chamando atencao
                    r = int(2 + 3 * (spark - 0.6) / 0.4)
                    cx, cy = x + 17, y - 1
                    pygame.draw.line(screen, (255, 245, 190), (cx - r, cy), (cx + r, cy), 1)
                    pygame.draw.line(screen, (255, 245, 190), (cx, cy - r), (cx, cy + r), 1)

    def _draw_alert(self, screen) -> None:
        px, py = self.leader_px()
        k = 1 - self.alert / ALERT_SECONDS
        flash = pygame.Surface((self.w, MAP_H), pygame.SRCALPHA)
        flash.fill((255, 255, 255, int(120 * abs(math.sin(k * math.pi * 3)))))
        screen.blit(flash, (0, 0))
        mark = self.hud.title.render("!", True, COLORS["bad"])
        screen.blit(mark, mark.get_rect(midbottom=(px, py - 34 - 4 * math.sin(k * math.pi))))

    def _label(self, screen, text: str, anchor, color) -> None:
        """Nome acima do marcador; se colidir com outro nome, tenta abaixo e depois desloca para os lados."""
        surf = self.hud.small.render(text, True, color)
        ax, ay = anchor
        bounds = pygame.Rect(2, 2, self.w - 4, MAP_H - 4)
        rect = None
        for dx in (0, -40, 40, -80, 80):
            for cand in (surf.get_rect(midbottom=(ax + dx, ay - 2)), surf.get_rect(midtop=(ax + dx, ay + TILE + 2))):
                cand.clamp_ip(bounds)
                if not any(cand.inflate(8, 4).colliderect(r) for r in self._labels):
                    rect = cand
                    break
            if rect:
                break
        rect = rect or surf.get_rect(midbottom=(ax, ay - 2)).clamp(bounds)
        self._labels.append(rect)
        self._label_surfs.append((surf, rect))

    def _draw_leader(self, screen) -> None:
        ch = self.leader
        cls_id = self.sprites.id_for(ch)
        px, py = self.leader_px()
        if self.walking and self.sprites.has_poses(cls_id):
            pose = POSE_WALK_A if int(self.t * 8) % 2 == 0 else POSE_WALK_B
            img = self.sprites.pose(cls_id, "ally", pose, self.face_left)
        else:
            img = self.sprites.frame(cls_id, "ally", int(self.t * 2), face_left=self.face_left)
        shadow = pygame.Surface((26, 8), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 110), shadow.get_rect())
        screen.blit(shadow, shadow.get_rect(center=(px, py - 3)))
        screen.blit(img, img.get_rect(midbottom=(px, py - 1)))

    def _draw_panel(self, screen) -> None:
        hud = self.hud
        panel = pygame.Rect(8, MAP_H + 6, self.w - 16, self.h - MAP_H - 12)
        hud.box(screen, panel)
        ch = self.leader
        hud.text(screen, self.world.name, (panel.x + 12, panel.y + 8), hud.small, COLORS["muted"])
        hud.text_right(screen, tr('Lider: {name} ({name2} Nv {level})   Ouro: {gold}', name=ch.name, name2=ch.char_class.name, level=ch.level, gold=self.state.inventory.gold),
                       (panel.right - 12, panel.y + 8), hud.small, COLORS["path"])
        stop, chest = self.place_here(), self.chest_here()
        target = self.target_stop()
        goal = tr('Objetivo: {get}', get=self.names.get(target.battle_id, '')) if target else ""
        enc = tr('E: encontros ') + (tr('ligados') if self.encounters else tr('desligados'))
        if chest and not self.chest_open(chest):
            hud.text(screen, tr('Um bau!'), (panel.x + 12, panel.y + 30), hud.title, COLORS["path"])
            hud.text(screen, goal, (panel.x + 12, panel.y + 58), hud.font, COLORS["muted"])
            hint = tr('Z: abrir o bau   C: acampamento')
        elif stop is not None and stop.is_town:
            hud.text(screen, stop.town, (panel.x + 12, panel.y + 30), hud.title, COLORS["path"])
            hud.text(screen, goal, (panel.x + 12, panel.y + 58), hud.font, COLORS["muted"])
            hint = tr('Z: entrar na cidade   C: acampamento   ') + enc
        elif stop is not None and stop.battle_id == self.state.battle_id:
            hud.text(screen, self.names.get(stop.battle_id, stop.battle_id), (panel.x + 12, panel.y + 30), hud.title,
                     COLORS["bad"])
            for k, line in enumerate(_wrap(hud.small, self.intros.get(stop.battle_id, ""), panel.w - 24)[:2]):
                hud.text(screen, line, (panel.x + 12, panel.y + 56 + k * 17), hud.small)
            hint = tr('Z: iniciar batalha   C: acampamento (formacao, equipar)')
        else:
            where = self.place_name(stop) + tr(' (libertada)') if stop is not None else \
                self.terrain.terrain_at(self.pos).name
            danger = self.in_danger()
            hud.text(screen, where, (panel.x + 12, panel.y + 30), hud.title, COLORS["bad"] if danger else COLORS["text"])
            sub = tr('Zona perigosa: mais inimigos (e um bau por perto)') if danger else goal
            hud.text(screen, sub, (panel.x + 12, panel.y + 58), hud.font, COLORS["bad"] if danger else COLORS["muted"])
            hint = tr('Setas: andar   C: acampamento   ') + enc
        if self.message:
            hint = self.message
        elif self.catalog is not None:
            hint += tr('   S: status')
        hud.text(screen, hint, (panel.x + 12, panel.bottom - 22), hud.small, COLORS["muted"])
        if self.status is not None:
            self.status.draw(screen)
