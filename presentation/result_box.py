"""Resultado da acao por cima da tela lateral: derrotados, ouro e itens, XP e subidas de nivel.

hold=True (alguem caiu, subiu de nivel ou houve espolio): espera Z/Enter, pagina por pagina.
hold=False: aparece com o XP por AUTO_SECONDS e fecha sozinha (qualquer tecla fecha antes).
"""
from __future__ import annotations

import pygame

from presentation.hud import COLORS

LINES_PER_PAGE = 4
AUTO_SECONDS = 1.2
LINE_H = 28
LEVEL_COLOR = (255, 214, 90)
DEFEAT_COLOR = (255, 120, 110)


class ResultBox:
    def __init__(self, hud, lines: list[tuple[str, tuple]], hold: bool):
        self.hud = hud
        self.hold = hold
        self.lines = lines
        self.page = 0
        self.t = 0.0
        self.done = False
        self._pages: list[list[tuple[str, tuple]]] | None = None

    def _paginate(self, width: int) -> list[list[tuple[str, tuple]]]:
        font = self.hud.font
        wrapped: list[tuple[str, tuple]] = []
        for text, color in self.lines:
            words, cur = text.split(" "), ""
            for w in words:
                test = f"{cur} {w}".strip()
                if cur and font.size(test)[0] > width:
                    wrapped.append((cur, color))
                    cur = "  " + w
                else:
                    cur = test
            wrapped.append((cur, color))
        return [wrapped[i:i + LINES_PER_PAGE] for i in range(0, len(wrapped), LINES_PER_PAGE)] or [[]]

    def update(self, dt: float) -> None:
        self.t += dt
        if not self.hold and self.t >= AUTO_SECONDS:
            self.done = True

    def confirm(self) -> None:
        """Proxima pagina; na ultima (ou sem espera), fecha."""
        if self.hold and self._pages and self.page < len(self._pages) - 1:
            self.page += 1
            self.t = 0.0
            return
        self.done = True

    def draw(self, screen: pygame.Surface) -> None:
        w, h = screen.get_size()
        inner = w - 32 - 36
        if self._pages is None:
            self._pages = self._paginate(inner)
        page = self._pages[min(self.page, len(self._pages) - 1)]
        box_h = 20 + LINE_H * max(1, len(page)) + 8
        rect = pygame.Rect(16, 62, w - 32, box_h)          # no ceu, abaixo do titulo: nao cobre os lutadores
        self.hud.box(screen, rect)
        for i, (text, color) in enumerate(page):
            self.hud.text(screen, text, (rect.x + 16, rect.y + 12 + i * LINE_H), color=color)
        if self.hold and int(self.t * 2.5) % 2 == 0:          # seta piscando: aperte Z
            cx, cy = rect.right - 22, rect.bottom - 16
            pygame.draw.polygon(screen, COLORS["text"], [(cx - 7, cy - 5), (cx + 7, cy - 5), (cx, cy + 4)])
