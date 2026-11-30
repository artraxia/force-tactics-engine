"""Tela de equipar: partes do corpo a esquerda, inventario do grupo a direita.

Controles: setas cima/baixo escolhem a parte do corpo (ou o item, quando o foco esta a direita);
esquerda/direita trocam de personagem; Z abre o inventario filtrado para aquela parte e equipa;
D desequipa (manda o item para o inventario); C mostra a ficha; X volta.
"""
from __future__ import annotations

from core.i18n import tr

import pygame

from core.characters import EQUIP_SLOTS, KIND_LABEL, MAX_ITEMS, Character, GameCatalog
from core.combat import BattleUnit
from core.town import Inventory, ItemRef
from presentation.hud import COLORS, Hud
from presentation.sprites import SpriteBank

CONFIRM = (pygame.K_z, pygame.K_RETURN, pygame.K_SPACE)
CANCEL = (pygame.K_x, pygame.K_ESCAPE)

# (slot_id, tipo de item aceito, rotulo)
BODY_SLOTS: list[tuple[str, str, str]] = [("weapon", "weapon", tr('Arma')), ("offhand", "offhand", tr('Mao secundaria'))] + \
    [(slot, "accessory", label) for slot, _kind, label in EQUIP_SLOTS if slot != "offhand"]
BAG_SLOTS = [(f"bag{i}", "consumable", tr('Bolsa {v}', v=i + 1)) for i in range(MAX_ITEMS)]
ALL_SLOTS = BODY_SLOTS + BAG_SLOTS

STAT_LINES = (("HP", "max_hp"), ("MP", "max_mp"), (tr('Ataque'), "attack"), (tr('Defesa'), "defense"),
              (tr('P. mag.'), "magic_power"), (tr('Agil.'), "agility"), (tr('Acerto'), "hit"), (tr('Crit.'), "crit"), ("MOV", "mov"))


class EquipView:
    def __init__(self, party: list[Character], inventory: Inventory, catalog: GameCatalog, sprites: SpriteBank,
                 screen_size: tuple[int, int], index: int = 0):
        self.party, self.inv, self.catalog, self.sprites = party, inventory, catalog, sprites
        self.w, self.h = screen_size
        self.hud = Hud(screen_size)
        self.who = index
        self.slot_index = 0
        self.focus_right = False
        self.list_index = 0
        self.message = ""
        self.show_sheet = False
        self.done = False
        self.t = 0.0

    # ---------- consultas ----------
    @property
    def ch(self) -> Character:
        return self.party[self.who]

    @property
    def slot(self) -> tuple[str, str, str]:
        return ALL_SLOTS[self.slot_index]

    def equipped_in(self, slot_id: str) -> str:
        ch = self.ch
        if slot_id == "weapon":
            return ch.weapon.display_name if ch.weapon else "-"
        if slot_id.startswith("bag"):
            i = int(slot_id[3:])
            return self.catalog.get_consumable(ch.items[i]).name if i < len(ch.items) else "-"
        if slot_id == "offhand":
            if ch.weapon is not None and ch.char_class.hands(ch.weapon) == 2:
                return tr('(duas maos)')
            if ch.offhand is not None:
                return ch.offhand.display_name
        acc = ch.equipment.get(slot_id)
        return acc.name if acc else "-"

    def candidates(self) -> list[tuple[int, ItemRef]]:
        """Itens do inventario que encaixam na parte do corpo selecionada."""
        slot_id, kind, _ = self.slot
        ch = self.ch
        out = []
        if kind == "offhand":        # escudo ou 2a arma de uma mao (nada se a arma principal usa as duas maos)
            if ch.weapon is not None and ch.char_class.hands(ch.weapon) == 2:
                return []
            for i, ref in enumerate(self.inv.items):
                if ref.kind == "weapon" and ch.can_offhand(self.catalog.get_weapon(ref.id)):
                    out.append((i, ref))
                elif ref.kind == "accessory":
                    acc = self.catalog.get_accessory(ref.id)
                    if acc.kind == "shield" and ch.can_wear(acc):
                        out.append((i, ref))
            return out
        for i, ref in self.inv.of_kind(kind):
            if kind == "weapon" and not ch.can_equip(self.catalog.get_weapon(ref.id)):
                continue
            if kind != "weapon" and kind != "consumable":
                acc = self.catalog.get_accessory(ref.id)
                if acc.kind != _slot_kind(slot_id) or not ch.can_wear(acc):
                    continue
            out.append((i, ref))
        return out

    def preview_stats(self, ref: ItemRef | None):
        """Stats do personagem com `ref` equipado no slot atual (sem alterar nada)."""
        return self.ghost(ref).stats

    def ghost(self, ref: ItemRef | None) -> Character:
        """Copia do personagem com `ref` equipado no slot atual (para previa de stats e de sprite)."""
        ch = self.ch
        slot_id, kind, _ = self.slot
        if ref is None or kind == "consumable":
            return ch
        import copy
        ghost = copy.copy(ch)
        ghost.equipment = dict(ch.equipment)
        if kind == "weapon":
            ghost.weapon = self.catalog.get_weapon(ref.id, ref.upgrade)
            if ghost.char_class.hands(ghost.weapon) == 2:
                ghost.offhand = None
                ghost.equipment.pop("offhand", None)
        elif kind == "offhand":
            ghost.offhand = None
            ghost.equipment.pop("offhand", None)
            if ref.kind == "weapon":
                ghost.offhand = self.catalog.get_weapon(ref.id, ref.upgrade)
            else:
                ghost.equipment["offhand"] = self.catalog.get_accessory(ref.id)
        else:
            ghost.equipment[slot_id] = self.catalog.get_accessory(ref.id)
        return ghost

    # ---------- acoes ----------
    def _equip(self, inv_index: int) -> None:
        ch = self.ch
        slot_id, kind, _ = self.slot
        ref = self.inv.items[inv_index]
        if kind == "consumable":
            i = int(slot_id[3:])
            self.inv.remove(inv_index)
            if i < len(ch.items):
                old = ch.items[i]
                ch.items[i] = ref.id
                self.inv.add(ItemRef("consumable", old))
            else:
                ch.items.append(ref.id)
        elif kind == "weapon":
            new = self.catalog.get_weapon(ref.id, ref.upgrade)
            freed = []
            if ch.char_class.hands(new) == 2 and ch.offhand_busy:     # arma de duas maos: a mao secundaria volta ao inventario
                from core.town.inventory import MAX_INVENTORY
                if len(self.inv.items) + 2 > MAX_INVENTORY:
                    self.message = tr('Inventario cheio para guardar a mao secundaria.')
                    return
                freed = ch.clear_offhand()
            self.inv.remove(inv_index)
            old = ch.equip_weapon(new)
            for item in ([old] if old else []) + freed:
                self.inv.add(ItemRef.of_weapon(item) if hasattr(item, "attack") else ItemRef.of_accessory(item))
        elif kind == "offhand":
            self.inv.remove(inv_index)
            if ref.kind == "weapon":
                freed = ch.equip_offhand(self.catalog.get_weapon(ref.id, ref.upgrade))
            else:
                freed = ch.clear_offhand()
                ch.equip_accessory(self.catalog.get_accessory(ref.id), "offhand")
            for item in freed:
                self.inv.add(ItemRef.of_weapon(item) if hasattr(item, "attack") else ItemRef.of_accessory(item))
        else:
            self.inv.remove(inv_index)
            old = ch.equip_accessory(self.catalog.get_accessory(ref.id), slot_id)
            if old:
                self.inv.add(ItemRef.of_accessory(old))
        self.message = tr('{name} equipou {name2}.', name=ch.name, name2=ref.name(self.catalog))

    def _unequip(self) -> None:
        ch = self.ch
        slot_id, kind, _ = self.slot
        if self.inv.is_full:
            self.message = tr('Inventario cheio.')
            return
        if kind == "weapon" and ch.weapon:
            self.inv.add(ItemRef.of_weapon(ch.equip_weapon(None)))
        elif kind == "offhand" and ch.offhand_busy:
            for item in ch.clear_offhand():
                self.inv.add(ItemRef.of_weapon(item) if hasattr(item, "attack") else ItemRef.of_accessory(item))
        elif kind == "consumable":
            i = int(slot_id[3:])
            if i < len(ch.items):
                self.inv.add(ItemRef("consumable", ch.remove_item(i)))
        elif slot_id in ch.equipment:
            self.inv.add(ItemRef.of_accessory(ch.equip_accessory(None, slot_id)))
        else:
            return
        self.message = tr('Item guardado no inventario.')

    # ---------- eventos ----------
    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        key = event.key
        if self.show_sheet:
            if key in CONFIRM + CANCEL + (pygame.K_c,):
                self.show_sheet = False
            return
        if key == pygame.K_c:
            self.show_sheet = True
            return
        if self.focus_right:
            cands = self.candidates()
            if key == pygame.K_UP and cands:
                self.list_index = (self.list_index - 1) % len(cands)
            elif key == pygame.K_DOWN and cands:
                self.list_index = (self.list_index + 1) % len(cands)
            elif key in CONFIRM and cands:
                self._equip(cands[self.list_index][0])
                self.focus_right = False
            elif key in CANCEL:
                self.focus_right = False
            return
        if key == pygame.K_UP:
            self.slot_index = (self.slot_index - 1) % len(ALL_SLOTS)
        elif key == pygame.K_DOWN:
            self.slot_index = (self.slot_index + 1) % len(ALL_SLOTS)
        elif key == pygame.K_LEFT:
            self.who = (self.who - 1) % len(self.party)
        elif key == pygame.K_RIGHT:
            self.who = (self.who + 1) % len(self.party)
        elif key in CONFIRM:
            if self.candidates():
                self.focus_right, self.list_index = True, 0
            else:
                self.message = tr('Nada no inventario encaixa aqui.')
        elif key == pygame.K_d:
            self._unequip()
        elif key in CANCEL:
            self.done = True

    def update(self, dt: float) -> None:
        self.t += dt

    # ---------- desenho ----------
    def draw(self, screen) -> None:
        screen.fill((26, 30, 48))
        ch, hud = self.ch, self.hud
        # cabecalho
        spr = self.sprites.frame(self.sprites.id_for(ch), "ally", int(self.t * 2))
        screen.blit(spr, (14, 4))
        hud.text(screen, tr('< {name} >   {name2} Nv {level}', name=ch.name, name2=ch.char_class.name, level=ch.level), (52, 10), hud.title)
        hud.text_right(screen, tr('Ouro: {gold}', gold=self.inv.gold), (self.w - 16, 14), hud.font, COLORS["path"])

        # coluna esquerda: corpo
        left = pygame.Rect(12, 44, self.w // 2 - 20, self.h - 44 - 126)
        hud.box(screen, left)
        hud.text(screen, tr('Corpo'), (left.x + 10, left.y + 6), hud.font, COLORS["path"])
        row_h = 22
        for i, (slot_id, kind, label) in enumerate(ALL_SLOTS):
            y = left.y + 28 + i * row_h
            if slot_id == "bag0":
                pygame.draw.line(screen, COLORS["panel_border"], (left.x + 6, y - 3), (left.right - 6, y - 3))
            selected = i == self.slot_index and not self.focus_right
            if i == self.slot_index:
                pygame.draw.rect(screen, (50, 60, 95), (left.x + 4, y - 2, left.w - 8, row_h))
            color = COLORS["text"] if selected else COLORS["muted"]
            hud.text(screen, label, (left.x + 12, y), hud.small, color)
            hud.text(screen, self.equipped_in(slot_id), (left.x + 120, y), hud.small, COLORS["text"])

        # coluna direita: inventario filtrado
        right = pygame.Rect(self.w // 2 + 8, 44, self.w // 2 - 20, self.h - 44 - 126)
        hud.box(screen, right)
        slot_id, kind, label = self.slot
        kind_txt = {"weapon": tr('Armas'), "consumable": tr('Consumiveis'), "offhand": tr('Escudo ou 2a arma')}.get(
            kind, KIND_LABEL.get(_slot_kind(slot_id), "") + "s")
        hud.text(screen, tr('Inventario - {kind_txt}', kind_txt=kind_txt), (right.x + 10, right.y + 6), hud.font, COLORS["path"])
        cands = self.candidates()
        if not cands:
            hud.text(screen, tr('(nada compativel)'), (right.x + 12, right.y + 30), hud.small, COLORS["muted"])
        visible = 16
        start = max(0, min(self.list_index - visible + 1, len(cands) - visible)) if self.focus_right else 0
        for row, (inv_i, ref) in enumerate(cands[start:start + visible]):
            y = right.y + 28 + row * row_h
            is_sel = self.focus_right and start + row == self.list_index
            if is_sel:
                pygame.draw.rect(screen, (50, 60, 95), (right.x + 4, y - 2, right.w - 8, row_h))
            hud.text(screen, ref.name(self.catalog), (right.x + 12, y), hud.small,
                     COLORS["text"] if self.focus_right else COLORS["muted"])
        if len(cands) > visible:
            hud.text_right(screen, f"{start + 1}-{min(len(cands), start + visible)}/{len(cands)}",
                           (right.right - 8, right.y + 8), hud.small, COLORS["muted"])

        # rodape: comparacao de stats
        foot = pygame.Rect(12, self.h - 114, self.w - 24, 104)
        hud.box(screen, foot)
        hovered = cands[self.list_index][1] if self.focus_right and cands else None
        cur, new = ch.stats, self.preview_stats(hovered)
        hud.text(screen, tr('Atual') + (tr('  ->  com ') + hovered.name(self.catalog) if hovered else ""),
                 (foot.x + 10, foot.y + 6), hud.small, COLORS["path"])
        col_w = (foot.w - 20) // len(STAT_LINES)
        for i, (lbl, attr) in enumerate(STAT_LINES):
            x = foot.x + 10 + i * col_w
            a, b = getattr(cur, attr), getattr(new, attr)
            hud.text(screen, lbl, (x, foot.y + 26), hud.small, COLORS["muted"])
            hud.text(screen, str(a), (x, foot.y + 44), hud.small)
            if hovered and b != a:
                hud.text(screen, f"{'+' if b > a else ''}{b - a}", (x, foot.y + 62), hud.small,
                         COLORS["good"] if b > a else COLORS["bad"])
        hint = self.message or (tr('Setas: parte do corpo / <- -> personagem   Z: escolher item   D: tirar   C: ficha   X: voltar')
                                if not self.focus_right else tr('Setas: item   Z: equipar   X: voltar'))
        hud.text(screen, hint, (foot.x + 10, foot.bottom - 20), hud.small, COLORS["muted"])
        if self.show_sheet:
            hud.sheet(screen, BattleUnit(ch, (0, 0), "ally"), self.catalog, self.sprites)


def _slot_kind(slot_id: str) -> str:
    for slot, kind, _ in EQUIP_SLOTS:
        if slot == slot_id:
            return kind
    return slot_id
