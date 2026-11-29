"""Personagem: ficha, equipamento (arma + partes do corpo), HP/MP atuais e serializacao."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.characters.attributes import (
    Attributes, add_attributes, dump_attributes, parse_attributes,
)
from core.characters.catalog import (
    SLOT_KIND, Accessory, CharacterClass, GameCatalog, Weapon,
)
from core.characters.derived import DerivedStats, compute_derived
from core.terrain.terrain import MovementType

XP_PER_LEVEL = 100
MAX_ITEMS = 4  # espacos de bolsa (consumiveis) por personagem (como no SF2)


@dataclass
class Character:
    name: str
    char_class: CharacterClass
    attributes: Attributes        # atributos base (sem equipamento)
    hp_base: int                  # parte do HP que vem da classe/levels (sem CON)
    mp_base: int
    level: int = 1
    xp: int = 0
    weapon: Weapon | None = None
    equipment: dict[str, Accessory] = field(default_factory=dict)   # slot -> acessorio
    offhand: Weapon | None = None    # 2a arma na mao secundaria (ladino/assassino, necromante/lich)
    class_history: list[str] = field(default_factory=list)  # classes anteriores (promocoes)
    items: list[str] = field(default_factory=list)          # ids de consumiveis
    hp: int = -1                  # -1 = cheio ao criar
    mp: int = -1

    def __post_init__(self) -> None:
        stats = self.stats
        self.hp = stats.max_hp if self.hp < 0 else min(self.hp, stats.max_hp)
        self.mp = stats.max_mp if self.mp < 0 else min(self.mp, stats.max_mp)

    # ---------- atributos ----------
    @property
    def effective_attributes(self) -> Attributes:
        total = dict(self.attributes)
        for acc in self.equipment.values():
            total = add_attributes(total, acc.bonus)
        if self.weapon and self.weapon.bonus:
            total = add_attributes(total, self.weapon.bonus)
        return {k: max(0, v) for k, v in total.items()}

    @property
    def stats(self) -> DerivedStats:
        return compute_derived(self.char_class, self.effective_attributes,
                               self.hp_base, self.mp_base, self.weapon, self.offhand)

    _KEEP = object()

    def preview_stats(self, weapon=_KEEP, equipment: dict | None = None,
                      extra: dict[str, int] | None = None) -> DerivedStats:
        """Status com outra arma, outros acessorios e/ou atributos extras (previa da loja), sem alterar nada."""
        weapon = self.weapon if weapon is Character._KEEP else weapon
        total = dict(self.attributes)
        for acc in (self.equipment if equipment is None else equipment).values():
            total = add_attributes(total, acc.bonus)
        if weapon and weapon.bonus:
            total = add_attributes(total, weapon.bonus)
        if extra:
            total = add_attributes(total, extra)
        attrs = {k: max(0, v) for k, v in total.items()}
        offhand = self.offhand if weapon is None or self.char_class.hands(weapon) == 1 else None
        return compute_derived(self.char_class, attrs, self.hp_base, self.mp_base, weapon, offhand)

    def stats_with_weapon(self, weapon: Weapon | None) -> DerivedStats:
        return self.preview_stats(weapon=weapon)

    def stats_with_offhand(self, weapon: Weapon) -> DerivedStats:
        """Status com `weapon` na mao secundaria (previa da loja)."""
        total = self.effective_attributes
        return compute_derived(self.char_class, total, self.hp_base, self.mp_base, self.weapon, weapon)

    def stats_with_accessory(self, accessory: Accessory) -> DerivedStats:
        """Como equip_accessory sem slot: espaco livre do tipo, ou troca o primeiro."""
        eq = dict(self.equipment)
        eq[self.free_slot(accessory) or self.slots_for(accessory)[0]] = accessory
        return self.preview_stats(equipment=eq)

    @property
    def movement(self) -> MovementType:
        return self.char_class.movement

    @property
    def is_alive(self) -> bool:
        return self.hp > 0

    @property
    def is_promoted(self) -> bool:
        return bool(self.class_history)

    # ---------- equipamento ----------
    def can_equip(self, weapon: Weapon) -> bool:
        return self.char_class.allows_weapon(weapon.id, weapon.type)

    def can_offhand(self, weapon: Weapon) -> bool:
        """2a arma: de uma mao, de um tipo aceito pela classe na mao secundaria (respeitando weapon_only)."""
        if self.char_class.hands(weapon) != 1 or weapon.type not in self.char_class.offhand_types:
            return False
        only = (self.char_class.weapon_only or {}).get(weapon.type)
        return only is None or weapon.id in only

    @property
    def offhand_busy(self) -> bool:
        return self.offhand is not None or "offhand" in self.equipment

    def clear_offhand(self) -> list:
        """Esvazia a mao secundaria; devolve o que saiu (arma e/ou escudo) para voltar ao inventario."""
        out = []
        if self.offhand is not None:
            out.append(self.offhand)
            self.offhand = None
        if "offhand" in self.equipment:
            out.append(self.equipment.pop("offhand"))
        self.clamp_pools()
        return out

    def equip_offhand(self, weapon: Weapon) -> list:
        """2a arma na mao secundaria. Devolve o que saiu de la (arma anterior ou escudo)."""
        if not self.can_offhand(weapon):
            raise ValueError(f"{self.char_class.name} nao pode usar {weapon.name} na outra mao")
        if self.weapon is not None and self.char_class.hands(self.weapon) == 2:
            raise ValueError(f"{self.weapon.name} usa as duas maos")
        out = self.clear_offhand()
        self.offhand = weapon
        self.clamp_pools()
        return out

    def equip_weapon(self, weapon: Weapon | None) -> Weapon | None:
        """Equipa e devolve a arma anterior (para voltar ao inventario).
        Arma de duas maos exige a mao secundaria livre (veja clear_offhand)."""
        if weapon is not None and not self.can_equip(weapon):
            raise ValueError(f"{self.char_class.name} nao pode usar {weapon.name} ({weapon.type})")
        if weapon is not None and self.char_class.hands(weapon) == 2 and self.offhand_busy:
            raise ValueError(f"{weapon.name} usa as duas maos: libere a mao secundaria")
        old, self.weapon = self.weapon, weapon
        self.clamp_pools()
        return old

    def can_wear(self, accessory: Accessory) -> bool:
        """Acessorio sem restricao serve em todos; restrito serve na classe listada ou em quem promoveu dela."""
        if accessory.classes is None:
            return True
        return self.char_class.id in accessory.classes or any(c in accessory.classes for c in self.class_history)

    def slots_for(self, accessory: Accessory) -> list[str]:
        return [slot for slot, kind in SLOT_KIND.items() if kind == accessory.kind]

    def free_slot(self, accessory: Accessory) -> str | None:
        return next((s for s in self.slots_for(accessory) if s not in self.equipment), None)

    def equip_accessory(self, accessory: Accessory | None, slot: str | None = None) -> Accessory | None:
        """Equipa no `slot` (ou no primeiro livre do tipo certo). Devolve o acessorio que saiu.

        `accessory=None` com `slot` desequipa aquela parte do corpo.
        """
        if accessory is None:
            old = self.equipment.pop(slot, None) if slot else None
            self.clamp_pools()
            return old
        if not self.can_wear(accessory):
            raise ValueError(f"{self.char_class.name} nao pode usar {accessory.name}")
        if accessory.kind == "shield":
            if self.weapon is not None and self.char_class.hands(self.weapon) == 2:
                raise ValueError(f"{self.weapon.name} usa as duas maos")
            if self.offhand is not None:
                raise ValueError("A mao secundaria esta com uma arma")
        if slot is None:
            slot = self.free_slot(accessory) or self.slots_for(accessory)[0]
        if SLOT_KIND.get(slot) != accessory.kind:
            raise ValueError(f"{accessory.name} ({accessory.kind}) nao encaixa em {slot}")
        old = self.equipment.get(slot)
        self.equipment[slot] = accessory
        self.clamp_pools()
        return old

    @property
    def accessory(self) -> Accessory | None:
        """Compatibilidade: primeiro acessorio equipado (ou None)."""
        return next(iter(self.equipment.values()), None)

    # ---------- bolsa ----------
    def add_item(self, item_id: str) -> bool:
        if len(self.items) >= MAX_ITEMS:
            return False
        self.items.append(item_id)
        return True

    def remove_item(self, index: int) -> str:
        return self.items.pop(index)

    # ---------- HP / MP ----------
    def clamp_pools(self) -> None:
        stats = self.stats
        self.hp = max(0, min(self.hp, stats.max_hp))
        self.mp = max(0, min(self.mp, stats.max_mp))

    def take_damage(self, amount: int) -> int:
        dealt = min(self.hp, max(0, amount))
        self.hp -= dealt
        return dealt

    def heal(self, amount: int) -> int:
        healed = min(self.stats.max_hp - self.hp, max(0, amount))
        self.hp += healed
        return healed

    def restore_mp(self, amount: int) -> int:
        restored = min(self.stats.max_mp - self.mp, max(0, amount))
        self.mp += restored
        return restored

    def spend_mp(self, amount: int) -> bool:
        if amount > self.mp:
            return False
        self.mp -= amount
        return True

    def full_restore(self) -> None:
        stats = self.stats
        self.hp, self.mp = stats.max_hp, stats.max_mp

    # ---------- save/load ----------
    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "class": self.char_class.id,
            "level": self.level,
            "xp": self.xp,
            "attributes": dump_attributes(self.attributes),
            "hp_base": self.hp_base,
            "mp_base": self.mp_base,
            "hp": self.hp,
            "mp": self.mp,
            "weapon": {"id": self.weapon.id, "upgrade": self.weapon.upgrade} if self.weapon else None,
            "equipment": {slot: acc.id for slot, acc in self.equipment.items()},
            "offhand": {"id": self.offhand.id, "upgrade": self.offhand.upgrade} if self.offhand else None,
            "class_history": list(self.class_history),
            "items": list(self.items),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], catalog: GameCatalog) -> Character:
        weapon = None
        if data.get("weapon"):
            w = data["weapon"]
            weapon = catalog.get_weapon(w, 0) if isinstance(w, str) else catalog.get_weapon(w["id"], w.get("upgrade", 0))
        equipment = {slot: catalog.get_accessory(aid) for slot, aid in data.get("equipment", {}).items()}
        oh = data.get("offhand")
        offhand = catalog.get_weapon(oh["id"], oh.get("upgrade", 0)) if oh else None
        char_class = catalog.get_class(data["class"])
        mp_base, mp_now = data["mp_base"], data["mp"]
        if mp_base == 0 and char_class.base_mp > 0:   # classe ganhou MP depois do save (ex.: ladino com Bomba de Fumaca)
            lo, hi = char_class.mp_growth
            mp_base = char_class.base_mp + round((data["level"] - 1) * (lo + hi) / 2)
            mp_now = -1                               # comeca com o MP cheio
        ch = cls(
            name=data["name"],
            char_class=char_class,
            attributes=parse_attributes(data["attributes"]),
            hp_base=data["hp_base"],
            mp_base=mp_base,
            level=data["level"],
            xp=data["xp"],
            weapon=weapon,
            equipment=equipment,
            offhand=offhand,
            class_history=list(data.get("class_history", [])),
            items=list(data.get("items", [])),
            hp=data["hp"],
            mp=mp_now,
        )
        if data.get("accessory"):   # saves antigos
            ch.equip_accessory(catalog.get_accessory(data["accessory"]))
        return ch
