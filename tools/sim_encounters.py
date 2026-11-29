"""Campanha IA x IA com encontros aleatorios entre as batalhas fixas (exploracao do mapa-mundi).

Mede o nivel do grupo ao chegar em cada fase de chefe, as vitorias e quanto os encontros rendem.
O grupo tenta fugir de um encontro quando o HP somado dos vivos cai abaixo de FLEE_AT; cada fase fixa pode ser
repetida ate RETRIES vezes (como um jogador tentando de novo).

    python tools/sim_encounters.py [campanhas] [encontros por fase, ex.: 0,2,4]
"""
from __future__ import annotations

import random
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.characters import GameCatalog  # noqa: E402
from core.events import (  # noqa: E402
    complete_battle, definition_from_raw, leave_encounter, load_battle_definition, new_campaign, setup_battle,
)
from core.events import encounter as enc  # noqa: E402
from core.turns import VICTORY  # noqa: E402

DATA = ROOT / "data"
MAX_ROUNDS = 60
RETRIES = 3
FLEE_AT = 0.35
DANGER_SHARE = 0.3
BOSSES = ["battle_02", "battle_07", "battle_10", "battle_15", "battle_20", "battle_25", "battle_30", "battle_35",
          "battle_40", "battle_45", "battle_50"]


def fight(battle, flee: bool) -> str:
    """Joga a batalha com a IA. Devolve "victory", "defeat", "fled" ou "timeout"."""
    ts = battle.start()
    while ts is not None and battle.round <= MAX_ROUNDS:
        if ts.stunned:
            ts = battle.end_turn()
            continue
        if flee and battle.current.team == "ally":
            allies = [u for u in battle.units if u.team == "ally"]
            hp = sum(u.character.hp for u in allies if u.is_alive)
            top = sum(u.character.stats.max_hp for u in allies)
            if hp < FLEE_AT * top:
                if enc.try_flee(battle):
                    return "fled"
                ts = battle.end_turn()
                continue
        battle.execute_ai_action(battle.plan_ai_turn())
        ts = battle.end_turn()
    status = battle.status()
    return "victory" if status == VICTORY else "defeat" if status == "defeat" else "timeout"


def play(seed: int, per_battle: int, catalog, registry, stats) -> None:
    rng = random.Random(seed)
    state = new_campaign(DATA, catalog, rng)
    while not state.finished:
        defn = load_battle_definition(DATA, state.battle_id)
        state.set_party(state.suggested_party(len(defn.start_positions)))
        for _ in range(per_battle):                         # exploracao antes da proxima fase
            raw = enc.generate(DATA, catalog, state.battle_id, rng, danger=rng.random() < DANGER_SHARE,
                               leader=state.leader)
            state.encounter = raw
            edefn = definition_from_raw(raw, DATA)
            before = sum(c.level + c.xp / 100 for c in state.party)
            eb = setup_battle(edefn, state, catalog, registry, rng)
            stats["xps"].append(eb.xp_scale)
            result = fight(eb, flee=True)
            stats["enc"][result] += 1
            stats["enc_lv"].append((sum(c.level + c.xp / 100 for c in state.party) - before) / len(state.party))
            if result == "victory":
                gold = state.inventory.gold
                complete_battle(state, edefn)
                stats["enc_gold"].append(state.inventory.gold - gold)
            else:
                leave_encounter(state)
        if defn.id in BOSSES:
            stats["boss_lv"][defn.id].append(st.mean(c.level for c in state.party))
        for attempt in range(RETRIES):
            snapshot = [c.to_dict() for c in state.everyone]
            result = fight(setup_battle(defn, state, catalog, registry, rng), flee=False)
            stats["tries"][defn.id].append(attempt + 1)
            if result == "victory":
                stats["first"][defn.id] += attempt == 0
                break
            from core.characters import Character
            restored = {d["name"]: Character.from_dict(d, catalog) for d in snapshot}
            state.party = [restored[c.name] for c in state.party]
            state.reserve = [restored[c.name] for c in state.reserve]
        else:
            stats["stuck"][defn.id] += 1
            return
        complete_battle(state, defn)
    stats["done"] += 1


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    configs = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "0,2,4").split(",")]
    catalog = GameCatalog.from_dir(DATA)
    from core.terrain import TerrainRegistry
    registry = TerrainRegistry.from_json(DATA / "terrains.json")
    results = {}
    for per in configs:
        stats = {"enc": Counter(), "enc_lv": [], "enc_gold": [], "xps": [], "boss_lv": defaultdict(list), "tries": defaultdict(list),
                 "first": Counter(), "stuck": Counter(), "done": 0}
        for seed in range(n):
            play(seed, per, catalog, registry, stats)
        results[per] = stats
        e = stats["enc"]
        total = sum(e.values())
        print(f"\n=== {per} encontros por fase, {n} campanhas: {stats['done']}/{n} concluidas"
              + (f"; parou em {dict(stats['stuck'])}" if stats["stuck"] else ""))
        if total:
            print(f"  encontros: {total}  vitorias {e['victory'] / total:.0%}  fugas {e['fled'] / total:.0%}  "
                  f"derrotas {e['defeat'] / total:.0%}  | +{st.mean(stats['enc_lv']):.2f} nivel/encontro (media "
                  f"do grupo), +{st.mean(stats['enc_gold'] or [0]):.0f} ouro/vitoria, XP media {st.mean(stats['xps']):.0%}")
    print("\nNivel medio do grupo ao ENTRAR na fase de chefe (vitoria na 1a tentativa):")
    print("  fase       " + "".join(f"{p:>16}" for p in configs))
    for b in BOSSES:
        cells = []
        for p in configs:
            s = results[p]
            lv = s["boss_lv"].get(b)
            if not lv:
                cells.append(f"{'-':>16}")
                continue
            first = s["first"][b] / max(1, len(lv))
            cells.append(f"{st.mean(lv):>9.1f} ({first:>4.0%})")
        print(f"  {b}  " + "".join(cells))


if __name__ == "__main__":
    main()
