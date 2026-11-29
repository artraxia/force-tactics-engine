"""Catalogo de dados de jogo: classes, armas, acessorios, consumiveis, materiais e magias (lidos de JSON)."""
from __future__ import annotations

from core.i18n import tr

import json
from dataclasses import dataclass, replace
from pathlib import Path

from core.characters.attributes import Attributes, parse_attributes
from core.terrain.terrain import MovementType

# Partes do corpo onde acessorios encaixam (kind do acessorio -> slots possiveis)
ACCESSORY_KINDS = ("ring", "necklace", "armor", "shirt", "earring", "head", "shield")
EQUIP_SLOTS: tuple[tuple[str, str, str], ...] = (
    # (slot_id, kind, rotulo)
    ("head", "head", tr('Cabeca')),
    ("earring_l", "earring", tr('Orelha esq.')),
    ("earring_r", "earring", tr('Orelha dir.')),
    ("necklace", "necklace", tr('Pescoco')),
    ("armor", "armor", tr('Armadura')),
    ("offhand", "shield", tr('Mao secundaria')),      # escudo (ou, para quem pode, uma 2a arma: Character.offhand)
    ("shirt", "shirt", tr('Camisa interna')),
    ("ring_l1", "ring", tr('Mao esq. anel 1')),
    ("ring_l2", "ring", tr('Mao esq. anel 2')),
    ("ring_r1", "ring", tr('Mao dir. anel 1')),
    ("ring_r2", "ring", tr('Mao dir. anel 2')),
)
SLOT_KIND = {slot: kind for slot, kind, _ in EQUIP_SLOTS}
SLOT_LABEL = {slot: label for slot, _, label in EQUIP_SLOTS}
KIND_LABEL = {"ring": tr('Anel'), "necklace": tr('Colar'), "armor": tr('Armadura'), "shield": tr('Escudo'), "shirt": tr('Camisa'), "earring": tr('Brinco'), "head": tr('Tiara')}

MAX_UPGRADE = 5
EPIC_MAX_UPGRADE = 3        # armas epicas so sobem ate +3 na forja
UPGRADE_ATTACK = 2          # por nivel (armas de magia: +1 ataque e +1 magia)
UPGRADE_HIT_EVERY = 2       # +2 de acerto a cada 2 niveis


@dataclass(frozen=True, slots=True)
class TerrainAffinity:
    """Bonus de uma classe quando esta sobre um terreno afim ou a ate `radius` casas dele."""
    terrains: frozenset[str]
    radius: int = 1
    hp_regen_pct: int = 0
    attack_pct: int = 0
    mov_pct: int = 0
    magic_pct: int = 0      # bonus no dano das magias


@dataclass(frozen=True, slots=True)
class CharacterClass:
    id: str
    name: str
    movement: MovementType
    base_mov: int
    mov_bonus_cap: int
    weapon_types: frozenset[str]
    base_hp: int
    base_mp: int
    hp_growth: tuple[int, int]
    mp_growth: tuple[int, int]
    base_attributes: Attributes
    growth: Attributes  # % por level
    max_level: int
    promotes_to: str | None = None
    promotion_level: int | None = None
    promotion_bonus: Attributes | None = None
    promotion_bonus_hp: int = 0
    promotion_bonus_mp: int = 0
    spells: dict[str, dict[int, int]] | None = None  # magia -> {nivel_magia: nivel_personagem}
    affinity: TerrainAffinity | None = None            # bonus perto de certos terrenos (ex.: tritao na agua)
    weapon_only: dict[str, frozenset[str]] | None = None   # tipo -> armas permitidas (ex.: ladino so arco curto)
    heal_aura: tuple[int, int] | None = None   # (raio, HP): aliados perto recuperam HP no turno deles (clerigos)
    offhand_types: frozenset[str] = frozenset()  # tipos de arma de UMA mao aceitos na mao secundaria (2 armas)
    low_hp_crit: tuple[int, int, int] | None = None   # (limiar %HP, bonus no limiar, bonus maximo) de critico
    bleed_aura: tuple[int, int] | None = None         # (raio, HP): inimigos perto sangram no inicio do turno deles
    song_aura: tuple[int, int, int] | None = None     # (raio, %DEF, %AGI): aliados perto ficam mais duros/ageis (bardos)
    one_handed: frozenset[str] = frozenset()          # tipos de arma que ESTA classe usa com uma mao (bardo: arco curto)
    sp: int = 0              # > 0: usa SP (pontos de tecnica, ganhos ao acertar golpes) em vez de MP; base do SP maximo

    def hands(self, weapon) -> int:
        """Maos que a arma ocupa para esta classe (o bardo segura o arco curto com uma mao e a adaga na outra)."""
        return 1 if weapon.type in self.one_handed else weapon.hands

    @property
    def uses_magic(self) -> bool:
        return self.base_mp > 0

    @property
    def uses_sp(self) -> bool:
        return self.sp > 0

    def allows_weapon(self, weapon_id: str, weapon_type: str) -> bool:
        if weapon_type not in self.weapon_types:
            return False
        only = (self.weapon_only or {}).get(weapon_type)
        return only is None or weapon_id in only


@dataclass(frozen=True, slots=True)
class Weapon:
    """Arma do catalogo. `upgrade` > 0 e uma copia aprimorada (veja `upgraded`)."""
    id: str
    name: str
    type: str
    attack: int
    magic: int = 0
    hit: int = 0
    crit: int = 0
    min_range: int = 1
    max_range: int = 1
    price: int = 0
    tier: int = 1                      # 1 bronze, 2 ferro, 3 aco, 4 lendaria, 5 epica
    bonus: Attributes | None = None    # bonus de atributo ao equipar
    reforge_to: str | None = None      # id da lendaria obtida ao reforjar (so no +5)
    upgrade: int = 0
    source: Weapon | None = None       # arma base de uma copia aprimorada
    hands: int = 1                     # 2 = duas maos (arcos, bestas, cajados grandes...): sem mao secundaria
    effects: tuple = ()                # efeitos especiais ((nome, valor), ...): veja core/combat/weapon_fx.py

    def effect(self, key: str, default: float = 0):
        return next((v for k, v in self.effects if k == key), default)

    @property
    def is_epic(self) -> bool:
        return self.tier >= 5

    @property
    def max_upgrade(self) -> int:
        """Epicas so chegam ao +3 na forja."""
        return EPIC_MAX_UPGRADE if self.base.is_epic else MAX_UPGRADE

    @property
    def display_name(self) -> str:
        return f"{self.name} +{self.upgrade}" if self.upgrade else self.name

    @property
    def is_legendary(self) -> bool:
        return self.tier >= 4

    def upgraded(self, level: int) -> Weapon:
        """Copia da arma base com `level` aprimoramentos aplicados."""
        if not 0 <= level <= self.max_upgrade:
            raise ValueError(f"Aprimoramento {level} invalido (0..{self.max_upgrade})")
        base = self.base
        if level == 0:
            return base
        if base.magic:
            atk, mag = base.attack + level, base.magic + level
        else:
            atk, mag = base.attack + level * UPGRADE_ATTACK, base.magic
        return replace(base, attack=atk, magic=mag, hit=base.hit + 2 * (level // UPGRADE_HIT_EVERY),
                       upgrade=level, source=base)

    @property
    def base(self) -> Weapon:
        return self.source or self


@dataclass(frozen=True, slots=True)
class Accessory:
    id: str
    name: str
    bonus: Attributes
    kind: str = "ring"   # ring | necklace | armor | shirt | earring | head
    price: int = 0
    classes: frozenset[str] | None = None   # None = todos; senao so estas classes (vale tambem apos promover)
    look: str = ""                          # armaduras: light | heavy | robe (variante de sprite do heroi)
    tier: int = 1                           # 5 = epico (a loja paga 10% na venda)
    effects: tuple = ()                     # efeitos especiais ((nome, valor), ...): core/combat/weapon_fx.py

    def effect(self, key: str, default: float = 0):
        return next((v for k, v in self.effects if k == key), default)

    @property
    def is_epic(self) -> bool:
        return self.tier >= 5


@dataclass(frozen=True, slots=True)
class Consumable:
    id: str
    name: str
    kind: str                      # heal_hp | heal_mp | heal_all | boost | buff | cure | ward | revive
    power: int                     # HP/MP (9999 = tudo), % do buff, % de HP na ressurreicao
    attribute: str | None = None   # para "boost": sigla do atributo (FOR, DEF...)
    price: int = 0
    buffs: tuple = ()              # buff: atributos de batalha que sobem (attack, defense, agility)
    turns: int = 0                 # buff/cure/ward: duracao em turnos de quem usa


@dataclass(frozen=True, slots=True)
class Material:
    id: str
    name: str
    rarity: str
    price: int = 0   # 0 = nao vende na loja (so drop/bau)


@dataclass(frozen=True, slots=True)
class SpellLevel:
    level: int
    mp: int
    power: int
    min_range: int
    max_range: int
    area: int
    stat: str = "magic"      # "attack": tecnica marcial (escala com o ataque fisico, reduzida pela defesa)
    turns: int = 0           # kind buff: quantos turnos do alvo o efeito dura (power = % de bonus)
    targets: int = 0         # maximo de alvos na area (0 = todos); os mais perto do centro primeiro
    mov: int = 0             # buff de furtividade: casas extras de movimento


@dataclass(frozen=True, slots=True)
class Spell:
    id: str
    name: str
    kind: str    # "damage" | "heal" | "revive" | "buff"
    target: str  # "enemy" | "ally"
    levels: tuple[SpellLevel, ...]
    drain_pct: int = 0   # chance (%) de o dano causado voltar como HP para o conjurador
    style: str = "magic"  # animacao: magic (pose especial) | strike (golpe corpo a corpo) | ki (pose especial)
    buff_stat: str = ""   # kind buff: atributo de batalha que sobe (attack | defense | agility)
    # tecnicas de arma (core/combat/techniques.py)
    weapon: tuple[str, ...] = ()   # tipos de arma exigidos (vazio = qualquer); fora disso a tecnica nao aparece
    weapon_range: bool = False     # alcance = o da arma equipada (arcos e bestas), nao o do nivel
    crit_pct: int = 0              # > 0: critico garantido com +crit_pct% de dano
    stealth_crit_pct: int = 0      # com furtividade, o bonus do critico garantido passa a ser este
    stun: int = 0                  # turnos que o alvo perde (chefes perdem no maximo 1)
    dmg_pct: int = 100             # % do dano da tecnica (dano moderado < 100)
    bleed_pct: int = 0             # sangramento: % do HP maximo perdido por turno do alvo
    bleed_turns: int = 0
    puppet: int = 0                # Pacto dos Ossos: se matar, o alvo vira marionete por N turnos e depois explode
    terrain: tuple[str, ...] = ()  # so pode ser usada com o conjurador sobre um destes terrenos (tritao: agua)
    crit_chance: int = 0           # chance (%) de critico por golpe (sem o critico garantido de crit_pct)
    hits: int = 1                  # golpes por uso (Golpe Duplo: 2), cada um com o proprio sorteio de critico
    stun_on_crit: bool = False     # so atordoa se sair critico
    split: bool = False            # golpe em area: forca total em 1 alvo, dividida entre os alvos quando pega varios
    range_bonus: int = 0           # casas a mais no alcance da arma (weapon_range)
    shield: bool = False           # so com escudo equipado (Escudo Refletor da cavalaria)
    extra_buffs: tuple[tuple[str, int], ...] = ()   # buffs aplicados junto (pode ser negativo: Furia Berserker)

    def level(self, n: int) -> SpellLevel:
        if not 1 <= n <= len(self.levels):
            raise ValueError(f"{self.name} nao tem nivel {n}")
        return self.levels[n - 1]


class GameCatalog:
    def __init__(self, classes: dict[str, CharacterClass], weapons: dict[str, Weapon],
                 accessories: dict[str, Accessory], spells: dict[str, Spell] | None = None,
                 consumables: dict[str, Consumable] | None = None,
                 materials: dict[str, Material] | None = None):
        self.classes = classes
        self.weapons = weapons
        self.accessories = accessories
        self.spells = spells or {}
        self.consumables = consumables or {}
        self.materials = materials or {}
        self._validate()

    @classmethod
    def from_dir(cls, data_dir: str | Path) -> GameCatalog:
        data_dir = Path(data_dir)
        raw_classes = json.loads((data_dir / "classes.json").read_text(encoding="utf-8"))["classes"]
        raw_items = json.loads((data_dir / "items.json").read_text(encoding="utf-8"))

        classes = {
            cid: CharacterClass(
                id=cid,
                name=tr(c["name"]),
                movement=MovementType(c["movement"]),
                base_mov=c["base_mov"],
                mov_bonus_cap=c["mov_bonus_cap"],
                weapon_types=frozenset(c["weapon_types"]),
                base_hp=c["base_hp"],
                base_mp=c["base_mp"],
                hp_growth=tuple(c["hp_growth"]),
                mp_growth=tuple(c["mp_growth"]),
                base_attributes=parse_attributes(c["base_attributes"]),
                growth=parse_attributes(c["growth"]),
                max_level=c["max_level"],
                promotes_to=c.get("promotes_to"),
                promotion_level=c.get("promotion_level"),
                promotion_bonus=parse_attributes(c["promotion_bonus"]) if "promotion_bonus" in c else None,
                promotion_bonus_hp=c.get("promotion_bonus_hp", 0),
                promotion_bonus_mp=c.get("promotion_bonus_mp", 0),
                spells={sp: {int(k): v for k, v in lv.items()} for sp, lv in c.get("spells", {}).items()},
                affinity=TerrainAffinity(
                    terrains=frozenset(c["affinity"]["terrains"]), radius=c["affinity"].get("radius", 1),
                    hp_regen_pct=c["affinity"].get("hp_regen_pct", 0), attack_pct=c["affinity"].get("attack_pct", 0),
                    mov_pct=c["affinity"].get("mov_pct", 0),
                    magic_pct=c["affinity"].get("magic_pct", 0)) if c.get("affinity") else None,
                weapon_only={t: frozenset(ids) for t, ids in c["weapon_only"].items()} if c.get("weapon_only") else None,
                heal_aura=(c["heal_aura"]["radius"], c["heal_aura"]["hp"]) if c.get("heal_aura") else None,
                offhand_types=frozenset(c.get("offhand_weapons", [])),
                low_hp_crit=(c["low_hp_crit"]["below_pct"], c["low_hp_crit"]["min_bonus"], c["low_hp_crit"]["max_bonus"])
                if c.get("low_hp_crit") else None,
                bleed_aura=(c["bleed_aura"]["radius"], c["bleed_aura"]["hp"]) if c.get("bleed_aura") else None,
                song_aura=(c["song_aura"]["radius"], c["song_aura"]["def_pct"], c["song_aura"]["agi_pct"])
                if c.get("song_aura") else None,
                one_handed=frozenset(c.get("one_handed", [])),
                sp=c.get("sp", 0),
            )
            for cid, c in raw_classes.items()
        }
        weapons = {
            wid: Weapon(
                id=wid, name=tr(w["name"]), type=w["type"], attack=w["attack"],
                magic=w.get("magic", 0), hit=w.get("hit", 0), crit=w.get("crit", 0),
                min_range=w["range"][0], max_range=w["range"][1], price=w.get("price", 0),
                tier=w.get("tier", 1), bonus=parse_attributes(w["bonus"]) if w.get("bonus") else None,
                reforge_to=w.get("reforge_to"), hands=w.get("hands", 1),
                effects=tuple(sorted((w.get("effects") or {}).items())),
            )
            for wid, w in raw_items["weapons"].items()
        }
        accessories = {
            aid: Accessory(id=aid, name=tr(a["name"]), bonus=parse_attributes(a["bonus"]),
                           kind=a.get("kind", "ring"), price=a.get("price", 0),
                           classes=frozenset(a["classes"]) if a.get("classes") else None,
                           look=a.get("look", ""), tier=a.get("tier", 1),
                           effects=tuple(sorted((a.get("effects") or {}).items())))
            for aid, a in raw_items["accessories"].items()
        }
        spells: dict[str, Spell] = {}
        spells_file = data_dir / "spells.json"
        if spells_file.exists():
            raw_spells = json.loads(spells_file.read_text(encoding="utf-8"))["spells"]
            spells = {
                sid: Spell(
                    id=sid, name=tr(sp["name"]), kind=sp["kind"], target=sp["target"], drain_pct=sp.get("drain_pct", 0),
                    style=sp.get("style", "magic"), buff_stat=sp.get("buff_stat", ""),
                    weapon=tuple(sp.get("weapon", [])), weapon_range=sp.get("weapon_range", False),
                    crit_pct=sp.get("crit_pct", 0), stealth_crit_pct=sp.get("stealth_crit_pct", 0),
                    stun=sp.get("stun", 0), dmg_pct=sp.get("dmg_pct", 100),
                    bleed_pct=sp.get("bleed_pct", 0), bleed_turns=sp.get("bleed_turns", 0), puppet=sp.get("puppet", 0),
                    terrain=tuple(sp.get("terrain", [])), crit_chance=sp.get("crit_chance", 0), hits=sp.get("hits", 1),
                    stun_on_crit=sp.get("stun_on_crit", False), split=sp.get("split", False), shield=sp.get("shield", False), range_bonus=sp.get("range_bonus", 0),
                    extra_buffs=tuple((b["stat"], b["pct"]) for b in sp.get("extra_buffs", [])),
                    levels=tuple(
                        SpellLevel(level=i + 1, mp=lv["mp"], power=lv["power"],
                                   min_range=lv["range"][0], max_range=lv["range"][1],
                                   area=lv.get("area", 0), stat=sp.get("stat", "magic"),
                                   turns=lv.get("turns", 0), targets=lv.get("targets", 0), mov=lv.get("mov", 0))
                        for i, lv in enumerate(sp["levels"])
                    ),
                )
                for sid, sp in raw_spells.items()
            }
        consumables = {
            cid: Consumable(id=cid, name=tr(c["name"]), kind=c["kind"], power=c["power"],
                            attribute=c.get("attribute"), price=c.get("price", 0),
                            buffs=tuple(c.get("buffs", [])), turns=c.get("turns", 0))
            for cid, c in raw_items.get("consumables", {}).items()
        }
        materials = {
            mid: Material(id=mid, name=tr(m["name"]), rarity=tr(m.get("rarity", "comum")), price=m.get("price", 0))
            for mid, m in raw_items.get("materials", {}).items()
        }
        return cls(classes, weapons, accessories, spells, consumables, materials)

    def _validate(self) -> None:
        for c in self.classes.values():
            for sid, levels in (c.spells or {}).items():
                if sid not in self.spells:
                    raise ValueError(f"Classe {c.id!r} aprende magia inexistente {sid!r}")
                bad = [lv for lv in levels if not 1 <= lv <= len(self.spells[sid].levels)]
                if bad:
                    raise ValueError(f"Classe {c.id!r}: {sid!r} nao tem os niveis {bad}")
            if c.promotes_to is None:
                continue
            if c.promotes_to not in self.classes:
                raise ValueError(f"Classe {c.id!r} promove para classe inexistente {c.promotes_to!r}")
            if c.promotion_level is None:
                raise ValueError(f"Classe {c.id!r} tem promotes_to mas nao tem promotion_level")
            missing = c.weapon_types - self.classes[c.promotes_to].weapon_types
            for t, ids in (c.weapon_only or {}).items():
                for wid in ids:
                    if wid not in self.weapons or self.weapons[wid].type != t:
                        raise ValueError(f"Classe {c.id!r}: weapon_only {wid!r} nao e uma arma do tipo {t!r}")
            if missing:
                raise ValueError(f"Promocao de {c.id!r} perderia armas: {sorted(missing)}")
        for w in self.weapons.values():
            if w.reforge_to is not None:
                target = self.weapons.get(w.reforge_to)
                if target is None or target.type != w.type:
                    raise ValueError(f"Arma {w.id!r} reforja para {w.reforge_to!r} invalida")
        for a in self.accessories.values():
            if a.kind not in ACCESSORY_KINDS and a.kind != "elite":    # elite: traco oculto de inimigo no NG+
                raise ValueError(f"Acessorio {a.id!r} tem kind invalido {a.kind!r}")
            for cid in a.classes or ():
                if cid not in self.classes:
                    raise ValueError(f"Acessorio {a.id!r} restrito a classe inexistente {cid!r}")

    def get_class(self, class_id: str) -> CharacterClass:
        return self.classes[class_id]

    def get_weapon(self, weapon_id: str, upgrade: int = 0) -> Weapon:
        return self.weapons[weapon_id].upgraded(upgrade)

    def get_accessory(self, accessory_id: str) -> Accessory:
        return self.accessories[accessory_id]

    def get_spell(self, spell_id: str) -> Spell:
        return self.spells[spell_id]

    def get_consumable(self, item_id: str) -> Consumable:
        return self.consumables[item_id]

    def get_material(self, material_id: str) -> Material:
        return self.materials[material_id]
