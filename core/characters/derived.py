"""Formulas dos atributos derivados. Centralizadas aqui para facilitar o balanceamento."""
from __future__ import annotations

from dataclasses import dataclass

from core.characters.attributes import Attribute, Attributes
from core.characters.catalog import CharacterClass, Weapon

HP_PER_CON = 1
MP_PER_INT = 0.5
MOV_DIVISOR = 40          # cada 40 pontos de DES+CON = +1 MOV (ate o teto da classe)
LEADERSHIP_DIVISOR = 10   # bonus da aura = CAR // 10
SHOP_DISCOUNT_CAP = 25
HESITATION_CAP = 20


@dataclass(frozen=True, slots=True)
class DerivedStats:
    max_hp: int
    max_mp: int
    attack: int
    defense: int
    magic_power: int
    agility: int
    hit: int
    evasion: int
    crit: int
    mov: int
    leadership_aura: int      # bonus de acerto/defesa para aliados adjacentes
    shop_discount_pct: int
    hesitation_pct: int       # chance de o inimigo hesitar ao enfrentar este personagem


def movement_points(cls: CharacterClass, attrs: Attributes) -> int:
    bonus = (attrs[Attribute.DEXTERITY] + attrs[Attribute.CONSTITUTION]) // MOV_DIVISOR
    return cls.base_mov + min(cls.mov_bonus_cap, bonus)


OFFHAND_ATTACK = 0.5     # 2a arma soma metade do ataque dela
OFFHAND_MAGIC = 1.0      # e todo o poder magico (varinha na outra mao potencializa magias)


def compute_derived(cls: CharacterClass, attrs: Attributes, hp_base: int, mp_base: int,
                    weapon: Weapon | None, offhand: Weapon | None = None) -> DerivedStats:
    a = attrs
    w_attack = (weapon.attack if weapon else 0) + (int(offhand.attack * OFFHAND_ATTACK) if offhand else 0)
    w_magic = (weapon.magic if weapon else 0) + (int(offhand.magic * OFFHAND_MAGIC) if offhand else 0)
    w_hit = weapon.hit if weapon else 0
    w_crit = weapon.crit if weapon else 0
    cha = a[Attribute.CHARISMA]

    return DerivedStats(
        max_hp=hp_base + a[Attribute.CONSTITUTION] * HP_PER_CON,
        max_mp=mp_base + int(a[Attribute.INTELLIGENCE] * MP_PER_INT) if cls.uses_magic else 0,
        attack=a[Attribute.STRENGTH] + w_attack,
        defense=a[Attribute.DEFENSE],
        magic_power=a[Attribute.INTELLIGENCE] + w_magic,
        agility=a[Attribute.DEXTERITY],
        hit=a[Attribute.DEXTERITY] * 2 + a[Attribute.LUCK] // 2 + w_hit,
        evasion=a[Attribute.DEXTERITY] * 2 + a[Attribute.LUCK] // 2,
        crit=a[Attribute.LUCK] // 2 + a[Attribute.DEXTERITY] // 5 + w_crit,
        mov=movement_points(cls, a),
        leadership_aura=cha // LEADERSHIP_DIVISOR,
        shop_discount_pct=min(SHOP_DISCOUNT_CAP, cha // 4),
        hesitation_pct=min(HESITATION_CAP, cha // 5),
    )
