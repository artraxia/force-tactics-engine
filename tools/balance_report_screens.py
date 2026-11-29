"""Calibracao por tela isolada (grupo no nivel esperado). Uso: python tools/balance_report_screens.py N modo [battle_XX...]
   modo: nada | armadura | armas | tudo | orcamento (gasta 55% do ouro acumulado, maior ganho por ouro primeiro)."""
import random, statistics as st, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from pathlib import Path
from core.characters import GameCatalog
from core.characters.progression import level_up
from core.events import load_battle_definition, new_campaign, setup_battle
from core.terrain import TerrainRegistry
from core.turns import VICTORY
D = Path(__file__).resolve().parent.parent / "data"
cat = GameCatalog.from_dir(D); reg = TerrainRegistry.from_json(D / "terrains.json")
# nivel medio esperado ao ENTRAR (fim da tela anterior no autoplay) e tier de loja ja disponivel
PLAN = {"battle_01": (0, 0, 0), "battle_03": (2.8, 0, 0), "battle_04": (3.4, 1, 1), "battle_05": (4.1, 1, 1),
        "battle_02": (4.9, 2, 1), "battle_06": (5.4, 2, 1), "battle_07": (6.3, 2, 2), "battle_08": (6.8, 2, 2),
        "battle_09": (7.6, 3, 2), "battle_10": (7.5, 3, 2)}
for i in range(10):
    PLAN[f"battle_{11+i}"] = (8 + 0.35 * i, 2 if i < 5 else 3, 2 if i < 5 else 3)
for i in range(10):
    PLAN[f"battle_{21+i}"] = (11.5 + 0.35 * i, 3, 3)
for i in range(10):
    PLAN[f"battle_{31+i}"] = (15 + 0.35 * i, 3, 3)
for i in range(10):                    # cap. 5: acima de 20 o heroi ja foi promovido (nivel volta a 1)
    PLAN[f"battle_{41+i}"] = (18.5 + 0.5 * i, 3, 3)
HEAVY = {"warrior", "gladiator", "knight", "paladin"}
ROBE = {"mage", "archmage", "priest", "bishop", "turtle_priest", "turtle_bishop", "necromancer", "lich"}
N = int(sys.argv[1]); mode = sys.argv[2]           # nada | armadura | armas | tudo | orcamento
import json
def income_before():
    d = json.load(open(D / "campaign.json")); bid = d["first_battle"]; total = d.get("start_gold", 0); out = {}
    while bid:
        b = json.load(open(D / "battles" / f"{bid}.json")); out[bid] = total
        total += b["reward_gold"] + sum(e.get("gold", 0) for e in b["enemies"]); bid = b["next"]
    return out
INCOME = income_before()
SPEND = 0.55

RAW = json.load(open(D / "items.json"))


def _on_sale(entry: dict, bid: str) -> bool:
    """A arma/item ja foi vendida em alguma cidade ate esta fase (pelo capitulo de "shop")?"""
    n = int(bid.split("_")[1]); cap = (n - 1) // 10 + 1
    if "shop_battle" in entry:
        return int(entry["shop_battle"].split("_")[1]) <= n
    return "shop" in entry and entry["shop"][0] <= cap


def budget_gear(party, bid, wtier, atier):
    """Compras gulosas (maior ganho por ouro) ate gastar SPEND do ouro acumulado.
    So compra o que as cidades ja venderam ate esta fase (campo "shop" dos itens)."""
    offers = []
    for ch in party:
        if wtier:
            kinds = [ch.weapon.type] if ch.weapon else ch.char_class.weapon_types
            for w in cat.weapons.values():
                if (w.type in kinds and w.price > 0 and _on_sale(RAW["weapons"][w.id], bid) and ch.can_equip(w)):
                    st_new = ch.stats_with_weapon(w)
                    gain = (st_new.attack + st_new.magic_power) - (ch.stats.attack + ch.stats.magic_power)
                    if gain > 0: offers.append((gain / w.price, w.price, ch, "w", w))
        if atier:
            for a in cat.accessories.values():
                if a.kind in ("armor", "shirt") and a.price > 0 and _on_sale(RAW["accessories"][a.id], bid) and ch.can_wear(a):
                    gain = ch.stats_with_accessory(a).defense - ch.stats.defense
                    if gain > 0: offers.append((gain / a.price, a.price, ch, a.kind, a))
    money = INCOME[bid] * SPEND
    done = set()
    for ratio, price, ch, kind, item in sorted(offers, key=lambda o: -o[0]):
        if (ch.name, kind) in done or price > money: continue
        money -= price; done.add((ch.name, kind))
        ch.equip_weapon(cat.get_weapon(item.id, 0)) if kind == "w" else ch.equip_accessory(item)
    for ch in party: ch.full_restore()
only = [a for a in sys.argv[3:] if a.startswith("battle")]

def gear(ch, wtier, atier):
    if mode in ("armas", "tudo") and wtier:
        kinds = [ch.weapon.type] if ch.weapon else ch.char_class.weapon_types
        shop = [w for w in cat.weapons.values() if w.type in kinds and w.tier == wtier and w.price > 0 and ch.can_equip(w)]
        if shop and (not ch.weapon or max(shop, key=lambda w: w.attack).attack > ch.weapon.attack):
            ch.equip_weapon(cat.get_weapon(max(shop, key=lambda w: w.attack).id, 0))
    if mode in ("armadura", "tudo") and atier:
        cands = [a for a in cat.accessories.values() if a.kind == "armor" and ch.can_wear(a)]
        # tier pelo preco: <=300 t1, <=900 t2, resto t3 (a melhor que cabe no tier disponivel)
        tier_of = lambda a: 1 if a.price <= 300 else 2 if a.price <= 900 else 3
        cands = [a for a in cands if tier_of(a) <= atier]
        if cands:
            ch.equip_accessory(max(cands, key=lambda a: (tier_of(a), a.price)))
    ch.full_restore()

for bid, (lvl, wtier, atier) in PLAN.items():
    if only and bid not in only: continue
    defn = load_battle_definition(D, bid)
    wins, lost = 0, []
    for seed in range(N):
        rng = random.Random(seed)
        state = new_campaign(D, cat, rng)
        state.set_party(state.suggested_party(len(defn.start_positions)))
        for ch in state.party:
            target = round(lvl)
            while ch.level < min(target, 20): level_up(ch, rng)
            if target > 20:                    # promovido no nivel 20 e evoluiu mais 2 niveis por nivel "efetivo"
                from core.characters.progression import can_promote, promote
                if can_promote(ch):
                    promote(ch, cat)
                    while ch.level < 1 + 2 * (target - 20): level_up(ch, rng)
            if mode != "orcamento": gear(ch, wtier, atier)
        if mode == "orcamento": budget_gear(state.party, bid, wtier, atier)
        b = setup_battle(defn, state, cat, reg, rng); ts = b.start()
        b.ai_sync = __import__('os').environ.get('FT_NO_SYNC') != '1'   # FT_NO_SYNC=1: sem ataques sincronos
        while ts is not None and b.round <= 60:
            if not ts.stunned: b.execute_ai_action(b.plan_ai_turn())
            ts = b.end_turn()
        wins += b.status() == VICTORY
        lost.append(sum(1 for u in b.units if u.team == "ally" and not u.is_alive))
    print(f"{bid} {defn.name[:22]:22} {wins:3}/{N}  caidos {st.mean(lost):.1f}")
