"""IA dos inimigos (ou de qualquer time controlado pelo computador).

Para cada casa alcancavel, avalia todas as acoes possiveis (ataque fisico, magias de
dano e de cura) e escolhe a de maior pontuacao. Sem alvo ao alcance:
- "aggressive": avanca pelo caminho mais curto ate o oponente mais proximo;
- "hold": fica parado ate algum oponente entrar no alcance.
A IA e deterministica (nao usa sorteio) para ser previsivel e testavel.
"""
from __future__ import annotations

from core.combat.skill_points import can_pay
from core.combat.stealth import hidden_from, is_hidden

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace

from core.characters import GameCatalog, known_spells
from core.combat import (
    BattleUnit, attack_forecast, cells_in_range, in_weapon_range, spell_affected_units,
    spell_area, spell_damage, spell_heal,
)
from core.terrain import BattleMap, MoveRange, Pos, compute_move_range

AGGRESSIVE = "aggressive"
HOLD = "hold"

KILL_BONUS = 30            # pontos extras por provavel abate
COUNTER_WEIGHT = 0.5       # quanto o dano de contra-ataque esperado pesa contra
WOUNDED_WEIGHT = 5         # preferencia por alvos ja feridos
LAND_EFFECT_WEIGHT = 0.1   # preferencia por casas com Land Effect alto
HAZARD_WEIGHT = 1.5      # cada ponto de HP que o terreno tiraria pesa contra o destino
MP_WEIGHT = 0.5            # custo de gastar MP
MIN_HEAL_VALUE = 8         # so cura se recuperar pelo menos isso no total
UNREACHABLE = 10**6


@dataclass(frozen=True)
class AIPlan:
    unit: BattleUnit
    destination: Pos
    path: list[Pos] = field(default_factory=list)
    action: str = "wait"            # "attack" | "spell" | "wait"
    target: BattleUnit | None = None
    spell: tuple[str, int] | None = None
    spell_target: Pos | None = None
    score: float = 0.0


@contextmanager
def _at(unit: BattleUnit, pos: Pos) -> Iterator[None]:
    """Coloca a unidade numa posicao hipotetica durante a avaliacao."""
    original = unit.pos
    unit.pos = pos
    try:
        yield
    finally:
        unit.pos = original


def move_range_for(unit: BattleUnit, battle_map: BattleMap, units: list[BattleUnit],
                   move_points: int | None = None) -> MoveRange:
    opponents = [u.pos for u in units if u.is_alive and u.is_enemy_of(unit)]
    friends = [u.pos for u in units if u.is_alive and not u.is_enemy_of(unit) and u is not unit]
    from core.combat.affinity import move_points as affinity_move_points
    mp = affinity_move_points(unit, battle_map) if move_points is None else move_points
    return compute_move_range(battle_map, unit.pos, mp, unit.movement, blocked=opponents, occupied_by_allies=friends)


def _attack_score(unit, target, battle_map, units, dest) -> float:
    fc = attack_forecast(unit, target, battle_map, units)
    hit = fc.attack.hit_pct / 100
    score = hit * fc.attack.damage
    if fc.attack.damage >= target.character.hp:
        score += KILL_BONUS * hit
    elif fc.counter:
        score -= COUNTER_WEIGHT * (fc.counter_pct / 100) * (fc.counter.hit_pct / 100) * fc.counter.damage
    ch = target.character
    score += WOUNDED_WEIGHT * (1 - ch.hp / max(1, ch.stats.max_hp))
    score += LAND_EFFECT_WEIGHT * battle_map.terrain_at(dest).land_effect
    from core.combat.affinity import hazard_pct
    score -= HAZARD_WEIGHT * hazard_pct(unit, battle_map) * unit.character.stats.max_hp / 100   # lava/brejo
    if is_hidden(unit):              # emboscada: ao atacar sai da fumaca, entao evita terminar cercada
        threat = _threat(unit, battle_map, units)
        score -= AMBUSH_EXPOSURE_WEIGHT * threat
        if threat >= unit.character.hp:
            score -= KILL_BONUS
    return score


def _spell_score(unit, spell, level, center, battle_map, units) -> float:
    area = spell_area(battle_map, center, level)
    from core.combat.targeting import cap_targets
    affected = cap_targets(spell_affected_units(unit, spell.target, area, units), center, level.targets)
    if level.area == 0:                       # alvo unico: nao mira em quem esta na fumaca (area ainda pega)
        affected = [t for t in affected if not hidden_from(t, unit)]
    if not affected:
        return float("-inf")
    score = -MP_WEIGHT * level.mp
    if spell.kind == "damage":
        total = 0
        from core.combat.techniques import expected_factor
        factor = expected_factor(spell)           # Golpe Duplo, critico sorteado
        for t in affected:
            dmg = round(spell_damage(unit, t, level, battle_map, spell.id, spell) * factor
                        / (len(affected) if spell.split else 1))
            total += min(dmg, t.character.hp)
            score += min(dmg, t.character.hp)
            if dmg >= t.character.hp:
                score += KILL_BONUS
            elif spell.stun:                  # atordoar vale como o dano que o alvo deixaria de causar
                from core.combat.techniques import stun_turns
                odds = spell.crit_chance / 100 if spell.stun_on_crit else 1.0
                score += 0.5 * t.character.stats.attack * stun_turns(spell, t) * odds
            if spell.puppet and dmg >= t.character.hp:     # Pacto dos Ossos: a vitima luta pelo grupo 3 turnos
                from core.combat.techniques import is_boss
                if not is_boss(t):
                    score += KILL_BONUS + 0.8 * t.character.stats.attack * spell.puppet
            if spell.bleed_pct and dmg < t.character.hp:   # sangramento: dano garantido nos proximos turnos
                per_turn = max(1, round(t.character.stats.max_hp * spell.bleed_pct / 100))
                score += 0.7 * min(per_turn * spell.bleed_turns, t.character.hp - dmg)
        if spell.drain_pct:   # cura esperada: so vale o que falta de HP
            missing = unit.character.stats.max_hp - unit.character.hp
            score += min(total, missing) * spell.drain_pct / 100
    else:
        healed = sum(min(t.character.stats.max_hp - t.character.hp, spell_heal(unit, level)) for t in affected)
        if healed < MIN_HEAL_VALUE:
            return float("-inf")
        score += healed
    return score


NO_SMOKE = __import__("os").environ.get("FT_NO_SMOKE") == "1"   # simulacoes: comparar sem a fumaca
SMOKE_THREAT_WEIGHT = 0.5   # quanto do dano que a fumaca evitaria vale como pontuacao
SMOKE_HP_SHARE = 1.0        # perigo minimo: o dano esperado mataria (fumaca = fuga)
AMBUSH_EXPOSURE_WEIGHT = 0.7   # furtiva: peso do perigo da casa de onde ataca (vai ficar visivel)
SMOKE_MIN_THREAT = 6        # so se esconde se a casa for realmente perigosa


def _threat(unit: BattleUnit, battle_map: BattleMap, units: list[BattleUnit]) -> float:
    """Dano esperado que os oponentes poderiam causar na unidade (na casa atual) no proximo turno deles."""
    from core.combat.formulas import strike_forecast
    from core.combat.targeting import weapon_range
    total = 0.0
    for opp in units:
        if not (opp.is_alive and opp.is_enemy_of(unit)):
            continue
        reach = opp.move_points + weapon_range(opp)[1]
        if abs(opp.pos[0] - unit.pos[0]) + abs(opp.pos[1] - unit.pos[1]) > reach:
            continue
        fc = strike_forecast(opp, unit, battle_map, units)
        total += fc.damage * fc.hit_pct / 100
    return total


def _smoke_score(unit, level, danger_here, battle_map, units) -> float:
    """Bomba de fumaca (IA dos herois nas simulacoes): fuga quando ficar onde esta seria fatal.
    Vale o dano evitado; entre os destinos, prefere o mais tranquilo (magias de area ainda pegam)."""
    if danger_here is None or danger_here < max(SMOKE_MIN_THREAT, SMOKE_HP_SHARE * unit.character.hp):
        return float("-inf")
    score = SMOKE_THREAT_WEIGHT * danger_here - MP_WEIGHT * level.mp + KILL_BONUS * 0.6
    return score - 0.3 * _threat(unit, battle_map, units)       # unit esta no destino (dentro de _at)


FLIGHT_HP_SHARE = 0.75     # chefe voador levanta voo (2a fase) quando o HP cai a esta fracao


def _flight_score(unit, battle_map, units) -> float:
    """Voar (chefes): comecam no chao e levantam voo quando ficam feridos; a acao vira prioridade."""
    ch = unit.character
    if ch.hp > ch.stats.max_hp * FLIGHT_HP_SHARE:
        return float("-inf")
    return KILL_BONUS * 10


def _best_action_at(unit: BattleUnit, dest: Pos, battle_map: BattleMap, units: list[BattleUnit],
                    catalog: GameCatalog, spells: dict[str, int]) -> AIPlan | None:
    best: AIPlan | None = None
    unit_origin = unit.pos
    danger_here = None                     # perigo na casa de onde a unidade sai (bomba de fumaca = fuga)
    if any(catalog.get_spell(sid).buff_stat == "stealth" for sid in spells) and not is_hidden(unit) and not NO_SMOKE:
        danger_here = _threat(unit, battle_map, units)
    with _at(unit, dest):
        for target in units:
            if target.is_alive and target.is_enemy_of(unit) and in_weapon_range(unit, target.pos) \
                    and not hidden_from(target, unit):
                s = _attack_score(unit, target, battle_map, units, dest)
                if best is None or s > best.score:
                    best = AIPlan(unit, dest, action="attack", target=target, score=s)
        for spell_id, max_lv in spells.items():
            spell = catalog.get_spell(spell_id)
            if spell.kind == "buff" and spell.buff_stat == "stealth":      # bomba de fumaca: esconder-se se a casa e perigosa
                if is_hidden(unit) or NO_SMOKE:
                    continue
                for lv in range(max_lv, 0, -1):
                    level = spell.level(lv)
                    if not can_pay(unit, level.mp):
                        continue
                    s = _smoke_score(unit, level, danger_here, battle_map, units)
                    if s > float("-inf") and (best is None or s > best.score):
                        best = AIPlan(unit, dest, action="spell", spell=(spell_id, lv), spell_target=dest, score=s)
                    break
                continue
            if spell.kind == "buff" and spell.buff_stat == "flight":     # chefe voador: levanta voo
                from core.combat.flight import airborne
                level = spell.level(max_lv)
                if airborne(unit) or not can_pay(unit, level.mp) or dest != unit_origin:
                    continue
                s = _flight_score(unit, battle_map, units)
                if s > float("-inf") and (best is None or s > best.score):
                    best = AIPlan(unit, dest, action="spell", spell=(spell_id, max_lv), spell_target=dest, score=s)
                continue
            if spell.kind in ("revive", "buff"):   # ressurreicao / cancoes: so o jogador decide
                continue
            for lv in range(1, max_lv + 1):
                level = spell.level(lv)
                if not can_pay(unit, level.mp):
                    continue
                from core.combat.techniques import spell_range, terrain_ok
                if not terrain_ok(unit, spell, battle_map):       # Jato d'Agua: so da agua (unit esta no destino)
                    break
                lo, hi = spell_range(unit, spell, level)
                for center in cells_in_range(battle_map, dest, lo, hi):
                    s = _spell_score(unit, spell, level, center, battle_map, units)
                    if s != float("-inf") and (best is None or s > best.score):
                        best = AIPlan(unit, dest, action="spell", spell=(spell_id, lv),
                                      spell_target=center, score=s)
    return best


def _approach(unit: BattleUnit, battle_map: BattleMap, units: list[BattleUnit],
              reach: MoveRange) -> Pos:
    """Destino alcancavel que mais encurta o caminho ate uma casa de onde se ataca um oponente."""
    full = move_range_for(unit, battle_map, units, move_points=UNREACHABLE)
    opponents = [u for u in units if u.is_alive and u.is_enemy_of(unit) and not hidden_from(u, unit)]
    goals = []
    for opp in opponents:
        from core.combat.targeting import weapon_range
        lo, hi = weapon_range(unit)
        goals.extend(c for c in cells_in_range(battle_map, opp.pos, lo, hi) if c in full.costs)
    if not goals:
        return unit.pos
    goal = min(goals, key=lambda c: full.costs[c])
    path = full.path_to(goal)
    stops = [c for c in reversed(path) if reach.can_reach(c)]   # o ponto mais avancado onde da para parar
    with_hazard = {c for c in stops if _hazard_at(unit, c, battle_map)}
    for cell in stops:
        if cell not in with_hazard:        # prefere nao terminar o turno em lava/brejo
            return cell
    return stops[0] if stops else unit.pos


def _hazard_at(unit: BattleUnit, pos: Pos, battle_map: BattleMap) -> int:
    from core.combat.affinity import hazard_pct
    with _at(unit, pos):
        return hazard_pct(unit, battle_map)


def plan_turn(unit: BattleUnit, battle_map: BattleMap, units: list[BattleUnit],
              catalog: GameCatalog, behavior: str = AGGRESSIVE) -> AIPlan:
    units = [u for u in units if u.is_alive]
    reach = move_range_for(unit, battle_map, units)
    from core.combat.techniques import usable_spells
    spells = usable_spells(unit, catalog, known_spells(unit.character, catalog))

    best: AIPlan | None = None
    for dest in sorted(reach.destinations, key=lambda p: (reach.costs[p], p)):
        plan = _best_action_at(unit, dest, battle_map, units, catalog, spells)
        if plan and (best is None or plan.score > best.score):
            best = plan
    if best is not None:
        return replace(best, path=reach.path_to(best.destination))

    if behavior == HOLD:
        return AIPlan(unit, unit.pos, path=[unit.pos])
    dest = _approach(unit, battle_map, units, reach)
    return AIPlan(unit, dest, path=reach.path_to(dest))
