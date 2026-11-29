"""Inventario do grupo (a 'caravana'): ouro, itens guardados e materiais de forja."""
from __future__ import annotations

from core.i18n import tr

from dataclasses import dataclass, field
from typing import Any

from core.characters import Accessory, GameCatalog, Weapon

MAX_INVENTORY = 60
ITEM_KINDS = ("weapon", "accessory", "consumable", "material")


@dataclass(frozen=True, slots=True)
class ItemRef:
    """Referencia a um item do catalogo. Armas carregam o nivel de aprimoramento."""
    kind: str
    id: str
    upgrade: int = 0

    def name(self, catalog: GameCatalog) -> str:
        if self.kind == "weapon":
            return catalog.get_weapon(self.id, self.upgrade).display_name
        if self.kind == "accessory":
            return catalog.get_accessory(self.id).name
        if self.kind == "consumable":
            return catalog.get_consumable(self.id).name
        return catalog.get_material(self.id).name

    def price(self, catalog: GameCatalog) -> int:
        if self.kind == "weapon":
            w = catalog.get_weapon(self.id)
            return w.price + (w.price * self.upgrade) // 4
        if self.kind == "accessory":
            return catalog.get_accessory(self.id).price
        if self.kind == "consumable":
            return catalog.get_consumable(self.id).price
        return catalog.get_material(self.id).price

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"kind": self.kind, "id": self.id}
        if self.upgrade:
            d["upgrade"] = self.upgrade
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ItemRef:
        return cls(d["kind"], d["id"], d.get("upgrade", 0))

    @classmethod
    def of_weapon(cls, w: Weapon) -> ItemRef:
        return cls("weapon", w.id, w.upgrade)

    @classmethod
    def of_accessory(cls, a: Accessory) -> ItemRef:
        return cls("accessory", a.id)


@dataclass
class Inventory:
    gold: int = 0
    items: list[ItemRef] = field(default_factory=list)      # armas, acessorios, consumiveis
    materials: dict[str, int] = field(default_factory=dict)  # material -> quantidade

    @property
    def is_full(self) -> bool:
        return len(self.items) >= MAX_INVENTORY

    def add(self, ref: ItemRef) -> bool:
        """Guarda um item. Materiais sao empilhados; devolve False se nao houver espaco."""
        if ref.kind == "material":
            self.materials[ref.id] = self.materials.get(ref.id, 0) + 1
            return True
        if self.is_full:
            return False
        self.items.append(ref)
        return True

    def remove(self, index: int) -> ItemRef:
        return self.items.pop(index)

    def has_materials(self, needed: dict[str, int]) -> bool:
        return all(self.materials.get(m, 0) >= n for m, n in needed.items())

    def take_materials(self, needed: dict[str, int]) -> None:
        if not self.has_materials(needed):
            raise ValueError(tr('Materiais insuficientes'))
        for m, n in needed.items():
            self.materials[m] -= n
            if self.materials[m] == 0:
                del self.materials[m]

    def spend(self, gold: int) -> None:
        if gold > self.gold:
            raise ValueError(tr('Ouro insuficiente'))
        self.gold -= gold

    def of_kind(self, kind: str) -> list[tuple[int, ItemRef]]:
        return [(i, r) for i, r in enumerate(self.items) if r.kind == kind]

    def to_dict(self) -> dict[str, Any]:
        return {"gold": self.gold, "items": [r.to_dict() for r in self.items], "materials": dict(self.materials)}

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> Inventory:
        d = d or {}
        return cls(gold=d.get("gold", 0), items=[ItemRef.from_dict(r) for r in d.get("items", [])],
                   materials={k: v for k, v in d.get("materials", {}).items() if v > 0})
