"""Ferreiro: aprimoramento (+1..+5) e reforja (aco +5 -> lendaria) com materiais e ouro.

Materiais por nivel do aprimoramento (n = nivel que sera atingido):
  bronze/ferro (tier 1-2): n<=2 Minerio de Ferro x n;  n>=3 Barra de Aco x (n-2)
  aco (tier 3):            n<=2 Barra de Aco x n;      n>=3 Mithril x (n-2)
  lendaria (tier 4):       n<=3 Mithril x n;           n>=4 Fragmento Lendario x (n-3)
  armas de magia: + Cristal de Mana x 1 em todo nivel
Ouro: 25% do preco da arma por nivel (lendarias: 500 por nivel).
Reforja: arma com reforge_to no +5 + Pedra da Alma + 2x o preco da arma.
"""
from __future__ import annotations

from core.i18n import tr

from dataclasses import dataclass, field

from core.characters import MAX_UPGRADE, GameCatalog, Weapon
from core.town.inventory import Inventory

LEGENDARY_GOLD_PER_LEVEL = 500
REFORGE_PRICE_FACTOR = 2
REFORGE_STONE = "soul_stone"


@dataclass(frozen=True)
class ForgeCost:
    gold: int
    materials: dict[str, int] = field(default_factory=dict)

    def describe(self, catalog: GameCatalog) -> str:
        mats = ", ".join(tr('{name} x{n}', name=catalog.get_material(m).name, n=n) for m, n in self.materials.items())
        return tr('{gold} ouro', gold=self.gold) + (f" + {mats}" if mats else "")


def upgrade_cost(weapon: Weapon) -> ForgeCost | None:
    """Custo para levar a arma ao proximo nivel; None se ja esta no maximo."""
    n = weapon.upgrade + 1
    if n > weapon.max_upgrade:
        return None
    base = weapon.base
    mats: dict[str, int] = {}
    if base.tier <= 2:
        mats = {"iron_ore": n} if n <= 2 else {"steel_bar": n - 2}
    elif base.tier == 3:
        mats = {"steel_bar": n} if n <= 2 else {"mithril": n - 2}
    else:
        mats = {"mithril": n} if n <= 3 else {"legend_shard": n - 3}
    if base.magic:
        mats["mana_crystal"] = 1
    gold = base.price * n // 4 if base.price else LEGENDARY_GOLD_PER_LEVEL * n
    return ForgeCost(gold, mats)


def reforge_cost(weapon: Weapon, catalog: GameCatalog) -> ForgeCost | None:
    """Custo da reforja; None se a arma nao pode ser reforjada (ainda)."""
    base = weapon.base
    if base.reforge_to is None or weapon.upgrade < MAX_UPGRADE:
        return None
    return ForgeCost(base.price * REFORGE_PRICE_FACTOR, {REFORGE_STONE: 1})


def can_afford(inv: Inventory, cost: ForgeCost) -> str | None:
    if inv.gold < cost.gold:
        return tr('Ouro insuficiente')
    if not inv.has_materials(cost.materials):
        return tr('Materiais insuficientes')
    return None


def _pay(inv: Inventory, cost: ForgeCost) -> None:
    reason = can_afford(inv, cost)
    if reason:
        raise ValueError(reason)
    inv.spend(cost.gold)
    inv.take_materials(cost.materials)


def upgrade(inv: Inventory, weapon: Weapon) -> Weapon:
    """Paga e devolve a arma aprimorada (nova instancia)."""
    cost = upgrade_cost(weapon)
    if cost is None:
        raise ValueError(tr('Arma ja esta no aprimoramento maximo'))
    _pay(inv, cost)
    return weapon.upgraded(weapon.upgrade + 1)


def reforge(inv: Inventory, weapon: Weapon, catalog: GameCatalog) -> Weapon:
    """Paga e devolve a lendaria correspondente (sem aprimoramentos)."""
    cost = reforge_cost(weapon, catalog)
    if cost is None:
        raise ValueError(tr('Esta arma nao pode ser reforjada'))
    _pay(inv, cost)
    return catalog.get_weapon(weapon.base.reforge_to)
