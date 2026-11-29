"""Tela de titulo: Novo jogo / Continuar / Inimigos variaveis / Idioma / Sair."""
from __future__ import annotations

from core.i18n import LANGUAGES, language, tr

import pygame

from presentation.text import Font

from presentation.hud import COLORS, Hud

CONFIRM = (pygame.K_z, pygame.K_RETURN, pygame.K_SPACE)


class TitleScene:
    def __init__(self, screen_size, continue_label: str | None, message: str = "", variation: bool = True,
                 ngplus: int = 0, crisp_text: bool | None = None, light_fx: bool | None = None):
        self.w, self.h = screen_size
        self.hud = Hud(screen_size)
        self.items = [(tr('Novo jogo'), True, "new"),
                      (tr('Continuar  -  {continue_label}', continue_label=continue_label) if continue_label else tr('Continuar'), bool(continue_label),
                       "continue"),
                      (tr('Inimigos variaveis: ') + (tr('Sim') if variation else tr('Nao')), True, "toggle_variation"),
                      ("Idioma / Language: " + LANGUAGES[language()], True, "toggle_language"),
                      ] + ([(tr('Texto nitido: ') + (tr('Sim') if crisp_text else tr('Nao')), True, "toggle_crisp_text")]
                           if crisp_text is not None else []) + (
                          [(tr('Efeitos de luz: ') + (tr('Sim') if light_fx else tr('Nao')), True, "toggle_light_fx")]
                          if light_fx is not None else []) + [
                      (tr('Sair'), True, "quit")]
        if ngplus:        # campanha concluida: recomeca com o grupo evoluido e inimigos no nivel dele
            self.items.insert(0, (tr('Novo Jogo+ {ngplus}  (mantem herois, itens e ouro)', ngplus=ngplus), True, "ngplus"))
        self.index = 0 if ngplus else (1 if continue_label else 0)
        self.message = message
        self.request: str | None = None
        self.t = 0.0
        self.logo = Font(84)

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_UP, pygame.K_DOWN):
            step = -1 if event.key == pygame.K_UP else 1
            i = self.index
            for _ in self.items:
                i = (i + step) % len(self.items)
                if self.items[i][1]:
                    self.index = i
                    break
        elif event.key in CONFIRM:
            self.request = self.items[self.index][2]

    def update(self, dt: float) -> None:
        self.t += dt

    def draw(self, screen) -> None:
        for y in range(self.h):
            k = y / self.h
            pygame.draw.line(screen, (int(20 + 30 * k), int(24 + 20 * k), int(60 + 40 * k)), (0, y), (self.w, y))
        logo = self.logo.render(tr('FORCE TACTICS'), True, COLORS["path"])
        screen.blit(logo, logo.get_rect(center=(self.w // 2, self.h // 3)))
        sub = self.hud.font.render(tr('um tactical RPG em homenagem a Shining Force II'), True, COLORS["muted"])
        screen.blit(sub, sub.get_rect(center=(self.w // 2, self.h // 3 + 50)))
        for i, (label, enabled, _) in enumerate(self.items):
            y = self.h // 2 + 14 + i * 28
            color = COLORS["text"] if enabled else COLORS["disabled"]
            surf = self.hud.title.render(label, True, color)
            rect = surf.get_rect(midtop=(self.w // 2, y))
            screen.blit(surf, rect)
            if i == self.index and int(self.t * 3) % 2 == 0:
                pygame.draw.polygon(screen, COLORS["path"], [(rect.x - 22, y + 4), (rect.x - 22, y + 18),
                                                             (rect.x - 10, y + 11)])
        if self.message:
            msg = self.hud.font.render(self.message, True, COLORS["good"])
            screen.blit(msg, msg.get_rect(center=(self.w // 2, self.h - 60)))
        hint = self.hud.small.render(tr('Setas: escolher   Z/Enter: confirmar'), True, COLORS["muted"])
        screen.blit(hint, hint.get_rect(center=(self.w // 2, self.h - 24)))
