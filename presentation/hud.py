"""Desenho de paineis, menus, ficha, previsao de combate, log e numeros flutuantes."""
from __future__ import annotations

from core.i18n import tr

from dataclasses import dataclass

import pygame

from presentation.text import Font

from core.characters import ATTRIBUTE_NAMES, XP_PER_LEVEL, Attribute, GameCatalog, known_spells
from core.combat import AttackForecast, BattleUnit
from core.terrain import MovementType, TerrainType

PANEL_H = 124

MOVEMENT_LABEL = {
    MovementType.INFANTRY: tr('Infantaria'),
    MovementType.CAVALRY: tr('Cavalaria'),
    MovementType.FLYING: tr('Voador'),
    MovementType.AQUATIC: tr('Aquatico'),
}

COLORS = {
    "ally": (60, 110, 230),
    "enemy": (210, 50, 50),
    "acted": (90, 95, 115),
    "move": (70, 140, 255, 110),
    "enemy_move": (255, 70, 70, 90),
    "attack": (255, 60, 60, 120),
    "spell_range": (190, 110, 255, 90),
    "spell_area": (255, 160, 40, 150),
    "path": (255, 230, 80),
    "cursor": (255, 255, 255),
    "panel": (20, 24, 40),
    "panel_border": (200, 200, 220),
    "text": (240, 240, 240),
    "muted": (160, 165, 185),
    "disabled": (100, 100, 115),
    "good": (120, 220, 120),
    "bad": (255, 110, 110),
    "crit": (255, 200, 60),
    "hp": (90, 200, 90),
    "mp": (90, 140, 230),
    "sp": (232, 150, 40),      # ambar: SP das classes de combate
    "bar_bg": (60, 60, 70),
}


@dataclass
class Popup:
    pos: tuple[int, int]   # pixel central
    text: str
    color: tuple[int, int, int]
    timer: float = 1.2


class Hud:
    def __init__(self, map_px: tuple[int, int]):
        self.map_w, self.map_h = map_px
        self.font = Font(22)
        self.small = Font(18)
        self.title = Font(28)
        self.big = Font(30)

    # ---------- primitivas ----------
    def text(self, screen, text, pos, font=None, color=COLORS["text"]) -> pygame.Rect:
        surf = (font or self.font).render(text, True, color)
        return screen.blit(surf, pos)

    def text_right(self, screen, text, topright, font=None, color=COLORS["text"]) -> None:
        surf = (font or self.font).render(text, True, color)
        screen.blit(surf, surf.get_rect(topright=topright))

    def bar(self, screen, rect: pygame.Rect, ratio: float, color) -> None:
        pygame.draw.rect(screen, COLORS["bar_bg"], rect)
        fill = rect.copy()
        fill.w = round(rect.w * max(0.0, min(1.0, ratio)))
        pygame.draw.rect(screen, color, fill)

    def box(self, screen, rect: pygame.Rect) -> None:
        pygame.draw.rect(screen, COLORS["panel"], rect)
        pygame.draw.rect(screen, COLORS["panel_border"], rect, 2)

    # ---------- painel inferior ----------
    def panel(self, screen, terrain: TerrainType, unit: BattleUnit | None, help_text: str,
              affinity: bool = False) -> None:
        w, h = self.map_w, self.map_h
        rect = pygame.Rect(0, h, w, PANEL_H)
        pygame.draw.rect(screen, COLORS["panel"], rect)
        pygame.draw.line(screen, COLORS["panel_border"], rect.topleft, rect.topright, 2)

        x0, y0 = 12, h + 10
        self.text(screen, terrain.name, (x0, y0))
        self.text(screen, tr('Land Effect: {land_effect}%', land_effect=terrain.land_effect), (x0, y0 + 22))
        if terrain.hp_regen_pct:
            self.text(screen, tr('Regenera {hp_regen_pct}% HP', hp_regen_pct=terrain.hp_regen_pct), (x0, y0 + 44))
        costs = "  ".join(
            f"{MOVEMENT_LABEL[mt][:3]}:{terrain.move_cost(mt) if terrain.is_passable(mt) else 'X'}"
            for mt in MovementType
        )
        self.text(screen, tr('Custo  ') + costs, (x0, y0 + 66), self.small, COLORS["muted"])

        x1 = w // 2 - 40
        if unit:
            ch, st = unit.character, unit.character.stats
            self.text(screen, tr('{name}  -  {name2} Nv {level}', name=ch.name, name2=ch.char_class.name, level=ch.level)[:28], (x1, y0))
            self.text(screen, tr('HP {hp}/{max_hp}', hp=ch.hp, max_hp=st.max_hp), (x1, y0 + 22))
            self.bar(screen, pygame.Rect(x1 + 100, y0 + 26, 90, 8), ch.hp / max(1, st.max_hp), COLORS["hp"])
            from core.combat.skill_points import max_sp, uses_sp
            if uses_sp(unit):                       # classes de combate: SP enche ao acertar golpes
                top = max_sp(unit)
                self.text(screen, tr('SP {sp}/{max_sp}', sp=unit.sp, max_sp=top), (x1, y0 + 44))
                self.bar(screen, pygame.Rect(x1 + 100, y0 + 48, 90, 8), unit.sp / max(1, top), COLORS["sp"])
            elif st.max_mp:
                self.text(screen, tr('MP {mp}/{max_mp}', mp=ch.mp, max_mp=st.max_mp), (x1, y0 + 44))
                self.bar(screen, pygame.Rect(x1 + 100, y0 + 48, 90, 8), ch.mp / st.max_mp, COLORS["mp"])
            mov_txt = tr('{v}  MOV {mov}', v=MOVEMENT_LABEL[ch.movement], mov=st.mov)
            if affinity:
                aff = ch.char_class.affinity
                mov_txt += f" (+{max(1, round(st.mov * aff.mov_pct / 100))})"
            self.text(screen, mov_txt, (x1 + 200, y0 + 22), self.font, COLORS["good"] if affinity else COLORS["text"])
            if affinity:
                aff = ch.char_class.affinity
                self.text(screen, tr('Afinidade: ATQ +{attack_pct}%  HP +{hp_regen_pct}%/turno', attack_pct=aff.attack_pct, hp_regen_pct=aff.hp_regen_pct),
                          (x1 + 90, y0 + 46), self.small, COLORS["good"])
            if affinity:
                self.text(screen, tr('XP {xp}/{XP_PER_LEVEL}', xp=ch.xp, XP_PER_LEVEL=XP_PER_LEVEL), (x1, y0 + 46), self.small)
            else:
                self.text(screen, tr('XP {xp}/{XP_PER_LEVEL}', xp=ch.xp, XP_PER_LEVEL=XP_PER_LEVEL), (x1 + 200, y0 + 44))
            if getattr(unit, "buffs", None):                  # cancao do bardo ativa
                short = {"attack": "ATQ", "defense": "DEF", "agility": "AGI"}
                flag = {"poison": tr("VENENO"), "immune": tr("IMUNE"), "ward": tr("PROTEGIDO"), "stealth": tr("FURTIVA"),
                        "stun": tr("ATORDOADO"), "bleed": tr("SANGRANDO")}

                def label(b):
                    if b["stat"] == "puppet":
                        return tr('MARIONETE {turns}', turns=b["pct"])
                    if b["stat"] in flag:
                        return flag[b["stat"]]
                    return f"{short.get(b['stat'], b['stat'])}+{b['pct']}%"
                txt = " ".join(label(b) for b in unit.buffs)
                self.text(screen, txt, (x1 + 300, y0 + 2), self.small, COLORS["good"])
        self.text(screen, help_text, (x1, y0 + 66), self.small, COLORS["muted"])

    # ---------- ordem de turnos ----------
    def turn_strip(self, screen, round_no: int, current: BattleUnit | None,
                   upcoming: list[BattleUnit], objective: str = "") -> None:
        """Linha no rodape do painel: rodada, quem age agora e em seguida, objetivo."""
        y = self.map_h + PANEL_H - 22
        limit = self.map_w - 10
        if objective:
            txt = tr('Objetivo: {objective}', objective=objective)
            self.text_right(screen, txt, (self.map_w - 10, y), self.small, COLORS["path"])
            limit = self.map_w - 10 - self.small.size(txt)[0] - 16
        x = self.text(screen, tr('Rodada {round_no}   Ordem:', round_no=round_no), (12, y), self.small, COLORS["muted"]).right + 10
        r = 9
        for i, unit in enumerate(([current] if current else []) + upcoming):
            cx = x + i * (2 * r + 6) + r
            if cx + r + 4 > limit:          # nao invade o texto do objetivo
                break
            if i == 0:
                pygame.draw.circle(screen, COLORS["path"], (cx, y + 6), r + 3, 2)
            pygame.draw.circle(screen, COLORS[unit.team], (cx, y + 6), r)
            label = self.small.render(unit.name[0], True, COLORS["text"])
            screen.blit(label, label.get_rect(center=(cx, y + 6)))

    def banner(self, screen, title: str, good: bool, hint: str = tr('Pressione R para reiniciar'),
               subtitle: str = "") -> None:
        shade = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 150))
        screen.blit(shade, (0, 0))
        big = Font(72)
        surf = big.render(title, True, COLORS["good"] if good else COLORS["bad"])
        rect = surf.get_rect(center=(self.map_w // 2, self.map_h // 2 - 10))
        screen.blit(surf, rect)
        y = rect.bottom + 24
        if subtitle:
            sub = self.font.render(subtitle, True, COLORS["muted"])
            screen.blit(sub, sub.get_rect(center=(self.map_w // 2, y)))
            y += 28
        hint_surf = self.font.render(hint, True, COLORS["text"])
        screen.blit(hint_surf, hint_surf.get_rect(center=(self.map_w // 2, y)))

    def title_card(self, screen, title: str, lines: list[str]) -> None:
        shade = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 160))
        screen.blit(shade, (0, 0))
        big = Font(52)
        surf = big.render(title, True, COLORS["path"])
        rect = surf.get_rect(center=(self.map_w // 2, self.map_h // 2 - 40))
        screen.blit(surf, rect)
        for i, line in enumerate(lines):
            t = self.font.render(line, True, COLORS["text"])
            screen.blit(t, t.get_rect(center=(self.map_w // 2, rect.bottom + 24 + i * 26)))

    # ---------- menu ----------
    def menu(self, screen, title: str, items: list[tuple[str, bool]], index: int,
             unit_px: tuple[int, int]) -> None:
        """Menu no canto inferior do lado oposto a unidade, para nao cobrir a acao."""
        width = max(150, max(self.font.size(label)[0] for label, _ in items) + 44)
        height = 34 + 24 * len(items)
        x = self.map_w - width - 8 if unit_px[0] < self.map_w // 2 else 8
        rect = pygame.Rect(x, self.map_h - height - 8, width, height)
        self.box(screen, rect)
        self.text(screen, title, (rect.x + 12, rect.y + 8), self.font, COLORS["path"])
        for i, (label, enabled) in enumerate(items):
            y = rect.y + 32 + i * 24
            color = COLORS["text"] if enabled else COLORS["disabled"]
            if i == index:
                pygame.draw.polygon(screen, COLORS["path"], [(rect.x + 10, y + 3), (rect.x + 10, y + 13),
                                                             (rect.x + 17, y + 8)])
            self.text(screen, label, (rect.x + 24, y), self.font, color)

    # ---------- previsao de ataque ----------
    def attack_forecast(self, screen, att: BattleUnit, dfn: BattleUnit, fc: AttackForecast) -> None:
        rect = pygame.Rect(self.map_w - 290, 8, 282, 150 + (19 if fc.attack.style else 0))
        self.box(screen, rect)
        x, y = rect.x + 12, rect.y + 8
        self.text(screen, tr('{name}  vs  {name2}', name=att.name, name2=dfn.name), (x, y), self.font, COLORS["path"])
        a = fc.attack
        lines = [
            (tr('Acerto'), f"{a.hit_pct}%"),
            (tr('Dano'), tr('{damage}  (HP {hp})', damage=a.damage, hp=dfn.character.hp)),
            (tr('Critico'), f"{a.crit_pct}%"),
        ] + ([(tr('Golpe de lanca'), tr(a.style) + (tr('  (+15% dano)') if a.style == "Impacto" else tr('  (fura 50% DEF)')))]
             if a.style else []) + [
            (tr('Ataque duplo'), f"{fc.double_pct}%"),
        ]
        if fc.counter:
            c = fc.counter
            lines.append((tr('Contra-ataque'), tr('{counter_pct}%  ({hit_pct}% / {damage} dano)', counter_pct=fc.counter_pct, hit_pct=c.hit_pct, damage=c.damage)))
        else:
            lines.append((tr('Contra-ataque'), tr('fora de alcance')))
        lines.append((tr('Land Effect alvo'), f"{fc.defender_land_effect}%"))
        for i, (label, value) in enumerate(lines):
            self.text(screen, label, (x, y + 24 + i * 19), self.small, COLORS["muted"])
            self.text(screen, value, (x + 120, y + 24 + i * 19), self.small)

    def spell_preview(self, screen, title: str, lines: list[tuple[str, str, tuple]]) -> None:
        rect = pygame.Rect(self.map_w - 250, 8, 242, 36 + 19 * max(1, len(lines)))
        self.box(screen, rect)
        self.text(screen, title, (rect.x + 12, rect.y + 8), self.font, COLORS["path"])
        if not lines:
            self.text(screen, tr('Nenhum alvo na area'), (rect.x + 12, rect.y + 32), self.small, COLORS["muted"])
        for i, (name, value, color) in enumerate(lines):
            self.text(screen, name, (rect.x + 12, rect.y + 32 + i * 19), self.small)
            self.text(screen, value, (rect.x + 130, rect.y + 32 + i * 19), self.small, color)

    # ---------- log de combate ----------
    def combat_log(self, screen, lines: list[str]) -> None:
        if not lines:
            return
        width = min(self.map_w - 16, max(self.font.size(t)[0] for t in lines) + 24)
        rect = pygame.Rect(0, 0, width, 14 + 21 * len(lines))
        rect.midtop = (self.map_w // 2, 8)
        self.box(screen, rect)
        for i, line in enumerate(lines):
            self.text(screen, line, (rect.x + 12, rect.y + 8 + i * 21))

    def popups(self, screen, popups: list[Popup], offset: tuple[int, int] = (0, 0)) -> None:
        for p in popups:
            rise = int((1.2 - p.timer) * 24) + offset[1]
            surf = self.big.render(p.text, True, p.color)
            shadow = self.big.render(p.text, True, (0, 0, 0))
            r = surf.get_rect(center=(p.pos[0] - offset[0], p.pos[1] - 18 - rise))
            screen.blit(shadow, r.move(2, 2))
            screen.blit(surf, r)

    # ---------- ficha ----------
    def sheet(self, screen, unit: BattleUnit, catalog: GameCatalog) -> None:
        from core.combat.skill_points import max_sp, uses_sp
        ch, st = unit.character, unit.character.stats
        shade = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 140))
        screen.blit(shade, (0, 0))
        box = pygame.Rect(0, 0, 440, 412)
        box.center = (self.map_w // 2, self.map_h // 2)
        self.box(screen, box)

        x, y = box.x + 18, box.y + 14
        side = tr('Aliado') if unit.team == "ally" else tr('Inimigo')
        self.text(screen, f"{ch.name}  ({side})", (x, y), self.title)
        promo = ""
        if ch.char_class.promotes_to:
            promo = tr('  -  promove no Nv {promotion_level}', promotion_level=ch.char_class.promotion_level)
        elif ch.is_promoted:
            promo = tr('  -  promovido')
        self.text(screen, tr('{name}  Nv {level}  XP {xp}/{XP_PER_LEVEL}{promo}', name=ch.char_class.name, level=ch.level, xp=ch.xp, XP_PER_LEVEL=XP_PER_LEVEL, promo=promo),
                  (x, y + 28), self.font, COLORS["muted"])

        y1 = y + 62
        self.text(screen, tr('Atributos'), (x, y1), self.font, COLORS["path"])
        eff = ch.effective_attributes
        for i, a in enumerate(Attribute):
            row_y = y1 + 24 + i * 22
            bonus = eff[a] - ch.attributes[a]
            self.text(screen, a.value, (x, row_y), self.font, COLORS["muted"])
            self.text(screen, ATTRIBUTE_NAMES[a], (x + 40, row_y))
            self.text_right(screen, str(eff[a]), (x + 175, row_y))
            if bonus:
                self.text(screen, f"(+{bonus})", (x + 182, row_y), self.font, COLORS["good"])

        x2 = box.x + 240
        self.text(screen, tr('Derivados'), (x2, y1), self.font, COLORS["path"])
        derived = [
            ("HP", f"{ch.hp}/{st.max_hp}"),
            ("SP", f"{unit.sp}/{max_sp(unit)}") if uses_sp(unit) else ("MP", f"{ch.mp}/{st.max_mp}"),
            (tr('Ataque'), st.attack), (tr('Defesa'), st.defense), (tr('Poder mag.'), st.magic_power),
            (tr('Agilidade'), st.agility), (tr('Acerto'), st.hit), (tr('Esquiva'), st.evasion),
            (tr('Critico'), f"{st.crit}%"), ("MOV", st.mov), (tr('Aura lider'), f"+{st.leadership_aura}"),
        ]
        for i, (label, value) in enumerate(derived):
            self.text(screen, label, (x2, y1 + 24 + i * 20), self.small)
            self.text(screen, str(value), (x2 + 110, y1 + 24 + i * 20), self.small)

        ye = box.bottom - 94
        weapon = ch.weapon
        w_txt = (tr('{display_name} (alc. {min_range}-{max_range})', display_name=weapon.display_name, min_range=weapon.min_range, max_range=weapon.max_range) if weapon else "-")
        self.text(screen, tr('Arma: {w_txt}', w_txt=w_txt), (x, ye))
        eq_txt = ", ".join(a.name for a in ch.equipment.values()) or "-"
        self.text(screen, tr('Equip.: {eq_txt}', eq_txt=eq_txt)[:70], (x, ye + 22))
        spells = known_spells(ch, catalog)
        sp_txt = ", ".join(f"{catalog.get_spell(s).name} {lv}" for s, lv in spells.items()) or "-"
        self.text(screen, tr('Magias: {sp_txt}', sp_txt=sp_txt), (x, ye + 44))
        it_txt = ", ".join(catalog.get_consumable(i).name for i in ch.items) or "-"
        self.text(screen, tr('Itens: {it_txt}', it_txt=it_txt), (x, ye + 66))
