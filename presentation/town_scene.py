"""Cidade entre batalhas: Loja de Armas, Loja de Armaduras (acessorios), Loja de Itens (consumiveis e materiais), Ferreiro, Igreja, Quartel (equipar) e Seguir viagem.

Menus por teclado: setas, Z confirma, X volta. Pedidos para o Game: "save" (igreja) e "depart".
"""
from __future__ import annotations

from core.i18n import tr

from enum import Enum, auto
from pathlib import Path

import pygame

from core.characters import Character, GameCatalog, Weapon, can_promote, promote
from core.events import BattleDefinition, CampaignState
from core.town import (
    ItemRef, buy, buy_price, can_afford, can_buy, leader_discount, reforge, reforge_cost, sell, sell_price,
    upgrade, upgrade_cost,
)
from presentation.equip_view import CANCEL, CONFIRM, EquipView
from presentation.hud import COLORS, Hud
from presentation.sfx import SFX
from presentation.sprites import SpriteBank

# Ilustracao do vendedor no topo do painel (tools/build_shop_banners.py); sem arquivo, o painel fica como antes.
BANNER_DIR = Path(__file__).resolve().parent.parent / "assets/shops"
BANNER_FILES = {"weapons": "loja_armas", "armors": "loja_armaduras", "items": "loja_itens", "forge": "ferreiro"}
_BANNERS: dict[str, pygame.Surface | None] = {}


ICON_DIR = Path(__file__).resolve().parent.parent / "assets/icons"
ICON_BOX = 58
_ICONS: dict[str, pygame.Surface | None] = {}


def item_icon(item_id: str) -> pygame.Surface | None:
    """Imagem do item (assets/icons/<id>.png), ja no tamanho do quadro; None se ainda nao existe."""
    if item_id not in _ICONS:
        path = ICON_DIR / f"{item_id}.png"
        try:
            img = pygame.image.load(str(path)).convert_alpha() if path.is_file() else None
        except pygame.error:
            img = None
        if img is not None and img.get_size() != (ICON_BOX - 6, ICON_BOX - 6):
            img = pygame.transform.scale(img, (ICON_BOX - 6, ICON_BOX - 6))
        _ICONS[item_id] = img
    return _ICONS[item_id]


def shop_banner(kind: str) -> pygame.Surface | None:
    if kind not in _BANNERS:
        path = BANNER_DIR / f"{BANNER_FILES.get(kind, '')}.png"
        try:
            _BANNERS[kind] = pygame.image.load(str(path)).convert() if path.is_file() else None
        except pygame.error:
            _BANNERS[kind] = None
    return _BANNERS[kind]


class Mode(Enum):
    MAIN = auto()
    SHOP = auto()
    FORGE = auto()
    CHURCH = auto()
    BARRACKS = auto()
    EQUIP = auto()
    CHEST = auto()       # bau: tudo o que esta guardado (nao equipado), mais novos primeiro, comparado ao equipado


class TownScene:
    def __init__(self, state: CampaignState, defn: BattleDefinition, catalog: GameCatalog, sprites: SpriteBank,
                 screen_size: tuple[int, int], rewards: list[str] | None = None, camp: bool = False,
                 next_name: str | None = None):
        self.state, self.defn, self.catalog, self.sprites = state, defn, catalog, sprites
        self.next_name = next_name or defn.name
        self.w, self.h = screen_size
        self.hud = Hud(screen_size)
        self.camp = camp or not defn.town
        self.town = {"name": tr('Acampamento'), "weapons": [], "items": [], "materials": [],
                     "greeting": tr('O grupo monta acampamento a beira da estrada.')} if self.camp else defn.town
        self.request: str | None = None
        self.mode = Mode.MAIN
        self.index = 0
        self.sub_index = 0
        self.tab = 0                     # loja: 0 comprar / 1 vender ; ferreiro: 0 aprimorar / 1 reforjar
        self.shop_kind = "weapons"
        self.chest_filter = 0            # bau: 0 tudo / 1 armas / 2 equipamentos / 3 itens
        self.message = ""
        self.rewards = rewards or []     # relatorio da batalha anterior (mostrado na chegada)
        self.equip: EquipView | None = None
        self.buy_equip = None            # painel "equipar agora?" depois de comprar arma/equipamento
        self.status = None               # tela de status do elenco (menu "Status")
        self.t = 0.0
        self.main_items = [(tr('Loja de Armas'), "weapons"), (tr('Loja de Armaduras'), "armors"), (tr('Loja de Itens'), "items"),
                           (tr('Ferreiro'), "forge"),
                           (tr('Igreja'), "church"), (tr('Bau'), "chest"), (tr('Quartel (equipar)'), "barracks"),
                           (tr('Status'), "status"), (tr('Seguir viagem'), "depart")]
        if self.camp:     # acampamento: sem lojas nem ferreiro
            self.main_items = [(tr('Bau'), "chest"), (tr('Quartel (equipar)'), "barracks"), (tr('Status'), "status"),
                               (tr('Igreja'), "church"), (tr('Voltar ao mapa'), "depart")]

    # ---------- consultas ----------
    @property
    def inv(self):
        return self.state.inventory

    @property
    def discount(self) -> int:
        return leader_discount(self.state.party)

    def shop_offers(self) -> list[ItemRef]:
        if self.shop_kind == "weapons":
            order = ("sword", "greatsword", "axe", "maul", "lance", "spear", "dagger", "bow", "crossbow", "fist",
                     "rod", "staff")
            ws = [w for w in self.town.get("weapons", []) if w in self.catalog.weapons]

            def key(wid):
                w = self.catalog.weapons[wid]
                return (order.index(w.type) if w.type in order else 99, w.tier, w.attack + w.magic)
            return [ItemRef("weapon", w) for w in sorted(ws, key=key)]
        # a cidade tem uma lista so de itens; cada loja vende a sua parte
        if self.shop_kind == "armors":      # armaduras, mantos, aneis, colares, brincos, tiaras, camisas
            return [ItemRef("accessory", i) for i in self.town.get("items", []) if i in self.catalog.accessories]
        offers = [ItemRef("consumable", i) for i in self.town.get("items", []) if i not in self.catalog.accessories]
        offers += [ItemRef("material", m) for m in self.town.get("materials", [])]
        return offers

    def shop_rows(self) -> list[tuple[str, str, bool, object]]:
        """(nome, preco, habilitado, payload) da aba atual."""
        rows = []
        if self.tab == 0:
            for ref in self.shop_offers():
                price = buy_price(ref, self.catalog, self.discount)
                rows.append((ref.name(self.catalog), f"{price}", can_buy(self.inv, ref, self.catalog, self.discount) is None, ref))
        else:
            for i, ref in enumerate(self.inv.items):
                rows.append((ref.name(self.catalog), f"{sell_price(ref, self.catalog)}", True, i))
        return rows

    CHEST_FILTERS = ((None, "Tudo"), ("weapon", "Armas"), ("accessory", "Equipamentos"), ("consumable", "Itens"))

    def chest_rows(self) -> list[tuple[str, str, bool, object]]:
        """Bau: itens guardados, os mais novos primeiro. Em destaque (claro) o que melhora alguem do grupo;
        a direita, quem mais ganha. Consumiveis mostram o efeito."""
        kind = self.CHEST_FILTERS[self.chest_filter][0]
        rows = []
        for ref in reversed(self.inv.items):           # o inventario cresce no fim: de tras para frente = mais novo
            if kind and ref.kind != kind:
                continue
            if ref.kind == "consumable":
                rows.append((ref.name(self.catalog), consumable_effect(self.catalog.get_consumable(ref.id)), True, ref))
                continue
            best = max(self._compare_cells(ref), key=lambda c: c[1], default=None)
            if best is not None and best[1] > 0:
                rows.append((ref.name(self.catalog), tr('{label} {name}', label=best[2], name=best[0].name), True, ref))
            else:
                rows.append((ref.name(self.catalog), tr('nao melhora ninguem') if best else tr('ninguem usa'), False, ref))
        return rows

    def forge_rows(self) -> list[tuple[str, str, bool, object]]:
        """Armas equipadas pelo grupo e no inventario. payload = ("party", idx) | ("inv", idx)."""
        rows = []
        for i, ch in enumerate(self.state.party):
            if ch.weapon:
                rows.append(self._forge_row(ch.weapon, f"{ch.weapon.display_name}  ({ch.name})", ("party", i)))
        for i, ref in self.inv.of_kind("weapon"):
            rows.append(self._forge_row(self.catalog.get_weapon(ref.id, ref.upgrade), ref.name(self.catalog), ("inv", i)))
        return rows

    def _forge_row(self, w: Weapon, label: str, payload) -> tuple[str, str, bool, object]:
        cost = upgrade_cost(w) if self.tab == 0 else reforge_cost(w, self.catalog)
        if cost is None:
            return (label, tr('maximo') if self.tab == 0 else "-", False, payload)
        ok = can_afford(self.inv, cost) is None
        return (label, tr('{gold} ouro', gold=cost.gold), ok, payload)

    def church_rows(self) -> list[tuple[str, str, bool, object]]:
        rows = []
        for i, ch in enumerate(self.state.party):
            if ch.char_class.promotes_to:
                ok = can_promote(ch)
                info = tr('promover -> {name}', name=self.catalog.get_class(ch.char_class.promotes_to).name) if ok \
                    else tr('promove no Nv {promotion_level}', promotion_level=ch.char_class.promotion_level)
            else:
                ok, info = False, tr('ja promovido')
            rows.append((tr('{name}  {name2} Nv {level}', name=ch.name, name2=ch.char_class.name, level=ch.level), info, ok, ("promote", i)))
        rows.append((tr('Salvar o jogo'), "", True, ("save", None)))
        return rows

    def rows(self) -> list[tuple[str, str, bool, object]]:
        if self.mode == Mode.SHOP:
            return self.shop_rows()
        if self.mode == Mode.FORGE:
            return self.forge_rows()
        if self.mode == Mode.CHURCH:
            return self.church_rows()
        if self.mode == Mode.CHEST:
            return self.chest_rows()
        if self.mode == Mode.BARRACKS:
            rows = [(tr('Formacao do grupo'), tr('{len} em campo, {len2} na reserva', len=len(self.state.party), len2=len(self.state.reserve)), True, ("formation", None))]
            rows += [(tr('{name}  {name2} Nv {level}', name=ch.name, name2=ch.char_class.name, level=ch.level), "", True, i)
                     for i, ch in enumerate(self.state.everyone)]
            return rows
        return []

    # ---------- acoes ----------
    def _confirm_main(self) -> None:
        key = self.main_items[self.index][1]
        self.message = ""
        self.sub_index, self.tab = 0, 0
        if key in ("weapons", "armors", "items"):
            self.shop_kind, self.mode = key, Mode.SHOP
        elif key == "forge":
            self.mode = Mode.FORGE
        elif key == "church":
            self.mode = Mode.CHURCH
        elif key == "barracks":
            self.mode = Mode.BARRACKS
        elif key == "chest":
            self.mode = Mode.CHEST
        elif key == "status":
            from presentation.status_view import StatusBrowser
            self.status = StatusBrowser(self.state.party + self.state.reserve, self.catalog, self.sprites, self.hud)
        elif key == "depart":
            self.request = "depart"

    def _confirm_row(self) -> None:
        rows = self.rows()
        if not rows:
            return
        name, _, enabled, payload = rows[self.sub_index]
        if self.mode == Mode.CHEST:                  # equipar direto do bau (o item trocado volta ao bau)
            if payload.kind in ("weapon", "accessory"):
                from presentation.buy_equip import BuyEquipPanel
                panel = BuyEquipPanel(self.state.party, self.state.reserve, self.inv, self.catalog, self.sprites,
                                      (self.w, self.h), payload, title=tr('{name}: equipar em quem?', name=name))
                if panel.cands:
                    self.buy_equip = panel
                else:
                    self.message = tr('Ninguem do grupo pode usar {name}.', name=name)
            else:
                self.message = tr('Consumiveis sao entregues aos herois no Quartel.')
            return
        if self.mode == Mode.SHOP:
            if self.tab == 0:
                reason = can_buy(self.inv, payload, self.catalog, self.discount)
                if reason:
                    self.message = reason
                    return
                paid = buy(self.inv, payload, self.catalog, self.discount)
                SFX.play("coin")
                self.message = tr('Comprou {name} por {paid} ouro.', name=name, paid=paid)
                if payload.kind in ("weapon", "accessory"):
                    from presentation.buy_equip import BuyEquipPanel
                    panel = BuyEquipPanel(self.state.party, self.state.reserve, self.inv, self.catalog, self.sprites,
                                          (self.w, self.h), payload)
                    if panel.cands:
                        self.buy_equip = panel
            else:
                gold = sell(self.inv, payload, self.catalog)
                SFX.play("coin")
                self.message = tr('Vendeu {name} por {gold} ouro.', name=name, gold=gold)
        elif self.mode == Mode.FORGE:
            if not enabled:
                self.message = tr('Nao da para fazer isso agora.')
                return
            self._forge(payload)
        elif self.mode == Mode.CHURCH:
            kind, i = payload
            if kind == "save":
                self.request = "save"
            elif enabled:
                ch = self.state.party[i]
                old = ch.char_class.name
                promote(ch, self.catalog)
                SFX.play("level_up")
                self.message = tr('{name} foi promovido: {old} -> {name2}!', name=ch.name, old=old, name2=ch.char_class.name)
            else:
                self.message = tr('Ainda nao pode ser promovido.')
        elif self.mode == Mode.BARRACKS:
            if isinstance(payload, tuple):
                self.request = "formation"
                return
            self.equip = EquipView(self.state.everyone, self.inv, self.catalog, self.sprites, (self.w, self.h), payload)
            self.mode = Mode.EQUIP
        self.sub_index = min(self.sub_index, max(0, len(self.rows()) - 1))

    def _forge(self, payload) -> None:
        where, i = payload
        weapon = self.state.party[i].weapon if where == "party" else self.catalog.get_weapon(
            self.inv.items[i].id, self.inv.items[i].upgrade)
        try:
            new = upgrade(self.inv, weapon) if self.tab == 0 else reforge(self.inv, weapon, self.catalog)
        except ValueError as exc:
            self.message = str(exc)
            return
        SFX.play("block")         # martelada na bigorna
        if where == "party":
            self.state.party[i].weapon = new
            self.state.party[i].clamp_pools()
        else:
            self.inv.items[i] = ItemRef.of_weapon(new)
        self.message = f"{weapon.display_name} -> {new.display_name}!"

    # ---------- eventos ----------
    def notify(self, text: str) -> None:
        self.message = text

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        key = event.key
        if self.rewards:
            if key in CONFIRM + CANCEL:
                self.rewards = []
            return
        if self.status is not None and event.type == pygame.KEYDOWN:
            self.status.handle_key(event.key)
            if self.status.done:
                self.status = None
            return
        if self.buy_equip is not None:
            self.buy_equip.handle_event(event)
            if self.buy_equip.done:
                self.message = self.buy_equip.result
                self.buy_equip = None
            return
        if self.mode == Mode.EQUIP:
            self.equip.handle_event(event)
            if self.equip.done:
                self.mode, self.equip = Mode.BARRACKS, None
            return
        if self.mode == Mode.MAIN:
            if key == pygame.K_UP:
                self.index = (self.index - 1) % len(self.main_items)
            elif key == pygame.K_DOWN:
                self.index = (self.index + 1) % len(self.main_items)
            elif key in CONFIRM:
                self._confirm_main()
            return
        rows = self.rows()
        if key in CANCEL:
            self.mode, self.message = Mode.MAIN, ""
        elif key == pygame.K_UP and rows:
            self.sub_index = (self.sub_index - 1) % len(rows)
        elif key == pygame.K_DOWN and rows:
            self.sub_index = (self.sub_index + 1) % len(rows)
        elif key in (pygame.K_LEFT, pygame.K_RIGHT) and self.mode in (Mode.SHOP, Mode.FORGE):
            self.tab, self.sub_index, self.message = 1 - self.tab, 0, ""
        elif key in (pygame.K_LEFT, pygame.K_RIGHT) and self.mode == Mode.CHEST:
            step = -1 if key == pygame.K_LEFT else 1
            self.chest_filter = (self.chest_filter + step) % len(self.CHEST_FILTERS)
            self.sub_index, self.message = 0, ""
        elif key in CONFIRM:
            self._confirm_row()

    def update(self, dt: float) -> None:
        self.t += dt
        if self.equip:
            self.equip.update(dt)
        if self.buy_equip:
            self.buy_equip.update(dt)

    # ---------- desenho ----------
    def draw(self, screen) -> None:
        if self.mode == Mode.EQUIP:
            self.equip.draw(screen)
            return
        for y in range(self.h):
            k = y / self.h
            pygame.draw.line(screen, (int(30 + 25 * k), int(40 + 20 * k), int(70 + 30 * k)), (0, y), (self.w, y))
        hud = self.hud
        hud.text(screen, self.town["name"], (16, 10), hud.title, COLORS["path"])
        hud.text(screen, tr('Proxima batalha: {next_name}', next_name=self.next_name), (16, 36), hud.small, COLORS["muted"])
        hud.text_right(screen, tr('Ouro: {gold}', gold=self.inv.gold), (self.w - 16, 12), hud.font, COLORS["path"])
        if self.discount:
            hud.text_right(screen, tr('Desconto do lider: {discount}%', discount=self.discount), (self.w - 16, 34), hud.small, COLORS["good"])

        # menu principal a esquerda
        step = 28 if len(self.main_items) <= 6 else 24
        menu = pygame.Rect(16, 64, 190, 34 + step * len(self.main_items))
        hud.box(screen, menu)
        for i, (label, _) in enumerate(self.main_items):
            y = menu.y + 12 + i * step
            active = self.mode == Mode.MAIN
            color = COLORS["text"] if (active or i == self.index) else COLORS["muted"]
            if i == self.index:
                pygame.draw.polygon(screen, COLORS["path"], [(menu.x + 10, y + 3), (menu.x + 10, y + 13), (menu.x + 17, y + 8)])
            hud.text(screen, label, (menu.x + 26, y), hud.font, color)

        left = pygame.Rect(16, menu.bottom + 10, 190, self.h - 110 - menu.bottom - 20)
        ref = self._selected_shop_ref()
        if ref is None or not self._draw_shop_preview(screen, left, ref):
            self._draw_leader(screen, left)

        # painel da direita
        panel = pygame.Rect(220, 64, self.w - 236, self.h - 64 - 110)
        hud.box(screen, panel)
        if self.mode == Mode.MAIN:
            for i, line in enumerate(_wrap(hud.font, self.town.get("greeting", ""), panel.w - 24)[:2]):
                hud.text(screen, line, (panel.x + 12, panel.y + 10 + i * 20), hud.font)
            self._draw_party(screen, panel)
        else:
            self._draw_rows(screen, panel)

        # rodape: mensagem, materiais, ajuda
        foot = pygame.Rect(16, self.h - 100, self.w - 32, 88)
        hud.box(screen, foot)
        mats = ", ".join(tr('{name} x{n}', name=self.catalog.get_material(m).name, n=n) for m, n in sorted(self.inv.materials.items())) or "-"
        hud.text(screen, tr('Materiais: {mats}', mats=mats)[:95], (foot.x + 10, foot.y + 8), hud.small, COLORS["muted"])
        hud.text(screen, tr('Inventario: {len} itens', len=len(self.inv.items)), (foot.x + 10, foot.y + 28), hud.small, COLORS["muted"])
        if self.message:
            hud.text(screen, self.message, (foot.x + 10, foot.y + 48), hud.font, COLORS["good"])
        hint = {Mode.MAIN: tr('Setas: escolher   Z: entrar'),
                Mode.SHOP: tr('<- ->: comprar/vender   Z: confirmar   X: voltar'),
                Mode.FORGE: tr('<- ->: aprimorar/reforjar   Z: confirmar   X: voltar'),
                Mode.CHURCH: tr('Z: confirmar   X: voltar'), Mode.BARRACKS: tr('Z: equipar / formacao   X: voltar'),
                Mode.CHEST: tr('<- ->: filtrar   Z: equipar em alguem   X: voltar')}[self.mode]
        hud.text(screen, hint, (foot.x + 10, foot.bottom - 20), hud.small, COLORS["muted"])

        if self.rewards:
            hud.title_card(screen, tr('Recompensas da batalha'), self.rewards + ["", tr('Z para continuar')])
        if self.buy_equip is not None:
            self.buy_equip.draw(screen)
        if self.status is not None:
            self.status.draw(screen)

    def _selected_shop_ref(self):
        """Produto destacado na aba Comprar ou no bau (para a previa no quadro da esquerda)."""
        if not ((self.mode == Mode.SHOP and self.tab == 0) or self.mode == Mode.CHEST):
            return None
        rows = self.rows()
        if not rows or not 0 <= self.sub_index < len(rows):
            return None
        return rows[self.sub_index][3]

    def _compare_cells(self, ref) -> list[tuple]:
        """(personagem, ganho, rotulo, troca) de quem pode usar a arma/equipamento, contra o que usa hoje."""
        if ref.kind == "weapon":
            w = self.catalog.get_weapon(ref.id, ref.upgrade)
            cells = []
            for c in self.state.party + self.state.reserve:
                if c.can_equip(w):
                    after = c.stats_with_weapon(w)
                    if w.magic and c.char_class.uses_magic:     # cajado/varinha: o que importa e a magia
                        d = after.magic_power - c.stats.magic_power
                        cells.append((c, d, tr('{d:+d} MAG', d=d) if d else "=", False))
                    else:
                        d = after.attack - c.stats.attack
                        cells.append((c, d, f"{d:+d}" if d else "=", False))
                elif c.can_offhand(w) and not (c.weapon and c.char_class.hands(c.weapon) == 2):   # so na outra mao
                    after = c.stats_with_offhand(w)
                    stat, d = ("MAG", after.magic_power - c.stats.magic_power) if w.magic and c.char_class.uses_magic \
                        else (tr("ATQ"), after.attack - c.stats.attack)
                    cells.append((c, d, f"{d:+d} {stat}" if d else "=", c.offhand is not None))
            return cells
        if ref.kind == "accessory":
            acc = self.catalog.get_accessory(ref.id)
            out = []
            for c in self.state.party + self.state.reserve:
                if c.can_wear(acc):
                    stat, d = _main_change(c.stats, c.stats_with_accessory(acc), c.char_class.uses_magic)
                    out.append((c, d, f"{d:+d} {stat}" if d else "=", c.free_slot(acc) is None))
            return out
        return []

    def _draw_shop_preview(self, screen, box, ref) -> bool:
        """Quadro da esquerda na loja. Arma: quem pode usar e a mudanca de ATQ. Acessorio: o grupo e o status
        que mais muda. Consumivel: o efeito (igual para todos) no lider. Devolve False se nao ha previa."""
        if ref.kind == "weapon":
            cells = self._compare_cells(ref)
            mixed = any(c[2].endswith("MAG") for c in cells)
            self._draw_hero_cells(screen, box, tr('Quem pode usar') if mixed else tr('Quem pode usar (ATQ)'), cells)
            return True
        if ref.kind == "accessory":
            acc = self.catalog.get_accessory(ref.id)
            wearers = [c for c in self.state.party if c.can_wear(acc)]     # restricao por classe, se houver
            changes = [(c, *_main_change(c.stats, c.stats_with_accessory(acc), c.char_class.uses_magic),
                        c.free_slot(acc) is None) for c in wearers]       # sem espaco livre = troca
            classes = sorted({c.char_class.name for c in wearers}) if acc.classes else None   # so as do grupo
            effects = {(stat, d) for _, stat, d, _ in changes}
            if changes and len(effects) == 1 and not any(swap for *_, swap in changes):
                stat, d = effects.pop()       # igual para todos e sem troca: so o efeito, sem personagens
                self._draw_effect_summary(screen, box, f"{d:+d} {stat}" if d else tr('sem efeito'), d, classes)
                return True
            stats = {stat for _, stat, d, _ in changes if d}
            same = len(stats) == 1          # todos mudam o mesmo status: ele vai no titulo, so o numero na celula
            cells = [(c, d, (f"{d:+d}" if same else f"{d:+d} {stat}") if d else "=", swap)
                     for c, stat, d, swap in changes]
            title = tr('Efeito no grupo: {pop}', pop=stats.pop()) if same else tr('Efeito no grupo')
            self._draw_hero_cells(screen, box, title, cells,
                                  footer=tr('amarelo = troca') if any(c[3] for c in cells) else "")
            return True
        if ref.kind == "consumable":
            item = self.catalog.get_consumable(ref.id)
            leader = next((c for c in self.state.everyone if c.name == self.state.leader), None)
            if leader is None:
                return False
            if item.kind == "heal_hp":
                label = tr('+{power} HP', power=item.power)
            elif item.kind == "heal_mp":
                label = tr('+{power} MP', power=item.power)
            elif item.kind != "boost" or not item.attribute:   # Fenix, antidoto, tonico...: so o efeito
                label = consumable_effect(item)
            else:     # boost permanente: mostra no status derivado (ex.: FOR -> ATQ)
                from core.characters.attributes import parse_attributes
                stat, d = _main_change(leader.stats, leader.preview_stats(extra=parse_attributes({item.attribute: item.power})),
                                       leader.char_class.uses_magic)
                label = f"+{item.power} {item.attribute}" + (f" ({d:+d} {stat})" if d else "")
            self._draw_hero_cells(screen, box, tr('Efeito (igual para todos)'), [(leader, 1, label, False)], big=True)
            return True
        return False

    def _draw_effect_summary(self, screen, box, label: str, d: int, classes: list[str] | None) -> None:
        """Acessorio que da o mesmo efeito a todos: so o efeito (e as classes, se for restrito)."""
        hud = self.hud
        hud.box(screen, box)
        hud.text(screen, tr('Efeito (igual para todos)') if not classes else tr('Efeito'), (box.x + 10, box.y + 8),
                 hud.small, COLORS["path"])
        color = COLORS["good"] if d > 0 else COLORS["bad"] if d < 0 else COLORS["muted"]
        t = hud.title.render(label, True, color)
        screen.blit(t, t.get_rect(center=(box.centerx, box.y + 70)))
        if classes:
            hud.text(screen, tr('No grupo, so para:'), (box.x + 10, box.y + 110), hud.small, COLORS["muted"])
            for i, line in enumerate(_wrap(hud.small, ", ".join(classes), box.w - 20)[:3]):
                hud.text(screen, line, (box.x + 10, box.y + 128 + i * 16), hud.small)

    def _draw_hero_cells(self, screen, box, title: str, cells: list, big: bool = False, footer: str = "") -> None:
        """Herois em grade com um rotulo acima: verde melhora, vermelho piora, cinza igual, amarelo troca
        (o acessorio novo tira um que ja esta equipado)."""
        hud = self.hud
        hud.box(screen, box)
        if footer:     # legenda de troca na mesma linha; o titulo encurta para caber
            title = title.split(":")[0].replace(tr(" no grupo"), "")
            if ":" in title or hud.small.size(f"{title}  {footer}")[0] > box.w - 18:
                title = tr('Efeito')
            hud.text_right(screen, footer, (box.right - 8, box.y + 8), hud.small, COLORS["crit"])
        hud.text(screen, title, (box.x + 10, box.y + 8), hud.small, COLORS["path"])
        if not cells:
            hud.text(screen, tr('ninguem'), (box.x + 10, box.y + 32), hud.small, COLORS["muted"])
            return
        if big:
            cols, size, cell_h = 1, 96, 150
        elif len(cells) <= 6:
            cols, size, cell_h = 3, 48, 84
        elif any(len(c[2]) > 3 for c in cells):   # rotulos longos ("+3 MAG"): 3 colunas mais baixas
            cols, size, cell_h = 3, 26, 54
        else:
            cols, size, cell_h = 4, 32, 58
        cell_w = (box.w - 12) // cols
        fit = cols * max(1, (box.h - 30) // cell_h)
        shown = cells if len(cells) <= fit else cells[: fit - 1]
        long_labels = any(len(c[2]) > 4 for c in cells)
        font = hud.font if cols <= 3 and size >= 48 and not long_labels else hud.small
        for i, (ch, d, label, swap) in enumerate(shown):
            cx = box.x + 6 + (i % cols) * cell_w + cell_w // 2
            top = box.y + 26 + (i // cols) * cell_h
            color = COLORS["crit"] if swap else COLORS["good"] if d > 0 else COLORS["bad"] if d < 0 else COLORS["muted"]
            t = font.render(_fit(font, label, cell_w + 8 if cols > 1 else box.w - 12), True, color)
            screen.blit(t, t.get_rect(midtop=(cx, top)))
            spr = self.sprites.frame(self.sprites.id_for(ch), "ally", int(self.t * 2))
            spr = pygame.transform.scale(spr, (size, size * spr.get_height() // spr.get_width()))
            screen.blit(spr, spr.get_rect(midtop=(cx, top + font.get_height() + 2)))
            name = hud.small.render(_fit(hud.small, ch.name, cell_w - 2), True,
                                    COLORS["text"] if ch in self.state.party else COLORS["muted"])
            screen.blit(name, name.get_rect(midtop=(cx, top + font.get_height() + 2 + size)))
        if len(cells) > len(shown):
            i = len(shown)
            cx = box.x + 6 + (i % cols) * cell_w + cell_w // 2
            t = hud.small.render(f"+{len(cells) - len(shown)}", True, COLORS["muted"])
            screen.blit(t, t.get_rect(center=(cx, box.y + 26 + (i // cols) * cell_h + cell_h // 2)))

    def _draw_leader(self, screen, box) -> None:
        """O lider do grupo representa o grupo na cidade (como no mapa-mundi)."""
        if box.h < 90:
            return
        everyone = self.state.everyone
        ch = next((c for c in everyone if c.name == self.state.leader), everyone[0] if everyone else None)
        if ch is None:
            return
        hud = self.hud
        hud.box(screen, box)
        hud.text(screen, tr('Lider'), (box.x + 10, box.y + 8), hud.small, COLORS["path"])
        scale = 2 if box.h >= 170 else 1
        spr = self.sprites.frame(self.sprites.id_for(ch), "ally", int(self.t * 2), scale=scale)
        screen.blit(spr, spr.get_rect(midbottom=(box.centerx, box.bottom - 30)))
        hud.text(screen, f"{ch.name} - {ch.char_class.name}", (box.x + 10, box.bottom - 24), hud.small)

    def _draw_party(self, screen, panel) -> None:
        hud = self.hud
        for i, ch in enumerate(self.state.party):
            y = panel.y + 58 + i * 36
            spr = self.sprites.frame(self.sprites.id_for(ch), "ally", int(self.t * 2))
            if spr.get_width() > 32:         # sprites de 64 px: miniatura para caber na linha
                spr = pygame.transform.scale(spr, (32, 32 * spr.get_height() // spr.get_width()))
            screen.blit(spr, (panel.x + 12, y - 2))
            hud.text(screen, tr('{name}  {name2} Nv {level}', name=ch.name, name2=ch.char_class.name, level=ch.level), (panel.x + 52, y), hud.font)
            w = ch.weapon.display_name if ch.weapon else "-"
            hud.text(screen, tr('{w}   HP {max_hp}  ATQ {attack}  DEF {defense}', w=w, max_hp=ch.stats.max_hp, attack=ch.stats.attack, defense=ch.stats.defense),
                     (panel.x + 52, y + 18), hud.small, COLORS["muted"])

    def _banner_kind(self) -> str | None:
        if self.mode == Mode.SHOP:
            return self.shop_kind
        return "forge" if self.mode == Mode.FORGE else None

    def _draw_rows(self, screen, panel) -> None:
        hud = self.hud
        kind = self._banner_kind()
        banner = shop_banner(kind) if kind else None
        if banner is not None:      # vendedor no topo; a lista desce e mostra menos linhas (com rolagem)
            area = pygame.Rect(panel.x + 2, panel.y + 2, panel.w - 4, min(banner.get_height(), panel.h // 3))
            screen.blit(banner, area, pygame.Rect(0, 0, area.w, area.h))
            pygame.draw.line(screen, COLORS["panel_border"], area.bottomleft, area.bottomright, 2)
            panel = pygame.Rect(panel.x, area.bottom, panel.w, panel.bottom - area.bottom)
        titles = {Mode.SHOP: [tr('Comprar'), tr('Vender')], Mode.FORGE: [tr('Aprimorar'), tr('Reforjar')],
                  Mode.CHEST: [tr(t) for _, t in self.CHEST_FILTERS],
                  Mode.CHURCH: [tr('Igreja')], Mode.BARRACKS: [tr('Quem vai equipar?')]}[self.mode]
        x = panel.x + 12
        for i, t in enumerate(titles):
            on = i == (self.chest_filter if self.mode == Mode.CHEST else self.tab) or len(titles) == 1
            r = hud.text(screen, t, (x, panel.y + 10), hud.font, COLORS["path"] if on else COLORS["disabled"])
            x = r.right + 24
        rows = self.rows()
        if not rows:
            hud.text(screen, tr('(vazio)'), (panel.x + 12, panel.y + 40), hud.small, COLORS["muted"])
        detail_h = ICON_BOX + 16 if self.mode in (Mode.SHOP, Mode.CHEST) else 56
        visible = max(3, (panel.h - 40 - detail_h) // 24)
        start = max(0, min(self.sub_index - visible + 1, len(rows) - visible))
        for row, (name, price, enabled, _) in enumerate(rows[start:start + visible]):
            y = panel.y + 40 + row * 24
            if start + row == self.sub_index:
                pygame.draw.rect(screen, (50, 60, 95), (panel.x + 6, y - 3, panel.w - 12, 24))
            color = COLORS["text"] if enabled else COLORS["disabled"]
            price_w = hud.small.size(price)[0] + 12 if price else 0
            hud.text(screen, _fit(hud.font, name, panel.w - 28 - price_w), (panel.x + 14, y), hud.font, color)
            hud.text_right(screen, price, (panel.right - 14, y + 3), hud.small, color)
        if self.mode in (Mode.SHOP, Mode.CHEST) and rows:
            self._draw_item_details(screen, panel, rows[self.sub_index][3])
        elif self.mode == Mode.FORGE and rows:
            self._draw_forge_details(screen, panel, rows[self.sub_index][3])

    def _draw_forge_details(self, screen, panel, payload) -> None:
        where, i = payload
        w = self.state.party[i].weapon if where == "party" else self.catalog.get_weapon(
            self.inv.items[i].id, self.inv.items[i].upgrade)
        y = panel.bottom - 48
        pygame.draw.line(screen, COLORS["panel_border"], (panel.x + 6, y - 6), (panel.right - 6, y - 6))
        cost = upgrade_cost(w) if self.tab == 0 else reforge_cost(w, self.catalog)
        if cost is None:
            txt = tr('Ja esta no aprimoramento maximo.') if self.tab == 0 else \
                (tr('Reforja exige a arma no +5.') if w.base.reforge_to else tr('Esta arma nao tem versao lendaria.'))
            self.hud.text(screen, txt, (panel.x + 12, y), self.hud.small, COLORS["muted"])
            return
        if self.tab == 0:
            nxt = w.upgraded(w.upgrade + 1)
            delta = tr('ATQ {attack} -> {attack2}   ACERTO {hit:+} -> {hit2:+}', attack=w.attack, attack2=nxt.attack, hit=w.hit, hit2=nxt.hit)
            if w.magic:
                delta += tr('   MAG {magic} -> {magic2}', magic=w.magic, magic2=nxt.magic)
        else:
            target = self.catalog.get_weapon(w.base.reforge_to)
            delta = tr('{display_name} -> {name}  (ATQ {attack}, CRIT {crit:+})', display_name=w.display_name, name=target.name, attack=target.attack, crit=target.crit)
        self.hud.text(screen, delta, (panel.x + 12, y), self.hud.small)
        parts = []
        for m, n in cost.materials.items():
            have = self.inv.materials.get(m, 0)
            parts.append(f"{self.catalog.get_material(m).name} {have}/{n}")
        ok = can_afford(self.inv, cost) is None
        self.hud.text(screen, tr('Precisa: ') + ", ".join(parts), (panel.x + 12, y + 20), self.hud.small,
                      COLORS["good"] if ok else COLORS["bad"])

    def _draw_item_details(self, screen, panel, payload) -> None:
        ref = payload if isinstance(payload, ItemRef) else self.inv.items[payload]
        top = panel.bottom - ICON_BOX - 10
        pygame.draw.line(screen, COLORS["panel_border"], (panel.x + 6, top - 4), (panel.right - 6, top - 4))
        # quadrado com a imagem do item; o texto vai a direita
        square = pygame.Rect(panel.x + 8, top + 2, ICON_BOX, ICON_BOX)
        pygame.draw.rect(screen, (34, 40, 62), square)
        pygame.draw.rect(screen, COLORS["panel_border"], square, 1)
        icon = item_icon(ref.id)
        if icon is not None:
            screen.blit(icon, icon.get_rect(center=square.center))
        else:
            q = self.hud.title.render("?", True, COLORS["disabled"])
            screen.blit(q, q.get_rect(center=square.center))
        name = ref.name(self.catalog)
        self.hud.text(screen, _fit(self.hud.font, name, panel.right - square.right - 20), (square.right + 10, top + 2),
                      self.hud.font, COLORS["path"])
        panel = pygame.Rect(square.right - 4, panel.y, panel.right - square.right + 4, panel.h)
        y = top + 24
        if ref.kind == "weapon":
            w = self.catalog.get_weapon(ref.id, ref.upgrade)
            who = ", ".join(c.name for c in self.state.party if c.can_equip(w)) or tr('ninguem do grupo')
            txt = tr('ATQ {attack}  ACERTO {hit:+}  CRIT {crit:+}  alc. {min_range}-{max_range}', attack=w.attack, hit=w.hit, crit=w.crit, min_range=w.min_range, max_range=w.max_range)
            if w.magic:
                txt += tr('  MAG {magic}', magic=w.magic)
            if w.is_epic:
                txt = tr('EPICA  ') + txt
            self.hud.text(screen, txt, (panel.x + 12, y), self.hud.small, (240, 200, 80) if w.is_epic else COLORS["text"])
            from core.combat.weapon_fx import describe
            fx_txt = describe(w)
            line2, color = (fx_txt, (240, 200, 80)) if fx_txt else (tr('Usam: {who}', who=who), COLORS["muted"])
            self.hud.text(screen, _fit(self.hud.small, line2, panel.w - 20), (panel.x + 12, y + 18), self.hud.small, color)
        elif ref.kind == "accessory":
            a = self.catalog.get_accessory(ref.id)
            bonus = "  ".join(f"{getattr(k, "value", k)} {v:+}" for k, v in a.bonus.items() if v)
            from core.characters import KIND_LABEL
            from core.combat.weapon_fx import describe
            gold = (240, 200, 80)
            head = (tr('EPICO  ') if a.is_epic else "") + f"{KIND_LABEL[a.kind]}:  {bonus}"
            self.hud.text(screen, _fit(self.hud.small, head, panel.w - 20), (panel.x + 12, y), self.hud.small,
                          gold if a.is_epic else COLORS["text"])
            if a.effects:
                self.hud.text(screen, _fit(self.hud.small, describe(a), panel.w - 20), (panel.x + 12, y + 18),
                              self.hud.small, gold)
        elif ref.kind == "consumable":
            c = self.catalog.get_consumable(ref.id)
            eff = consumable_effect(c)
            self.hud.text(screen, eff, (panel.x + 12, y), self.hud.small)
        else:
            m = self.catalog.get_material(ref.id)
            self.hud.text(screen, tr('Material de forja ({rarity})', rarity=m.rarity), (panel.x + 12, y), self.hud.small)


def consumable_effect(c) -> str:
    """Efeito de um consumivel em uma linha (loja e detalhes). Todo tipo de item tem texto: nunca trava."""
    return {"heal_hp": tr('recupera {power} HP', power=c.power), "heal_mp": tr('recupera {power} MP', power=c.power),
            "boost": tr('+{power} {attribute} permanente', power=c.power, attribute=c.attribute),
            "heal_all": tr('+{power} HP e MP', power=c.power),
            "revive": tr('Revive com {power}% HP', power=c.power),
            "buff": tr('+{power}% por {turns} turnos', power=c.power, turns=c.turns),
            "cure": tr('Imune a veneno ({turns} turnos)', turns=c.turns),
            "ward": tr('Protege do terreno ({turns} turnos)', turns=c.turns)}.get(c.kind, c.name)


COMBAT_STATS = (("attack", tr("ATQ")), ("defense", "DEF"), ("magic_power", "MAG"), ("max_hp", "HP"), ("max_mp", "MP"),
                ("agility", "AGI"), ("hit", tr("ACE")), ("evasion", tr("ESQ")), ("crit", "CRIT"), ("mov", "MOV"))
SUPPORT_STATS = (("leadership_aura", "AURA"), ("shop_discount_pct", tr("DSC")), ("hesitation_pct", tr("HES")))


def _main_change(before, after, uses_magic: bool = True) -> tuple[str, int]:
    """Status que mais muda (em proporcao) entre dois DerivedStats: (rotulo, diferenca).

    Status de combate tem prioridade; MAG/MP so contam para quem usa magia. Aura, desconto e hesitacao
    (carisma) so aparecem se nada de combate mudar."""
    for group in (COMBAT_STATS, SUPPORT_STATS):
        best, best_rel = None, 0.0
        for field_name, label in group:
            if not uses_magic and field_name in ("magic_power", "max_mp"):
                continue
            b, a = getattr(before, field_name), getattr(after, field_name)
            rel = abs(a - b) / max(1, abs(b))
            if uses_magic and field_name == "magic_power" and a != b:
                return label, a - b          # quem usa magia: mudanca de magia sempre aparece primeiro
            if a != b and rel > best_rel:
                best, best_rel = (label, a - b), rel
        if best:
            return best
    return tr("ATQ"), 0


def _fit(font, text: str, width: int) -> str:
    while text and font.size(text)[0] > width:
        text = text[:-2] + "."
    return text


def _wrap(font, text: str, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if font.size(trial)[0] > width and cur:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur] if cur else lines
