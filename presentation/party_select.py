"""Selecao de grupo: todos os herois, agrupados por classe; escolha ate N para a proxima batalha.

Setas: navegar  Z: marcar/desmarcar  C: ficha  Enter: confirmar (quando houver pelo menos o minimo)  X: voltar (so no Quartel).
O lider e fixo. Pedidos: "party_ok" (confirmou) ou "party_cancel".
"""
from __future__ import annotations

from core.i18n import tr

import pygame

from core.characters import Character, GameCatalog, known_spells
from core.combat import BattleUnit
from core.events import CampaignState
from presentation.hud import COLORS, Hud
from presentation.sprites import SpriteBank

CONFIRM = (pygame.K_z, pygame.K_SPACE)
DONE = (pygame.K_RETURN, pygame.K_s)
CANCEL = (pygame.K_x, pygame.K_ESCAPE)

# ordem de exibicao dos grupos de classe (classe base -> rotulo)
CLASS_GROUPS = [
    (tr('Guerreiros'), {"warrior", "gladiator"}), (tr('Cavaleiros'), {"knight", "paladin"}),
    (tr('Alados'), {"winged_warrior", "sky_lord"}), (tr('Aquaticos'), {"merman", "tide_lord"}),
    (tr('Arqueiros'), {"archer", "sniper"}), (tr('Ladinos'), {"rogue", "assassin"}),
    (tr('Magos'), {"mage", "archmage"}), (tr('Necromantes'), {"necromancer", "lich"}),
    (tr('Clerigos'), {"priest", "bishop", "turtle_priest", "turtle_bishop"}), (tr('Monges'), {"monk", "dragon_master"}),
]


class PartySelectScene:
    def __init__(self, state: CampaignState, catalog: GameCatalog, sprites: SpriteBank, screen_size,
                 max_size: int, suggested: int, battle_name: str, can_cancel: bool = False,
                 before_battle: bool = False):
        self.state, self.catalog, self.sprites = state, catalog, sprites
        self.w, self.h = screen_size
        self.hud = Hud(screen_size)
        self.max_size, self.suggested, self.battle_name, self.can_cancel = max_size, suggested, battle_name, can_cancel
        self.before_battle = before_battle      # aberta ao entrar na batalha: Enter comeca a luta, X volta ao mapa
        self.request: str | None = None
        self.t = 0.0
        self.message = ""
        self.show_sheet = False
        # linhas: ("header", rotulo) | ("hero", Character)
        self.rows: list[tuple[str, object]] = []
        heroes = state.everyone
        for label, classes in CLASS_GROUPS:
            group = [c for c in heroes if c.char_class.id in classes]
            if group:
                self.rows.append(("header", label))
                self.rows += [("hero", c) for c in group]
        others = [c for c in heroes if not any(c.char_class.id in cl for _, cl in CLASS_GROUPS)]
        if others:
            self.rows.append(("header", tr('Outros')))
            self.rows += [("hero", c) for c in others]
        self.selected: list[str] = [c.name for c in state.party] or state.suggested_party(suggested)
        if state.leader and state.leader not in self.selected:
            self.selected.insert(0, state.leader)
        self.index = next(i for i, r in enumerate(self.rows) if r[0] == "hero")

    # ---------- consultas ----------
    @property
    def hero(self) -> Character | None:
        kind, val = self.rows[self.index]
        return val if kind == "hero" else None

    def _step(self, d: int) -> None:
        i = self.index
        for _ in range(len(self.rows)):
            i = (i + d) % len(self.rows)
            if self.rows[i][0] == "hero":
                self.index = i
                return

    # ---------- eventos ----------
    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        key = event.key
        if self.show_sheet:
            if key in CONFIRM + CANCEL + DONE + (pygame.K_c,):
                self.show_sheet = False
            return
        if key == pygame.K_UP:
            self._step(-1)
        elif key == pygame.K_DOWN:
            self._step(1)
        elif key == pygame.K_c:
            self.show_sheet = True
        elif key == pygame.K_l:
            self._make_leader()
        elif key in CONFIRM:
            self._toggle()
        elif key in DONE:
            if len(self.selected) < 1:
                self.message = tr('Escolha pelo menos um heroi.')
            else:
                self.state.set_party(self.selected)
                self.request = "party_ok"
        elif key in CANCEL and self.can_cancel:
            self.request = "party_cancel"

    def _make_leader(self) -> None:
        """Marca o heroi destacado como lider: ele aparece no mapa e nas cidades e nao pode cair na batalha."""
        ch = self.hero
        if ch is None or ch.name == self.state.leader:
            return
        if ch.name not in self.selected:
            if len(self.selected) >= self.max_size:
                self.message = tr('Maximo de {max_size}: desmarque alguem antes.', max_size=self.max_size)
                return
            self.selected.append(ch.name)
        self.state.leader = ch.name
        self.message = tr('{name} agora e o lider do grupo.', name=ch.name)

    def _toggle(self) -> None:
        ch = self.hero
        if ch is None:
            return
        if ch.name == self.state.leader:
            self.message = tr('{name} e o lider e sempre vai.', name=ch.name)
            return
        if ch.name in self.selected:
            self.selected.remove(ch.name)
            self.message = ""
        elif len(self.selected) >= self.max_size:
            self.message = tr('Maximo de {max_size} para esta batalha.', max_size=self.max_size)
        else:
            self.selected.append(ch.name)
            self.message = ""

    def update(self, dt: float) -> None:
        self.t += dt

    # ---------- desenho ----------
    def draw(self, screen) -> None:
        for y in range(self.h):
            k = y / self.h
            pygame.draw.line(screen, (int(24 + 20 * k), int(28 + 24 * k), int(56 + 36 * k)), (0, y), (self.w, y))
        hud = self.hud
        hud.text(screen, tr('Quem vai para a batalha?') if self.before_battle else tr('Formacao do grupo'), (16, 10),
                 hud.title, COLORS["path"])
        hud.text(screen, tr('Proxima batalha: {battle_name}   -   vagas: {len}/{max_size}   (sugerido: {suggested})', battle_name=self.battle_name, len=len(self.selected), max_size=self.max_size, suggested=self.suggested), (16, 36), hud.small, COLORS["muted"])

        left = pygame.Rect(12, 60, 300, self.h - 60 - 92)
        hud.box(screen, left)
        row_h = 22
        visible = (left.h - 16) // row_h
        start = max(0, min(self.index - visible // 2, len(self.rows) - visible))
        for r, (kind, val) in enumerate(self.rows[start:start + visible]):
            i = start + r
            y = left.y + 8 + r * row_h
            if kind == "header":
                hud.text(screen, val, (left.x + 10, y + 2), hud.small, COLORS["path"])
                pygame.draw.line(screen, COLORS["panel_border"], (left.x + 70, y + 10), (left.right - 10, y + 10))
                continue
            ch = val
            on = ch.name in self.selected
            if i == self.index:
                pygame.draw.rect(screen, (50, 60, 95), (left.x + 4, y - 1, left.w - 8, row_h))
            mark = tr('[L]') if ch.name == self.state.leader else (tr('[x]') if on else "[ ]")
            color = COLORS["good"] if on else COLORS["muted"]
            hud.text(screen, mark, (left.x + 14, y + 2), hud.small, color)
            hud.text(screen, tr('{name}  {name2} Nv {level}', name=ch.name, name2=ch.char_class.name, level=ch.level), (left.x + 46, y + 1), hud.font,
                     COLORS["text"] if on else COLORS["muted"])

        right = pygame.Rect(324, 60, self.w - 336, self.h - 60 - 92)
        hud.box(screen, right)
        ch = self.hero
        if ch:
            spr = self.sprites.frame(self.sprites.id_for(ch), "ally", int(self.t * 2), scale=2)
            screen.blit(spr, (right.x + 14, right.y + 10))
            st = ch.stats
            x, y = right.x + 150, right.y + 14
            hud.text(screen, ch.name, (x, y), hud.title)
            hud.text(screen, tr('{name}  Nv {level}', name=ch.char_class.name, level=ch.level), (x, y + 28), hud.font, COLORS["muted"])
            lines = [tr('HP {max_hp}   MP {max_mp}', max_hp=st.max_hp, max_mp=st.max_mp), tr('ATQ {attack}   DEF {defense}   MAG {magic_power}', attack=st.attack, defense=st.defense, magic_power=st.magic_power),
                     tr('AGI {agility}   MOV {mov}   ACERTO {hit}', agility=st.agility, mov=st.mov, hit=st.hit), tr('Arma: {v}', v=ch.weapon.display_name if ch.weapon else '-')]
            sp = known_spells(ch, self.catalog)
            lines.append(tr('Magias: ') + (", ".join(f"{self.catalog.get_spell(s).name} {lv}" for s, lv in sp.items()) or "-"))
            aff = ch.char_class.affinity
            if aff:
                lines.append(tr('Afinidade: {join} (+{attack_pct}% ATQ, +{mov_pct}% MOV)', join=', '.join(aff.terrains), attack_pct=aff.attack_pct, mov_pct=aff.mov_pct))
            for i, line in enumerate(lines):
                hud.text(screen, line[:46], (right.x + 14, right.y + 150 + i * 22), hud.small)
            team = [self.rows[i][1] for i in range(len(self.rows)) if self.rows[i][0] == "hero" and self.rows[i][1].name in self.selected]
            hud.text(screen, tr('Grupo:'), (right.x + 14, right.bottom - 90), hud.small, COLORS["path"])
            step = min(34, (right.w - 28 - 32) // max(1, len(team) - 1)) if len(team) > 1 else 34   # cabe na caixa
            for i, c in enumerate(team):
                s = self.sprites.frame(self.sprites.id_for(c), "ally", int(self.t * 2 + i) % 2)
                if s.get_width() > 32:
                    s = pygame.transform.scale(s, (32, 32 * s.get_height() // s.get_width()))
                screen.blit(s, (right.x + 14 + i * step, right.bottom - 72))

        foot = pygame.Rect(12, self.h - 84, self.w - 24, 72)
        hud.box(screen, foot)
        if self.message:
            hud.text(screen, self.message, (foot.x + 10, foot.y + 8), hud.font, COLORS["bad"])
        if self.before_battle:
            hint = tr('Setas: escolher   Z: marcar   L: lider   C: ficha   Enter: comecar a batalha   X: mapa')
        else:
            hint = tr('Setas: escolher   Z: marcar   L: lider   C: ficha   Enter: confirmar') + (tr('   X: voltar') if self.can_cancel else "")
        hud.text(screen, hint, (foot.x + 10, foot.bottom - 24), hud.small, COLORS["muted"])
        if self.show_sheet and ch:
            hud.sheet(screen, BattleUnit(ch, (0, 0), "ally"), self.catalog, self.sprites)
