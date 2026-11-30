"""Painel "equipar agora?" que abre na loja logo depois de comprar uma arma ou um equipamento.

Lista quem pode usar o item (grupo em campo primeiro, depois a reserva), comecando por quem mais ganha.
Mostra o personagem como esta e como fica com o item (sprite e status), e o que ele deixa de usar.
Setas <- ->: outro personagem   Z: equipar (o item que sai vai para o inventario)   X: guardar no inventario.
A troca usa a mesma logica da tela de equipar do Quartel (EquipView).
"""
from __future__ import annotations

from core.i18n import tr

import pygame

from core.characters import Character, GameCatalog
from core.town import Inventory, ItemRef
from presentation.equip_view import ALL_SLOTS, STAT_LINES, EquipView
from presentation.hud import COLORS, Hud
from presentation.sprites import SpriteBank

CONFIRM = (pygame.K_z, pygame.K_RETURN, pygame.K_SPACE)
CANCEL = (pygame.K_x, pygame.K_ESCAPE)
SLOT_INDEX = {slot_id: i for i, (slot_id, _, _) in enumerate(ALL_SLOTS)}


def _slots_for(ch: Character, ref: ItemRef, catalog: GameCatalog) -> list[str]:
    """Partes do corpo onde `ch` pode usar o item. Quem usa duas armas pode escolher a mao (principal ou 2a)."""
    first = _slot_for(ch, ref, catalog)
    if first != "weapon" or ref.kind != "weapon":
        return [first] if first else []
    w = catalog.get_weapon(ref.id, ref.upgrade)
    two_handed = ch.weapon is not None and ch.char_class.hands(ch.weapon) == 2
    if ch.weapon is not None and not two_handed and ch.can_offhand(w):
        return ["weapon", "offhand"]
    return ["weapon"]


def _slot_for(ch: Character, ref: ItemRef, catalog: GameCatalog) -> str | None:
    """Parte do corpo onde `ch` usaria o item, ou None se nao pode usar."""
    if ref.kind == "weapon":
        w = catalog.get_weapon(ref.id, ref.upgrade)
        if ch.can_equip(w):
            return "weapon"
        two_handed = ch.weapon is not None and ch.char_class.hands(ch.weapon) == 2
        return "offhand" if ch.can_offhand(w) and not two_handed else None
    if ref.kind == "accessory":
        acc = catalog.get_accessory(ref.id)
        if not ch.can_wear(acc):
            return None
        if acc.kind == "shield":
            two_handed = ch.weapon is not None and ch.char_class.hands(ch.weapon) == 2
            return None if two_handed else "offhand"
        slots = ch.slots_for(acc)
        return (ch.free_slot(acc) or slots[0]) if slots else None
    return None


class BuyEquipPanel:
    def __init__(self, party: list[Character], reserve: list[Character], inventory: Inventory,
                 catalog: GameCatalog, sprites: SpriteBank, screen_size: tuple[int, int], ref: ItemRef,
                 title: str | None = None):
        self.inv, self.catalog, self.sprites, self.ref = inventory, catalog, sprites, ref
        self.title = title                                # None = "Comprou X! Equipar em quem?" (loja)
        self.party = party
        self.w, self.h = screen_size
        self.hud = Hud(screen_size)
        everyone = list(party) + list(reserve)
        self.view = EquipView(everyone, inventory, catalog, sprites, screen_size)
        self.cands: list[tuple[int, int]] = []          # (indice em everyone, indice do slot escolhido)
        self.hands: list[list[int]] = []                 # maos possiveis de cada candidato (Cima/Baixo troca)
        for i, ch in enumerate(everyone):
            slots = _slots_for(ch, ref, catalog)
            if slots:
                self.hands.append([SLOT_INDEX[sl] for sl in slots])
                self.cands.append((i, self.hands[-1][0]))
        self.index = 0
        if self.cands:                                    # comeca em quem mais ganha (grupo em campo desempata)
            self.index = max(range(len(self.cands)),
                             key=lambda k: (self._gain(k), everyone[self.cands[k][0]] in party, -k))
        self.done = False
        self.result = ""
        self.t = 0.0

    # ---------- consultas ----------
    def _select(self, k: int) -> None:
        self.view.who, self.view.slot_index = self.cands[k]

    def current(self) -> Character:
        self._select(self.index)
        return self.view.ch

    def compare(self, k: int | None = None):
        """(personagem, stats atuais, stats com o item, personagem-fantasma com o item, o que sai)."""
        self._select(self.index if k is None else k)
        ch = self.view.ch
        ghost = self.view.ghost(self.ref)
        replaced = self.view.equipped_in(self.view.slot[0])
        return ch, ch.stats, ghost.stats, ghost, replaced

    def _main_delta(self, cur, new, ch) -> tuple[str, int]:
        """Status que mais importa no item: magia para conjuradores com cajado, defesa em armaduras, senao ataque."""
        diffs = {attr: getattr(new, attr) - getattr(cur, attr) for _, attr in STAT_LINES}
        if self.ref.kind == "weapon":
            w = self.catalog.get_weapon(self.ref.id)
            attr = "magic_power" if w.magic and ch.char_class.uses_magic else "attack"
        else:
            attr = max(diffs, key=lambda a: abs(diffs[a])) if any(diffs.values()) else "defense"
        label = {a: lbl for lbl, a in STAT_LINES}[attr]
        return label, diffs[attr]

    def _gain(self, k: int) -> int:
        ch, cur, new, _, _ = self.compare(k)
        return self._main_delta(cur, new, ch)[1]

    # ---------- acoes ----------
    def _equip(self) -> None:
        ch = self.current()
        idx = max((i for i, r in enumerate(self.inv.items) if r == self.ref), default=None)
        if idx is None:
            self.result = tr('O item nao esta mais no inventario.')
            self.done = True
            return
        self.view.message = ""
        self.view._equip(idx)
        self.result = self.view.message or tr('{name} equipou {name2}.', name=ch.name, name2=self.ref.name(self.catalog))
        self.done = True

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN or not self.cands:
            return
        if event.key == pygame.K_LEFT:
            self.index = (self.index - 1) % len(self.cands)
        elif event.key == pygame.K_RIGHT:
            self.index = (self.index + 1) % len(self.cands)
        elif event.key in (pygame.K_UP, pygame.K_DOWN) and len(self.hands[self.index]) > 1:
            who, slot = self.cands[self.index]
            opts = self.hands[self.index]
            self.cands[self.index] = (who, opts[(opts.index(slot) + 1) % len(opts)])     # mao principal <-> 2a mao
        elif event.key in CONFIRM:
            self._equip()
        elif event.key in CANCEL:
            self.result = tr('{name} guardado no inventario.', name=self.ref.name(self.catalog))
            self.done = True

    def update(self, dt: float) -> None:
        self.t += dt

    # ---------- desenho ----------
    def draw(self, screen) -> None:
        hud = self.hud
        shade = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 150))
        screen.blit(shade, (0, 0))
        box = pygame.Rect(40, 30, self.w - 80, self.h - 60)
        hud.box(screen, box)
        name = self.ref.name(self.catalog)
        hud.text(screen, self.title or tr('Comprou {name}!  Equipar em quem?', name=name), (box.x + 16, box.y + 12),
                 hud.title, COLORS["path"])
        ch, cur, new, ghost, replaced = self.compare()
        party_txt = "" if ch in self.party else tr('  (reserva)')
        hud.text_right(screen, f"<  {self.index + 1}/{len(self.cands)}  >", (box.right - 16, box.y + 16), hud.font,
                       COLORS["path"])

        # antes -> depois (sprites grandes)
        top = box.y + 52
        frame = int(self.t * 2)
        size = min(150, box.h // 3)
        for i, (who, label) in enumerate(((ch, tr('Agora')), (ghost, tr('Com {name}', name=name)))):
            cx = box.x + box.w // 4 + i * box.w // 4 - (box.w // 16 if i == 0 else 0)
            spr = self.sprites.frame(self.sprites.id_for(who), "ally", frame, scale=2)
            spr = pygame.transform.scale(spr, (size, size * spr.get_height() // spr.get_width()))
            screen.blit(spr, spr.get_rect(midtop=(cx, top + 20)))
            t = hud.small.render(label, True, COLORS["muted"] if i == 0 else COLORS["good"])
            screen.blit(t, t.get_rect(midtop=(cx, top)))
        ax = box.x + box.w * 3 // 8 - box.w // 32
        pygame.draw.polygon(screen, COLORS["path"], [(ax - 12, top + 20 + size // 2 - 10), (ax - 12, top + 20 + size // 2 + 10),
                                                     (ax + 6, top + 20 + size // 2)])

        # ficha do personagem a direita
        info_x = box.x + box.w * 5 // 8
        hud.text(screen, f"{ch.name}{party_txt}", (info_x, top + 4), hud.title)
        hud.text(screen, tr('{name}  Nv {level}', name=ch.char_class.name, level=ch.level), (info_x, top + 34), hud.font, COLORS["muted"])
        slot_label = self.view.slot[2]
        hud.text(screen, f"{slot_label}: {replaced}", (info_x, top + 62), hud.font)
        if len(self.hands[self.index]) > 1:
            hud.text_right(screen, tr('Cima/Baixo: trocar de mao'), (box.right - 16, top + 64), hud.small, COLORS["path"])
        if replaced not in ("-", tr('(duas maos)')):
            hud.text(screen, tr('({replaced} volta ao inventario)', replaced=replaced), (info_x, top + 84), hud.small, COLORS["muted"])
        stat, d = self._main_delta(cur, new, ch)
        color = COLORS["good"] if d > 0 else COLORS["bad"] if d < 0 else COLORS["muted"]
        hud.text(screen, f"{stat} {'+' if d > 0 else ''}{d}" if d else tr('{stat} igual', stat=stat), (info_x, top + 110), hud.title, color)

        # tabela de status: atual -> com o item
        table = pygame.Rect(box.x + 16, top + size + 50, box.w - 32, 70)
        pygame.draw.rect(screen, (34, 40, 64), table)
        col_w = table.w // len(STAT_LINES)
        for i, (lbl, attr) in enumerate(STAT_LINES):
            x = table.x + 8 + i * col_w
            a, b = getattr(cur, attr), getattr(new, attr)
            hud.text(screen, lbl, (x, table.y + 6), hud.small, COLORS["muted"])
            hud.text(screen, f"{a}" if a == b else f"{a} > {b}", (x, table.y + 26), hud.small,
                     COLORS["text"] if a == b else COLORS["good"] if b > a else COLORS["bad"])
            if a != b:
                hud.text(screen, f"{'+' if b > a else ''}{b - a}", (x, table.y + 46), hud.small,
                         COLORS["good"] if b > a else COLORS["bad"])

        # todos os candidatos (miniaturas com o ganho principal)
        strip = pygame.Rect(box.x + 16, table.bottom + 14, box.w - 32, min(130, box.bottom - table.bottom - 48))
        n = len(self.cands)
        cell = min(110, strip.w // max(1, n))
        x0 = strip.centerx - cell * n // 2
        for k in range(n):
            who, c0, c1, _, _ = self.compare(k)
            stat_k, dk = self._main_delta(c0, c1, who)
            cx = x0 + k * cell + cell // 2
            if k == self.index:
                pygame.draw.rect(screen, (60, 72, 115), (cx - cell // 2 + 2, strip.y, cell - 4, strip.h), border_radius=6)
            spr = self.sprites.frame(self.sprites.id_for(who), "ally", frame)
            s = min(64, cell - 16)
            spr = pygame.transform.scale(spr, (s, s * spr.get_height() // spr.get_width()))
            screen.blit(spr, spr.get_rect(midtop=(cx, strip.y + 4)))
            lab = f"{'+' if dk > 0 else ''}{dk}" if dk else "="
            t = hud.small.render(lab, True, COLORS["good"] if dk > 0 else COLORS["bad"] if dk < 0 else COLORS["muted"])
            screen.blit(t, t.get_rect(midtop=(cx, strip.y + 6 + s)))
            nm = hud.small.render(who.name[:9], True, COLORS["text"] if who in self.party else COLORS["muted"])
            screen.blit(nm, nm.get_rect(midtop=(cx, strip.y + 24 + s)))
        self._select(self.index)
        hint = tr('<- ->: outro personagem    Z: equipar agora    X: guardar no inventario')
        if len(self.hands[self.index]) > 1:
            hint = tr('<- ->: personagem   Cima/Baixo: mao   Z: equipar   X: guardar')
        hud.text(screen, hint,
                 (box.x + 16, box.bottom - 26), hud.small, COLORS["muted"])
