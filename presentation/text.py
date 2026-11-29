"""Texto nitido em qualquer escala da janela.

O jogo desenha numa tela logica de 640x604 que depois e ampliada (vizinho mais proximo, para a pixel art). Texto
ampliado assim fica serrilhado; entao:

- `Font(tamanho)` substitui `pygame.font.Font(None, tamanho)`: `render()` devolve um `TextSurface`, uma superficie
  normal (pode ser desenhada em qualquer lugar, como antes) que guarda o texto, o tamanho e a cor;
- a tela logica do jogo e um `Canvas`: quando um `TextSurface` e desenhado direto nela, o texto e so anotado
  (posicao e ordem). Depois da ampliacao, `draw_hires()` desenha cada texto anotado de novo, na resolucao real
  da janela, com uma fonte proporcionalmente maior;
- se algo for desenhado por cima de um texto anotado (painel, escurecimento de menu, outra imagem), o texto e
  "assado" antes na tela logica, em baixa resolucao, para a ordem das camadas continuar certa. Texto desenhado em
  superficies intermediarias (montagens de painel, efeitos) tambem fica em baixa resolucao, como antes.
"""
from __future__ import annotations

import sys
from functools import lru_cache

import pygame

MAX_TEXT_PX = 4096          # alvo maior que isso nunca e texto de verdade: desenha como antes


class TextSurface(pygame.Surface):
    """Superficie de um texto renderizado, com os dados para renderiza-lo de novo em alta resolucao."""

    def __init__(self, base: pygame.Surface, meta: tuple):
        super().__init__(base.get_size(), pygame.SRCALPHA)
        pygame.Surface.fill(self, (0, 0, 0, 0))
        # texto com alfa: soma sobre o vazio = copia exata; com fundo ou colorkey: blit normal ja copia certo
        flags = pygame.BLEND_RGBA_ADD if base.get_flags() & pygame.SRCALPHA else 0
        pygame.Surface.blit(self, base, (0, 0), special_flags=flags)
        self.meta = meta          # (texto, tamanho, cor, antialias, fundo)


@lru_cache(maxsize=64)
def _pg_font(size: int) -> pygame.font.Font:
    return pygame.font.Font(None, max(1, size))


class Font:
    """Fonte padrao do jogo (a do pygame) que devolve `TextSurface`. O resto (size, get_height...) e repassado."""

    def __init__(self, size: int):
        self.px = size
        self._font = pygame.font.Font(None, size)

    def render(self, text, antialias=True, color=(255, 255, 255), background=None) -> TextSurface:
        base = self._font.render(text, antialias, color, background)
        meta = (str(text), self.px, tuple(color), bool(antialias), tuple(background) if background else None)
        return TextSurface(base, meta)

    def __getattr__(self, name):
        return getattr(self._font, name)


@lru_cache(maxsize=768)
def _hires(meta: tuple, target: tuple[int, int]) -> pygame.Surface:
    text, size, color, aa, background = meta
    w, h = target
    if not (1 <= w <= MAX_TEXT_PX and 1 <= h <= MAX_TEXT_PX):
        raise ValueError(f"alvo de texto invalido: {target}")
    k = h / max(1, _pg_font(size).get_height())
    surf = _pg_font(round(size * k)).render(text, aa, color, background)
    if surf.get_width() < 2 or surf.get_height() < 2:   # texto vazio: smoothscale de largura 0 trava o pygame
        return pygame.Surface(target, pygame.SRCALPHA)
    if surf.get_size() != target:                 # mesma caixa do texto pequeno: o layout nao muda
        surf = pygame.transform.smoothscale(surf.convert_alpha() if pygame.display.get_init()
                                            and pygame.display.get_surface() else surf, target)
    return surf


class Canvas(pygame.Surface):
    """Tela logica que anota os textos desenhados nela para redesenha-los nitidos depois da ampliacao.

    Recortes (subsurface) e copias saem do pygame com esta classe mas sem passar pelo __init__: os valores de
    classe abaixo fazem eles se comportarem como uma superficie comum (texto vira pixel na hora).
    """
    hires = False
    texts: list = []

    def __init__(self, size: tuple[int, int], flags: int = 0):
        super().__init__(size, flags)          # flags=SRCALPHA: camada transparente (interface por cima do mapa)
        self.texts: list[tuple[TextSurface, pygame.Rect, int | None]] = []
        self.hires = True

    # ---------- anotacao / "assar" ----------
    def _bake(self, area: pygame.Rect | None) -> None:
        if not self.hires or not self.texts:
            return
        keep = []
        for ts, rect, alpha in self.texts:
            if area is None or rect.colliderect(area):
                pygame.Surface.blit(self, ts, rect)
            else:
                keep.append((ts, rect, alpha))
        self.texts = keep

    def _fail(self, exc: BaseException) -> None:
        """Rede de seguranca: qualquer erro no texto nitido desliga so este recurso; o jogo segue com o texto
        desenhado como antes (os textos pendentes viram pixel na hora)."""
        pending, self.texts = list(self.texts), []
        self.hires = False
        for ts, rect, _alpha in pending:
            try:
                pygame.Surface.blit(self, ts, rect)
            except Exception:
                pass
        print(f"[texto nitido] desligado apos erro: {exc!r}", file=sys.stderr)

    def begin_frame(self) -> None:
        """Comeco de um quadro: o que sobrou anotado vira pixel (cenas que nao redesenham tudo continuam certas)."""
        try:
            self._bake(None)
        except Exception as exc:
            self._fail(exc)

    @staticmethod
    def _dest(dest, size) -> pygame.Rect:
        if isinstance(dest, pygame.Rect):
            return pygame.Rect(dest.topleft, size)
        x, y = dest[0], dest[1]
        return pygame.Rect(int(x), int(y), *size)

    # ---------- operacoes interceptadas ----------
    def blit(self, source, dest=(0, 0), area=None, special_flags=0):
        if self.hires:
            try:
                return self._blit_hires(source, dest, area, special_flags)
            except Exception as exc:             # nunca derruba o jogo por causa do texto nitido
                self._fail(exc)
        return super().blit(source, dest, area, special_flags)

    def _blit_hires(self, source, dest, area, special_flags):
        if isinstance(source, TextSurface) and area is None and not special_flags:
            rect = self._dest(dest, source.get_size())
            if not source.meta[0].strip():          # texto vazio ou so espacos: nada a redesenhar
                return rect.clip(self.get_rect())
            self._bake(rect)                    # texto sobre texto anotado: o de baixo vira pixel
            self.texts.append((source, rect, source.get_alpha()))
            return rect.clip(self.get_rect())
        size = pygame.Rect(area).size if area is not None else source.get_size()
        self._bake(self._dest(dest, size))
        return super().blit(source, dest, area, special_flags)

    def blits(self, blit_sequence, doreturn=True):
        out = [self.blit(*item) for item in blit_sequence]
        return out if doreturn else None

    def fill(self, color, rect=None, special_flags=0):
        if self.hires:
            try:
                if rect is None and not special_flags:
                    self.texts = []             # tela inteira repintada: nada anotado sobrevive
                else:
                    self._bake(pygame.Rect(rect) if rect is not None else None)
            except Exception as exc:
                self._fail(exc)
        return super().fill(color, rect, special_flags)

    # ---------- saida ----------
    def draw_hires(self, window: pygame.Surface, view: pygame.Rect) -> None:
        """Desenha os textos anotados na janela, ja na escala de `view` (onde a tela logica foi ampliada)."""
        try:
            self._draw_hires(window, view)
        except Exception as exc:
            # a ampliacao ja foi desenhada sem estes textos: entram no proximo quadro, em baixa resolucao
            self._fail(exc)

    def _draw_hires(self, window: pygame.Surface, view: pygame.Rect) -> None:
        w, h = self.get_size()
        kx, ky = view.w / w, view.h / h
        for ts, rect, alpha in self.texts:
            target = (max(1, round(rect.w * kx)), max(1, round(rect.h * ky)))
            surf = _hires(ts.meta, target)
            if alpha is not None and alpha < 255:
                surf = surf.copy()
                surf.set_alpha(alpha)
            window.blit(surf, (view.x + round(rect.x * kx), view.y + round(rect.y * ky)))
