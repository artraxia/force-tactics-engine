"""Lojas: compra e venda com desconto pelo Carisma do lider do grupo."""
from __future__ import annotations

from core.i18n import tr

from dataclasses import dataclass

from core.characters import Character, GameCatalog
from core.town.inventory import Inventory, ItemRef

SELL_RATIO = 0.5
EPIC_SELL_RATIO = 0.1     # epicas: a loja paga so 10%


@dataclass(frozen=True)
class ShopStock:
    name: str
    offers: list[ItemRef]


def leader_discount(party: list[Character]) -> int:
    """Desconto (%) negociado pelo lider (primeiro do grupo)."""
    return party[0].stats.shop_discount_pct if party else 0


def buy_price(ref: ItemRef, catalog: GameCatalog, discount_pct: int) -> int:
    return max(1, ref.price(catalog) * (100 - discount_pct) // 100)


def sell_price(ref: ItemRef, catalog: GameCatalog) -> int:
    ratio = SELL_RATIO
    if (ref.kind == "weapon" and catalog.get_weapon(ref.id).is_epic) or (
            ref.kind == "accessory" and catalog.get_accessory(ref.id).is_epic):
        ratio = EPIC_SELL_RATIO
    return int(ref.price(catalog) * ratio)


def can_buy(inv: Inventory, ref: ItemRef, catalog: GameCatalog, discount_pct: int) -> str | None:
    """None se pode comprar; senao, o motivo."""
    if ref.kind != "material" and inv.is_full:
        return tr('Inventario cheio')
    if inv.gold < buy_price(ref, catalog, discount_pct):
        return tr('Ouro insuficiente')
    return None


def buy(inv: Inventory, ref: ItemRef, catalog: GameCatalog, discount_pct: int) -> int:
    """Compra e devolve o preco pago."""
    reason = can_buy(inv, ref, catalog, discount_pct)
    if reason:
        raise ValueError(reason)
    price = buy_price(ref, catalog, discount_pct)
    inv.spend(price)
    inv.add(ref)
    return price


def sell(inv: Inventory, index: int, catalog: GameCatalog) -> int:
    """Vende o item `index` do inventario e devolve o ouro recebido."""
    ref = inv.remove(index)
    gold = sell_price(ref, catalog)
    inv.gold += gold
    return gold
