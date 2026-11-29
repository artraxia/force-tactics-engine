"""Simula fases do Novo Jogo+ com um grupo de fim de campanha (promovido no 20 e equipado com o melhor da loja).

    python tools/balance_ngplus.py N ciclo nivel_promovido [battle_XX ...]
"""
import json, random, statistics as st, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.characters import GameCatalog
from core.characters.progression import can_promote, level_up, promote
from core.events import load_battle_definition, new_campaign, setup_battle
from core.terrain import TerrainRegistry
from core.turns import VICTORY

D = Path(__file__).resolve().parent.parent / "data"
cat = GameCatalog.from_dir(D); reg = TerrainRegistry.from_json(D / "terrains.json")
RAW = json.load(open(D / "items.json"))
N, CYCLE, PLV = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
only = sys.argv[4:] or ["battle_01", "battle_10", "battle_20", "battle_30", "battle_40", "battle_45", "battle_50"]


def best_gear(ch):
    ws = [w for k, w in cat.weapons.items() if w.price > 0 and "shop" in RAW["weapons"][k] and not w.is_epic and ch.can_equip(w)]
    if ws:
        ch.equip_weapon(max(ws, key=lambda w: ch.stats_with_weapon(w).attack + ch.stats_with_weapon(w).magic_power))
    for kind in ("armor", "shirt"):
        acs = [a for k, a in cat.accessories.items() if a.kind == kind and a.price > 0 and not a.is_epic
               and "shop" in RAW["accessories"][k] and ch.can_wear(a)]
        if acs:
            ch.equip_accessory(max(acs, key=lambda a: ch.stats_with_accessory(a).defense))
    ch.full_restore()


for bid in only:
    defn = load_battle_definition(D, bid)
    wins, lost = 0, []
    for seed in range(N):
        rng = random.Random(seed)
        state = new_campaign(D, cat, rng)
        state.set_party(state.suggested_party(len(defn.start_positions)))
        for ch in state.party:
            while ch.level < 20: level_up(ch, rng)
            if can_promote(ch): promote(ch, cat)
            while ch.level < PLV: level_up(ch, rng)
            best_gear(ch)
        state.cycle = CYCLE
        b = setup_battle(defn, state, cat, reg, rng); ts = b.start()
        b.ai_sync = __import__('os').environ.get('FT_NO_SYNC') != '1'   # FT_NO_SYNC=1: sem ataques sincronos
        while ts is not None and b.round <= 60:
            if not ts.stunned: b.execute_ai_action(b.plan_ai_turn())
            ts = b.end_turn()
        wins += b.status() == VICTORY
        lost.append(sum(1 for u in b.units if u.team == "ally" and not u.is_alive))
    print(f"{bid} {defn.name[:22]:22} {wins:3}/{N}  caidos {st.mean(lost):.1f}", flush=True)
