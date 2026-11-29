"""Joga a campanha inteira com a IA controlando os dois lados.

Util para achar travamentos e medir a dificuldade de cada batalha. O grupo evolui de uma
batalha para a outra, como no jogo.

    python tools/autoplay.py [n_campanhas] [--vary]    (--vary: inimigos variaveis ligados)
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
from core.events import complete_battle, load_battle_definition, new_campaign, prepare_enemies, setup_battle  # noqa: E402
from core.terrain import TerrainRegistry  # noqa: E402
from core.turns import VICTORY  # noqa: E402

DATA = ROOT / "data"
MAX_ROUNDS = 60


def play_campaign(seed: int, catalog, registry, stats, vary: bool = False) -> None:
    rng = random.Random(seed)
    state = new_campaign(DATA, catalog, rng)
    while not state.finished:
        defn = load_battle_definition(DATA, state.battle_id)
        state.set_party(state.suggested_party(len(defn.start_positions)))   # formacao sugerida
        prepare_enemies(state, defn, DATA, catalog, rng, vary)
        battle = setup_battle(defn, state, catalog, registry, rng)
        ts = battle.start()
        while ts is not None and battle.round <= MAX_ROUNDS:
            if ts.stunned:                     # atordoado: perde o turno
                ts = battle.end_turn()
                continue
            plan = battle.plan_ai_turn()
            battle.execute_ai_action(plan)
            stats["actions"][(defn.id, battle.current.team, plan.action)] += 1
            positions = [u.pos for u in battle.living()]
            assert len(positions) == len(set(positions)), "duas unidades na mesma casa!"
            ts = battle.end_turn()
        status = battle.status()
        stats["result"][(defn.id, status)] += 1
        stats["rounds"][defn.id].append(battle.round)
        stats["lost"][defn.id].append(sum(1 for u in battle.units if u.team == "ally" and not u.is_alive))
        if status != VICTORY:
            return
        complete_battle(state, defn)
        stats["levels"][defn.id].append(st.mean(c.level for c in state.party))


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    n = int(args[0]) if args else 50
    vary = "--vary" in sys.argv
    catalog = GameCatalog.from_dir(DATA)
    registry = TerrainRegistry.from_json(DATA / "terrains.json")
    stats = {"result": Counter(), "actions": Counter(), "rounds": defaultdict(list),
             "lost": defaultdict(list), "levels": defaultdict(list)}
    for seed in range(n):
        play_campaign(seed, catalog, registry, stats, vary)
    print(f"{n} campanhas IA x IA" + (" (inimigos variaveis)" if vary else ""))
    for bid in sorted(stats["rounds"]):
        wins = stats["result"][(bid, VICTORY)]
        played = len(stats["rounds"][bid])
        lvl = f", nivel medio do grupo ao fim {st.mean(stats['levels'][bid]):.1f}" if stats["levels"][bid] else ""
        print(f"  {bid}: vitorias {wins}/{played}, rodadas {st.mean(stats['rounds'][bid]):.1f}, "
              f"herois caidos {st.mean(stats['lost'][bid]):.1f}{lvl}")


if __name__ == "__main__":
    main()
