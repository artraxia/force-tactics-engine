"""Tela de status do personagem (tecla C): o personagem grande, animado, e todos os pontos dele.

Esquerda: sprite em tamanho grande (respirando), nome, classe, nivel, barras de XP, HP e MP/SP.
Direita: atributos (FOR, DES, INT, SOR, CAR, CON, DEF) com barra e bonus do equipamento, status de combate,
equipamento com icones, magias/tecnicas e itens. Usada na batalha, no Quartel e na escolha do grupo.
"""
from __future__ import annotations

import pygame

from core.characters import ATTRIBUTE_NAMES, XP_PER_LEVEL, Attribute, GameCatalog, known_spells
from core.i18n import tr
from presentation.hud import COLORS

ATTR_MIN_TOP = 30        # topo minimo da barra dos atributos (cresce com o maior atributo)
WEAPON_NAMES = {"sword": tr('Espada'), "greatsword": tr('Montante'), "axe": tr('Machado'), "maul": tr('Marreta'),
                "lance": tr('Lanca'), "spear": tr('Lanca leve'), "dagger": tr('Adaga'), "bow": tr('Arco'),
                "crossbow": tr('Besta'), "fist": tr('Punhos'), "rod": tr('Varinha'), "staff": tr('Cajado'),
                "natural": tr('Natural')}
SP_COLOR = (232, 150, 40)
XP_COLOR = (200, 170, 255)


def _bar(hud, screen, rect, ratio, color) -> None:
    pygame.draw.rect(screen, COLORS["bar_bg"], rect)
    fill = rect.copy()
    fill.w = round(rect.w * max(0.0, min(1.0, ratio)))
    pygame.draw.rect(screen, color, fill)
    pygame.draw.rect(screen, (0, 0, 0), rect, 1)


def _icon(item_id: str, size: int):
    from presentation.town_scene import item_icon
    img = item_icon(item_id)
    return pygame.transform.smoothscale(img, (size, size)) if img is not None else None


def draw_status(screen: pygame.Surface, hud, unit, catalog: GameCatalog, sprites=None) -> None:
    from core.combat.skill_points import max_sp, uses_sp
    ch, st = unit.character, unit.character.stats
    w, h = screen.get_size()
    shade = pygame.Surface((w, h), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 170))
    screen.blit(shade, (0, 0))
    box = pygame.Rect(10, 10, w - 20, h - 20)
    hud.box(screen, box)

    # ---------------- esquerda: o personagem ----------------
    left = pygame.Rect(box.x + 10, box.y + 10, 220, box.h - 20)
    pygame.draw.rect(screen, (30, 36, 58), left)
    pygame.draw.rect(screen, COLORS["panel_border"], left, 1)
    stage = pygame.Rect(left.x + 4, left.y + 4, left.w - 8, 250)
    for y in range(stage.h):                                   # fundo em degrade (palco)
        k = y / stage.h
        pygame.draw.line(screen, (int(40 + 30 * k), int(52 + 34 * k), int(86 + 20 * k)),
                         (stage.x, stage.y + y), (stage.right - 1, stage.y + y))
    pygame.draw.ellipse(screen, (20, 24, 36), (stage.centerx - 70, stage.bottom - 26, 140, 22))
    if sprites is not None:
        from presentation.sprites import POSE_BREATH, POSE_IDLE
        breathe = (pygame.time.get_ticks() // 450) % 2
        sid = sprites.id_for(ch)
        img = sprites.pose(sid, unit.team, POSE_BREATH if breathe else POSE_IDLE, False, 4)
        body = img.subsurface(img.get_bounding_rect()) if img.get_bounding_rect().w else img
        k = min((stage.h - 24) / body.get_height(), (stage.w - 12) / body.get_width())   # o maior que couber
        body = pygame.transform.scale(body, (int(body.get_width() * k), int(body.get_height() * k)))
        screen.blit(body, body.get_rect(midbottom=(stage.centerx, stage.bottom - 12)))
    y = stage.bottom + 10
    hud.text(screen, ch.name, (left.x + 10, y), hud.title, COLORS["path"])
    side = tr('Aliado') if unit.team == "ally" else tr('Inimigo')
    hud.text(screen, f"{ch.char_class.name}  ({side})", (left.x + 10, y + 30), hud.small, COLORS["muted"])
    promo = ""
    if ch.char_class.promotes_to:
        promo = tr('promove no Nv {promotion_level}', promotion_level=ch.char_class.promotion_level)
    elif ch.is_promoted:
        promo = tr('promovido')
    hud.text(screen, tr('Nv {level}', level=ch.level) + (f"   {promo}" if promo else ""), (left.x + 10, y + 50),
             hud.font)
    rows = [("XP", ch.xp, XP_PER_LEVEL, XP_COLOR), ("HP", ch.hp, st.max_hp, COLORS["hp"])]
    if uses_sp(unit):
        rows.append(("SP", unit.sp, max_sp(unit), SP_COLOR))
    elif st.max_mp:
        rows.append(("MP", ch.mp, st.max_mp, COLORS["mp"]))
    for i, (label, cur, mx, col) in enumerate(rows):
        ry = y + 80 + i * 30
        hud.text(screen, label, (left.x + 10, ry), hud.small, COLORS["muted"])
        hud.text_right(screen, f"{cur}/{mx}", (left.right - 10, ry), hud.small)
        _bar(hud, screen, pygame.Rect(left.x + 10, ry + 18, left.w - 20, 7), cur / max(1, mx), col)
    from presentation.hud import MOVEMENT_LABEL
    iy = y + 80 + len(rows) * 30 + 6
    cls = ch.char_class
    info = [(tr('Movimento'), MOVEMENT_LABEL[ch.movement]),
            (tr('Armas'), ", ".join(WEAPON_NAMES.get(t, t) for t in sorted(cls.weapon_types)) or "-")]
    if cls.offhand_types:
        info.append((tr('2a mao'), ", ".join(WEAPON_NAMES.get(t, t) for t in sorted(cls.offhand_types))))
    for label, value in info:
        hud.text(screen, label, (left.x + 10, iy), hud.small, COLORS["muted"])
        for line in _wrap(hud.small, value, left.w - 20)[:2]:
            iy += 17
            hud.text(screen, line, (left.x + 10, iy), hud.small)
        iy += 22
    # ---------------- direita: os pontos ----------------
    rx = left.right + 16
    rw = box.right - 12 - rx
    hud.text(screen, tr('Atributos'), (rx, box.y + 14), hud.font, COLORS["path"])
    eff = ch.effective_attributes
    top = max(ATTR_MIN_TOP, int(max(eff[a] for a in Attribute) * 1.25))
    for i, a in enumerate(Attribute):
        ry = box.y + 40 + i * 24
        bonus = eff[a] - ch.attributes[a]
        hud.text(screen, a.value, (rx, ry), hud.font, COLORS["muted"])
        hud.text(screen, ATTRIBUTE_NAMES[a], (rx + 44, ry), hud.small)
        hud.text_right(screen, str(eff[a]), (rx + 186, ry))
        _bar(hud, screen, pygame.Rect(rx + 196, ry + 6, rw - 196 - 46, 9), eff[a] / top,
             (120, 180, 255) if not bonus else COLORS["good"])
        if bonus:
            hud.text(screen, f"+{bonus}", (rx + rw - 40, ry), hud.small, COLORS["good"])

    sy = box.y + 40 + len(Attribute) * 24 + 10
    pygame.draw.line(screen, COLORS["panel_border"], (rx, sy - 4), (rx + rw, sy - 4))
    hud.text(screen, tr('Combate'), (rx, sy), hud.font, COLORS["path"])
    stats = [(tr('Ataque'), st.attack), (tr('Defesa'), st.defense), (tr('Poder mag.'), st.magic_power),
             (tr('Agilidade'), st.agility), (tr('Acerto'), st.hit), (tr('Esquiva'), st.evasion),
             (tr('Critico'), f"{st.crit}%"), ("MOV", unit.move_points if hasattr(unit, "move_points") else st.mov),
             (tr('Aura lider'), f"+{st.leadership_aura}"), (tr('Hesitacao'), f"{st.hesitation_pct}%")]
    col_w = rw // 2
    for i, (label, value) in enumerate(stats):
        cx = rx + (i % 2) * col_w
        cy = sy + 26 + (i // 2) * 21
        hud.text(screen, label, (cx, cy), hud.small, COLORS["muted"])
        hud.text_right(screen, str(value), (cx + col_w - 14, cy), hud.small)

    ey = sy + 26 + ((len(stats) + 1) // 2) * 21 + 8
    pygame.draw.line(screen, COLORS["panel_border"], (rx, ey - 4), (rx + rw, ey - 4))
    hud.text(screen, tr('Equipamento'), (rx, ey), hud.font, COLORS["path"])
    gear = []
    if ch.weapon is not None:
        gear.append((ch.weapon.id, tr('{display_name} (alc. {min_range}-{max_range})', display_name=ch.weapon.display_name,
                                       min_range=ch.weapon.min_range, max_range=ch.weapon.max_range)))
    if getattr(ch, "offhand", None) is not None:
        gear.append((ch.offhand.id, ch.offhand.display_name))
    gear += [(a.id, a.name) for a in ch.equipment.values()]
    if not gear:
        hud.text(screen, "-", (rx, ey + 26), hud.small, COLORS["muted"])
    cols = 1 if len(gear) <= 3 else 2                     # poucos itens: uma coluna (nome inteiro)
    gw = rw // cols
    for i, (iid, name) in enumerate(gear[:6]):
        gx = rx + (i % cols) * gw
        gy = ey + 26 + (i // cols) * 30
        icon = _icon(iid, 26)
        pygame.draw.rect(screen, (34, 40, 62), (gx, gy, 28, 28))
        if icon is not None:
            screen.blit(icon, (gx + 1, gy + 1))
        hud.text(screen, _fit(hud.small, name, gw - 40), (gx + 34, gy + 6), hud.small)

    my = ey + 26 + -(-max(1, min(len(gear), 6)) // cols) * 30 + 6
    spells = known_spells(ch, catalog)
    label = tr('Tecnicas') if uses_sp(unit) else tr('Magias')
    txt = ", ".join(f"{catalog.get_spell(s).name} {lv}" for s, lv in spells.items()) or "-"
    hud.text(screen, label, (rx, my), hud.small, COLORS["path"])
    for i, line in enumerate(_wrap(hud.small, txt, rw - 80)[:2]):
        hud.text(screen, line, (rx + 80, my + i * 18), hud.small)
    it = ", ".join(catalog.get_consumable(i).name for i in ch.items) or "-"
    hud.text(screen, tr('Itens'), (rx, my + 40), hud.small, COLORS["path"])
    hud.text(screen, _fit(hud.small, it, rw - 80), (rx + 80, my + 40), hud.small)
    hud.text_right(screen, tr('C / X: fechar'), (box.right - 12, box.bottom - 22), hud.small, COLORS["muted"])


def _fit(font, text: str, width: int) -> str:
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "...")[0] > width:
        text = text[:-1]
    return text + "..."


def _wrap(font, text: str, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split(" "):
        test = f"{cur} {word}".strip()
        if cur and font.size(test)[0] > width:
            lines.append(cur)
            cur = word
        else:
            cur = test
    return lines + ([cur] if cur else [])


class StatusBrowser:
    """Status de todo o elenco (grupo em campo e reserva): <- -> troca de heroi, X/C/Z fecha.
    Usado no mapa-mundi (tecla S) e no menu da cidade/acampamento ("Status")."""

    def __init__(self, characters, catalog: GameCatalog, sprites, hud, start: int = 0):
        self.chars = list(characters)
        self.catalog, self.sprites, self.hud = catalog, sprites, hud
        self.index = start % max(1, len(self.chars))
        self.done = not self.chars

    def handle_key(self, key) -> None:
        if key in (pygame.K_LEFT, pygame.K_UP):
            self.index = (self.index - 1) % len(self.chars)
        elif key in (pygame.K_RIGHT, pygame.K_DOWN):
            self.index = (self.index + 1) % len(self.chars)
        elif key in (pygame.K_x, pygame.K_ESCAPE, pygame.K_c, pygame.K_s, pygame.K_z, pygame.K_RETURN, pygame.K_SPACE):
            self.done = True

    def draw(self, screen) -> None:
        from core.combat import BattleUnit
        ch = self.chars[self.index]
        draw_status(screen, self.hud, BattleUnit(ch, (0, 0), "ally"), self.catalog, self.sprites)
        w = screen.get_width()
        label = tr('<-  {i}/{n}  ->   trocar de heroi', i=self.index + 1, n=len(self.chars))
        self.hud.text_right(screen, label, (w - 22, 22), self.hud.small, COLORS["muted"])
