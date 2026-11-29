"""Novo Jogo+ (ciclos): ao vencer a fase final, recomeca a campanha com o grupo evoluido.

Escala dos inimigos (por fase):
  nivel = poder do grupo + (nivel original - nivel esperado do grupo naquela fase) + BONUS_POR_CICLO * ciclo
  -> a "dificuldade relativa" calibrada de cada fase e mantida, mas sempre em cima do nivel atual do jogador.
  Poder do grupo = media do nivel efetivo dos herois em campo (cada promocao conta +20 niveis).
  Acima do nivel maximo da classe inimiga, o que sobra vira reforco de atributos (+3% por nivel excedente).
Elites: chance por inimigo (sobe a cada ciclo); ganham um tracos (Furioso, Blindado, Veloz, Vampirico, Regenerante).
Recompensas: mais ouro e mais chance de drop; armas raras caem ja aprimoradas (+1 por ciclo, ate o maximo).
"""
from __future__ import annotations

from core.i18n import tr

import copy
import random
from typing import TYPE_CHECKING

from core.characters import Attribute, Character, GameCatalog

if TYPE_CHECKING:
    from core.events.campaign import CampaignState

CYCLE_LEVEL_BONUS = 2           # niveis extras por ciclo
OVERFLOW_STAT_PCT = 3           # % de atributos por nivel acima do maximo da classe
CYCLE_STAT_PCT = 8              # % de atributos por ciclo (todos os inimigos)
ELITE_BASE, ELITE_PER_CYCLE, ELITE_MAX = 12, 6, 45
GOLD_PER_CYCLE = 0.25           # +25% de ouro por ciclo
DROP_PER_CYCLE = 0.5            # +50% na chance de drop por ciclo
PROMOTION_LEVELS = 20
# niveis extras por capitulo: inimigos dos capitulos iniciais (goblins, lobos) rendem menos que um heroi promovido
# do mesmo nivel; os do fim (farao, dragao) ja sao fortes. Calibrado com tools/balance_ngplus.py.
CHAPTER_EXTRA = {1: 6, 2: 5, 3: 1, 4: 1, 5: 0}


def _battle_offsets() -> dict[str, int]:
    """Ajuste fino por fase (data/ngplus.json, gerado por tools/auto_calibrate_ng.py)."""
    import json
    from pathlib import Path
    p = Path(__file__).resolve().parents[2] / "data" / "ngplus.json"
    return json.loads(p.read_text()).get("offsets", {}) if p.exists() else {}

ELITES = {
    "furioso": (tr('Furioso'), {"FOR": 25}, None),
    "blindado": (tr('Blindado'), {"DEF": 40, "CON": 20}, None),
    "veloz": (tr('Veloz'), {"DES": 35}, None),
    "vampirico": (tr('Vampirico'), {"FOR": 10}, "elite_vampiric"),
    "regenerante": (tr('Regenerante'), {"CON": 15}, "elite_regen"),
}


def expected_level(n: int) -> float:
    """Nivel medio esperado do grupo ao entrar na fase n (o mesmo da calibracao, tools/balance_report_screens.py)."""
    early = {1: 1, 2: 4.9, 3: 2.8, 4: 3.4, 5: 4.1, 6: 5.4, 7: 6.3, 8: 6.8, 9: 7.6, 10: 7.5}
    if n in early:
        return early[n]
    if n <= 20:
        return 8 + 0.35 * (n - 11)
    if n <= 30:
        return 11.5 + 0.35 * (n - 21)
    if n <= 40:
        return 15 + 0.35 * (n - 31)
    return 18.5 + 0.5 * (n - 41)


def effective_level(ch: Character) -> int:
    return ch.level + PROMOTION_LEVELS * len(ch.class_history)


def party_power(party: list[Character]) -> float:
    if not party:
        return 1.0
    return sum(effective_level(c) for c in party) / len(party)


def scale_enemies(entries: list[dict], battle_id: str, cycle: int, power: float, catalog: GameCatalog) -> list[dict]:
    """Copia das entradas de inimigos com nivel, reforco, elites e drops do ciclo."""
    n = int(battle_id.split("_")[-1])
    rng = random.Random(f"ngplus:{battle_id}:{cycle}")      # mesma fase e ciclo: sempre os mesmos elites
    elite_pct = min(ELITE_MAX, ELITE_BASE + ELITE_PER_CYCLE * (cycle - 1))
    offsets = _battle_offsets()
    out = []
    for raw in entries:
        e = copy.deepcopy(raw)
        cls = catalog.get_class(e["class"])
        base = e.get("level", 1)
        extra = CHAPTER_EXTRA.get((n - 1) // 10 + 1, 0) + offsets.get(battle_id, 0)
        target = round(power + (base - expected_level(n)) + CYCLE_LEVEL_BONUS * cycle + extra)
        target = max(base, target)
        e["level"] = min(cls.max_level, target)
        boost = CYCLE_STAT_PCT * cycle + OVERFLOW_STAT_PCT * max(0, target - cls.max_level)
        e["ng_boost"] = boost
        if rng.uniform(0, 100) < elite_pct:
            e["elite"] = rng.choice(sorted(ELITES))
        e["gold"] = round(e.get("gold", 0) * (1 + GOLD_PER_CYCLE * cycle))
        drops = []
        for d in e.get("drops", []):
            d = dict(d)
            d["chance"] = min(100, d.get("chance", 100) * (1 + DROP_PER_CYCLE * cycle))
            item = d.get("item")
            if item and item.get("kind") == "weapon":
                w = catalog.get_weapon(item["id"])
                if w.tier >= 4:
                    d["item"] = dict(item, upgrade=min(w.max_upgrade, cycle))
            drops.append(d)
        if drops:
            e["drops"] = drops
        out.append(e)
    return out


def apply_ng_traits(ch: Character, entry: dict, catalog: GameCatalog) -> None:
    """Reforco de atributos do ciclo e tracos de elite num inimigo recem-criado."""
    pct = dict.fromkeys(Attribute, entry.get("ng_boost", 0))
    elite = ELITES.get(entry.get("elite", ""))
    if elite:
        label, extra, acc = elite
        for code, v in extra.items():
            pct[Attribute(code)] += v
        ch.name = f"{ch.name} {label}"
        if acc:
            ch.equipment["elite"] = catalog.get_accessory(acc)
        ch.hp_base = round(ch.hp_base * 1.15)
    for a, p in pct.items():
        if p:
            ch.attributes[a] = round(ch.attributes[a] * (100 + p) / 100)
    if entry.get("ng_boost"):
        ch.hp_base = round(ch.hp_base * (100 + entry["ng_boost"]) / 100)
    ch.full_restore()


def start_new_game_plus(state: CampaignState, first_battle: str) -> None:
    """Recomeca a campanha no ciclo seguinte, mantendo herois, itens e ouro."""
    state.cycle += 1
    state.battle_id = first_battle
    state.completed = []
    state.enemy_rolls = {}
    state.chests = []                 # baus voltam a ficar cheios (com mais chance de epico)
    state.world_pos = state.safe_pos = state.encounter = None
    for ch in state.everyone:
        ch.full_restore()
