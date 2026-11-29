"""Resolve ataques e magias: sorteia, aplica dano/cura e distribui XP.

Fluxo do ataque fisico (estilo SF2):
  1. defensor com Carisma pode fazer o atacante hesitar (acao perdida);
  2. golpe do atacante;
  3. chance de ataque duplo (atacante mais agil);
  4. chance de contra-ataque, se o defensor sobreviveu e alcanca o atacante.
"""
from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field

from core.characters import Attribute, GameCatalog, LevelUpResult, gain_xp, known_spells
from core.combat import experience, formulas
from core.combat.targeting import distance, in_weapon_range, spell_affected_units, spell_area
from core.combat.unit import BattleUnit
from core.terrain import BattleMap, Pos

DEFAULT_XP_TEAMS = frozenset({"ally"})


@dataclass(frozen=True, slots=True)
class Strike:
    attacker: BattleUnit
    defender: BattleUnit
    hit: bool
    crit: bool
    damage: int
    defender_hp_after: int
    killed: bool
    is_counter: bool = False
    is_double: bool = False
    reflected: int = 0      # dano devolvido ao atacante pelo Escudo Refletor


@dataclass
class ActionOutcome:
    xp: dict[BattleUnit, int] = field(default_factory=dict)
    level_ups: dict[BattleUnit, list[LevelUpResult]] = field(default_factory=dict)


@dataclass
class AttackOutcome(ActionOutcome):
    strikes: list[Strike] = field(default_factory=list)
    hesitated: bool = False
    revealed: bool = False      # o atacante estava furtivo e saiu da fumaca ao atacar
    focus: bool = False         # o defensor estava em Foco Total: esquivou e contra-atacou

    @property
    def defeated(self) -> list[BattleUnit]:
        return [s.defender for s in self.strikes if s.killed]


@dataclass(frozen=True, slots=True)
class SpellEffect:
    target: BattleUnit
    amount: int        # dano ou cura efetivamente aplicada
    hp_after: int
    killed: bool
    crit: bool = False   # tecnica com critico garantido
    stun: int = 0        # turnos de atordoamento aplicados
    bleed: int = 0       # sangramento aplicado (HP por turno)
    puppet: int = 0      # Pacto dos Ossos: virou marionete por N turnos
    strikes: tuple = ()  # tecnicas de varios golpes: ((dano, critico, hp_depois), ...)
    dodged: bool = False  # o alvo estava em Foco Total e esquivou do golpe
    reflected: int = 0    # dano devolvido ao conjurador pelo Escudo Refletor do alvo


@dataclass
class SpellOutcome(ActionOutcome):
    spell_name: str = ""
    spell_id: str = ""
    style: str = "magic"
    spell_level: int = 0
    kind: str = ""
    mp_spent: int = 0
    resource: str = "MP"      # "SP" para as classes de combate (core/combat/skill_points.py)
    effects: list[SpellEffect] = field(default_factory=list)
    drained: int = 0          # HP recuperado pelo conjurador (magias de dreno)

    @property
    def defeated(self) -> list[BattleUnit]:
        return [e.target for e in self.effects if e.killed]


ITEM_RANGE = 1   # itens: em si mesmo ou em aliado adjacente


@dataclass
class ItemOutcome(ActionOutcome):
    item_name: str = ""
    kind: str = ""
    target: BattleUnit | None = None
    amount: int = 0
    attribute: str | None = None

    @property
    def defeated(self) -> list[BattleUnit]:
        return []


def _roll(pct: int, rng: random.Random) -> bool:
    return rng.randrange(100) < pct


def _strike(att: BattleUnit, dfn: BattleUnit, battle_map: BattleMap, units: list[BattleUnit],
            rng: random.Random, sure: bool = False, **flags) -> Strike:
    fc = formulas.strike_forecast(att, dfn, battle_map, units)
    if not sure and not _roll(fc.hit_pct, rng):
        return Strike(att, dfn, False, False, 0, dfn.character.hp, False, **flags)
    crit = _roll(fc.crit_pct, rng)
    variance = rng.uniform(1 - formulas.DAMAGE_VARIANCE, 1 + formulas.DAMAGE_VARIANCE)
    from core.combat import weapon_fx
    crit_mult = weapon_fx.fx(att, "crit_mult") or formulas.CRIT_MULTIPLIER
    damage = fc.damage * variance * (crit_mult if crit else 1)
    dealt = dfn.character.take_damage(max(1, round(damage)))
    experience.record(att, dfn, dealt)
    weapon_fx.after_hit(att, dfn, dealt)
    from core.combat.skill_points import gain
    gain(att, dealt, crit)                            # classes de combate: acertar rende SP (critico rende mais)
    return Strike(att, dfn, True, crit, dealt, dfn.character.hp, not dfn.is_alive,
                  reflected=reflect(dfn, att, dealt), **flags)


def reflect(dfn: BattleUnit, att: BattleUnit, dealt: int) -> int:
    """Escudo Refletor: devolve pct% do dano recebido ao atacante, sem mata-lo. Devolve o dano refletido."""
    b = next((b for b in dfn.buffs if b["stat"] == "reflect"), None)
    if b is None or dealt <= 0 or not att.is_alive or att.character.hp <= 1:
        return 0
    back = min(max(1, round(dealt * b["pct"] / 100)), att.character.hp - 1)
    back = att.character.take_damage(back)
    experience.record(dfn, att, back)
    return back


def _award_xp(outcome: ActionOutcome, rng: random.Random, xp_teams: Collection[str]) -> None:
    for unit, xp in list(outcome.xp.items()):
        xp = min(experience.MAX_XP_PER_ACTION, xp)
        if experience.XP_SCALE != 1.0:
            xp = max(experience.MISS_XP, round(xp * experience.XP_SCALE))
        outcome.xp[unit] = xp
        if unit.team in xp_teams and unit.is_alive:
            ups = gain_xp(unit.character, xp, rng)
            if ups:
                outcome.level_ups[unit] = ups


def resolve_attack(att: BattleUnit, dfn: BattleUnit, battle_map: BattleMap,
                   units: Iterable[BattleUnit], rng: random.Random,
                   xp_teams: Collection[str] = DEFAULT_XP_TEAMS) -> AttackOutcome:
    units = list(units)
    if not att.is_alive or not dfn.is_alive:
        raise ValueError("Atacante e defensor precisam estar vivos")
    if not att.is_enemy_of(dfn):
        raise ValueError("Nao e possivel atacar um aliado")
    if not in_weapon_range(att, dfn.pos):
        raise ValueError(f"{dfn.name} esta fora do alcance de {att.name}")

    outcome = AttackOutcome()
    if _roll(dfn.character.stats.hesitation_pct, rng):
        outcome.hesitated = True
        return outcome

    double_pct = formulas.double_attack_pct(att, dfn, units)
    counter_pct = formulas.counter_pct(att, dfn, units)

    focus = next((b for b in dfn.buffs if b["stat"] == "focus"), None)
    if focus is not None:                    # Foco Total: esquiva garantida e contra-ataque certeiro
        dfn.buffs.remove(focus)
        outcome.focus = True
        outcome.strikes.append(Strike(att, dfn, False, False, 0, dfn.character.hp, False))
        if formulas.can_counter(att, dfn):
            outcome.strikes.append(_strike(dfn, att, battle_map, units, rng, sure=True, is_counter=True))
    else:
        _exchange(att, dfn, battle_map, units, rng, outcome, double_pct, counter_pct)

    from core.combat.stealth import reveal
    outcome.revealed = reveal(att)                      # atacou: sai da fumaca
    xp: dict[BattleUnit, int] = defaultdict(int)
    for s in outcome.strikes:
        xp[s.attacker] += (experience.damage_xp(s.attacker.character, s.defender.character, s.damage, False)
                           if s.hit else experience.MISS_XP)
        if s.killed:                                     # bonus de abate repartido entre quem causou dano
            experience.merge(xp, experience.kill_xp(s.defender, s.attacker))
    outcome.xp = dict(xp)
    _award_xp(outcome, rng, xp_teams)
    return outcome


def _exchange(att, dfn, battle_map, units, rng, outcome, double_pct, counter_pct) -> None:
    outcome.strikes.append(_strike(att, dfn, battle_map, units, rng))
    if dfn.is_alive and _roll(double_pct, rng):
        outcome.strikes.append(_strike(att, dfn, battle_map, units, rng, is_double=True))
    if formulas.can_counter(att, dfn) and att.is_alive and _roll(counter_pct, rng):
        outcome.strikes.append(_strike(dfn, att, battle_map, units, rng, is_counter=True))


def resolve_spell(caster: BattleUnit, spell_id: str, spell_level: int, target_pos: Pos,
                  battle_map: BattleMap, units: Iterable[BattleUnit], catalog: GameCatalog,
                  rng: random.Random, xp_teams: Collection[str] = DEFAULT_XP_TEAMS) -> SpellOutcome:
    units = list(units)
    ch = caster.character
    if known_spells(ch, catalog).get(spell_id, 0) < spell_level:
        raise ValueError(f"{caster.name} nao conhece {spell_id} nivel {spell_level}")
    spell = catalog.get_spell(spell_id)
    level = spell.level(spell_level)
    from core.combat.techniques import shield_ok, spell_range, stun_turns, terrain_ok, weapon_ok
    if not weapon_ok(caster, spell):
        raise ValueError(f"{caster.name} precisa da arma certa para {spell_id}")
    if not shield_ok(caster, spell):
        raise ValueError(f"{caster.name} precisa de um escudo para {spell_id}")
    if not terrain_ok(caster, spell, battle_map):
        raise ValueError(f"{caster.name} precisa estar no terreno certo para {spell_id}")
    lo, hi = spell_range(caster, spell, level)
    if not lo <= distance(caster.pos, target_pos) <= hi:
        raise ValueError("Alvo fora do alcance da magia")
    from core.combat import skill_points
    from core.combat.weapon_fx import mp_cost
    cost = level.mp if skill_points.uses_sp(caster) else mp_cost(caster, level.mp, spell.kind)
    if not skill_points.pay(caster, cost):
        raise ValueError(f"{caster.name} nao tem {skill_points.label(caster)} suficiente")

    outcome = SpellOutcome(spell_name=spell.name, spell_id=spell_id, style=spell.style, spell_level=spell_level,
                           kind=spell.kind, mp_spent=cost, resource=skill_points.label(caster))
    from core.combat.targeting import cap_targets
    targets = cap_targets(spell_affected_units(caster, spell.target, spell_area(battle_map, target_pos, level), units),
                          target_pos, level.targets)
    total_xp = 0
    kill_bonus: dict = {}
    for t in targets:
        if spell.kind == "buff":
            from core.combat.buffs import add_buff
            add_buff(t, spell.buff_stat, level.power, level.turns, **({"mov": level.mov} if level.mov else {}))
            for stat, pct in spell.extra_buffs:          # Furia Berserker: +ataque e -defesa junto
                add_buff(t, stat, pct, level.turns)
            amount = level.power
            total_xp += 10
            outcome.effects.append(SpellEffect(t, amount, t.character.hp, False))
            continue
        if spell.kind == "damage":
            focus = next((b for b in t.buffs if b["stat"] == "focus"), None) if level.stat == "attack" else None
            if focus is not None and t.is_enemy_of(caster):     # Foco Total: tecnica fisica tambem e esquivada
                t.buffs.remove(focus)
                outcome.effects.append(SpellEffect(t, 0, t.character.hp, False, dodged=True))
                total_xp += experience.MISS_XP
                continue
            base = formulas.spell_damage(caster, t, level, battle_map, spell_id, spell)
            if spell.split and len(targets) > 1:           # golpe fisico em area: a forca se divide entre os alvos
                base /= len(targets)
            amount, crit_any, strikes = 0, bool(spell.crit_pct), []
            for _ in range(spell.hits):
                if not t.is_alive:
                    break
                variance = rng.uniform(1 - formulas.DAMAGE_VARIANCE, 1 + formulas.DAMAGE_VARIANCE)
                crit = bool(spell.crit_chance) and _roll(spell.crit_chance, rng)
                dealt = t.character.take_damage(
                    max(1, round(base * variance * (formulas.CRIT_MULTIPLIER if crit else 1))))
                amount += dealt
                experience.record(caster, t, dealt)
                crit_any = crit_any or crit
                strikes.append((dealt, crit or bool(spell.crit_pct), t.character.hp))
            total_xp += experience.damage_xp(ch, t.character, amount, False)
            if not t.is_alive:
                experience.merge(kill_bonus, experience.kill_xp(t, caster))
            reflected = reflect(t, caster, amount) if level.stat == "attack" and t.is_enemy_of(caster) else 0
            stun = stun_turns(spell, t) if t.is_alive else 0
            if spell.stun_on_crit and not crit_any:            # Furia do Norte: so atordoa no critico
                stun = 0
            if stun:
                from core.combat.buffs import add_buff
                add_buff(t, "stun", stun, stun)      # pct = turnos que ainda vai perder
            bleed = 0
            if spell.bleed_pct and t.is_alive:
                from core.combat.weapon_fx import immune
                if not immune(t):
                    from core.combat.buffs import add_buff
                    bleed = max(1, round(t.character.stats.max_hp * spell.bleed_pct / 100))
                    add_buff(t, "bleed", bleed, spell.bleed_turns - 1)   # sangra no inicio de N turnos do alvo
            outcome.effects.append(SpellEffect(t, amount, t.character.hp, not t.is_alive, crit_any, stun,
                                               bleed, strikes=tuple(strikes) if spell.hits > 1 else (),
                                               reflected=reflected))
            continue
        else:
            amount = t.character.heal(formulas.spell_heal(caster, level))
            total_xp += experience.heal_xp(amount, t.character.stats.max_hp)
        outcome.effects.append(SpellEffect(t, amount, t.character.hp, not t.is_alive))

    if spell.kind == "damage":
        from core.combat.stealth import reveal
        reveal(caster)
    if spell.kind == "damage" and spell.drain_pct and rng.uniform(0, 100) < spell.drain_pct:
        outcome.drained = ch.heal(sum(e.amount for e in outcome.effects))
    outcome.xp = {caster: max(experience.MISS_XP, total_xp)}
    experience.merge(outcome.xp, kill_bonus)
    _award_xp(outcome, rng, xp_teams)
    return outcome


def item_targets(user: BattleUnit, units: Iterable[BattleUnit]) -> list[BattleUnit]:
    return [u for u in units if u.is_alive and not u.is_enemy_of(user)
            and distance(u.pos, user.pos) <= ITEM_RANGE]


def resolve_item(user: BattleUnit, slot: int, target: BattleUnit, catalog: GameCatalog,
                 rng: random.Random, xp_teams: Collection[str] = DEFAULT_XP_TEAMS) -> ItemOutcome:
    """Consome o item no `slot` do inventario de `user` e aplica no `target`."""
    if not 0 <= slot < len(user.character.items):
        raise ValueError(f"{user.name} nao tem item no espaco {slot}")
    if target.is_enemy_of(user) or not target.is_alive:
        raise ValueError("Itens so podem ser usados em aliados vivos")
    if distance(user.pos, target.pos) > ITEM_RANGE:
        raise ValueError("Alvo longe demais para usar o item")
    item = catalog.get_consumable(user.character.remove_item(slot))
    ch = target.character
    if item.kind == "heal_hp":
        amount = ch.heal(item.power)
    elif item.kind == "heal_mp":
        amount = ch.restore_mp(item.power)
    elif item.kind == "heal_all":
        amount = ch.heal(item.power)
        ch.restore_mp(item.power)
    elif item.kind == "boost":
        ch.attributes[Attribute(item.attribute)] += item.power
        amount = item.power
    elif item.kind in ("buff", "cure", "ward"):
        from core.combat.buffs import add_buff
        if item.kind == "buff":
            for stat in item.buffs:
                add_buff(target, stat, item.power, item.turns)
        elif item.kind == "cure":
            target.buffs[:] = [b for b in target.buffs if b["stat"] not in ("poison", "bleed")]
            add_buff(target, "immune", 1, item.turns)
        else:
            add_buff(target, "ward", 1, item.turns)
        amount = item.power
    else:
        raise ValueError(f"Tipo de item desconhecido: {item.kind}")
    outcome = ItemOutcome(item_name=item.name, kind=item.kind, target=target, amount=amount,
                          attribute=item.attribute)
    healing = item.kind in ("heal_hp", "heal_mp", "heal_all")
    outcome.xp = {user: experience.heal_xp(amount) if healing else experience.MISS_XP}
    _award_xp(outcome, rng, xp_teams)
    return outcome
