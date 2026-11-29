"""Texto nitido (presentation/text.py): anotacao na tela logica e redesenho na resolucao da janela."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

from presentation.text import Canvas, Font, TextSurface, _hires  # noqa: E402

pygame.init()


def test_text_surface_matches_pygame_render():
    import numpy as np
    for args in (("Ola", True, (255, 200, 0)), ("Ola", False, (255, 200, 0)), ("Ola", True, (255, 200, 0), (9, 9, 40))):
        a = pygame.font.Font(None, 22).render(*args)
        b = Font(22).render(*args)
        assert isinstance(b, TextSurface) and a.get_size() == b.get_size()
        x, y = pygame.Surface((60, 30)), pygame.Surface((60, 30))
        x.fill((40, 80, 40)); y.fill((40, 80, 40))
        x.blit(a, (2, 2)); y.blit(b, (2, 2))
        assert (pygame.surfarray.array3d(x) == pygame.surfarray.array3d(y)).all()


def test_empty_text_never_hangs():
    """Texto vazio (ex.: introducao em branco) travava o jogo: smoothscale de largura 0 entra em laco."""
    canvas = Canvas((640, 604))
    canvas.blit(Font(22).render("", True, (255, 255, 255)), (10, 10))
    canvas.blit(Font(22).render("   ", True, (255, 255, 255)), (10, 30))
    assert canvas.texts == []
    assert _hires(("", 22, (255, 255, 255), True, None), (1, 15)).get_size() == (1, 15)
    window = pygame.Surface((1280, 1208))
    canvas.draw_hires(window, window.get_rect())


def test_text_is_recorded_and_baked_when_covered():
    canvas = Canvas((640, 604))
    canvas.fill((0, 0, 0))
    canvas.blit(Font(22).render("Teste", True, (255, 255, 255)), (10, 10))
    assert len(canvas.texts) == 1
    canvas.blit(pygame.Surface((50, 50)), (0, 0))        # algo por cima: o texto vira pixel antes
    assert canvas.texts == []
    canvas.blit(Font(22).render("Oi", True, (255, 255, 255)), (300, 300))
    window = pygame.Surface((1280, 1208))
    canvas.draw_hires(window, window.get_rect())
    assert window.get_at((300 * 2 + 4, 300 * 2 + 8))[:3] != (0, 0, 0)


def test_subsurface_and_copy_behave_like_plain_surfaces():
    """A tela lateral desenha o cenario num recorte da tela: o recorte nao passa pelo __init__ do Canvas."""
    canvas = Canvas((640, 604))
    for part in (canvas.subsurface((0, 0, 200, 100)), canvas.copy()):
        part.blit(pygame.Surface((10, 10)), (0, 0))
        part.blit(Font(22).render("x", True, (255, 255, 255)), (5, 5))
        part.fill((1, 2, 3), (0, 0, 4, 4))
        part.fill((0, 0, 0))
    assert canvas.texts == []


def test_safety_net_turns_off_hires_instead_of_crashing(monkeypatch, capsys):
    """Qualquer erro no texto nitido desliga so o recurso: o jogo segue desenhando o texto do jeito antigo."""
    import presentation.text as T
    canvas = Canvas((640, 604))
    canvas.fill((0, 0, 0))
    canvas.blit(Font(22).render("Teste", True, (255, 255, 255)), (10, 10))

    def boom(*_a, **_k):
        raise RuntimeError("falha simulada")
    monkeypatch.setattr(T, "_hires", boom)
    window = pygame.Surface((1280, 1208))
    canvas.draw_hires(window, window.get_rect())          # nao levanta
    assert canvas.hires is False and canvas.texts == []
    import numpy as np                                      # o texto ficou desenhado na tela logica
    assert np.array(pygame.surfarray.array3d(canvas))[10:60, 10:26].max() > 100
    canvas.blit(Font(22).render("Depois", True, (255, 255, 255)), (10, 40))
    assert canvas.texts == []                               # dai em diante, desenho normal
    assert "texto nitido" in capsys.readouterr().err
