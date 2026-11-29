"""Garante escudos (Loja de Armaduras) e varinhas (Loja de Armas) nas cidades, por fase da campanha.

    python tools/stock_shops.py

Rode de novo depois de regenerar batalhas com os geradores de capitulo (eles reescrevem as listas das cidades).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# (a partir da tela N da cadeia: escudo, varinha)
TIERS = [(1, "buckler", "ash_wand"), (6, "iron_shield", "rune_wand"), (16, "knight_shield", "shadow_wand")]
# armas de duas maos do Barbaro (montante + malho), por tier
HEAVY = [(1, ["bronze_greatsword", "sledgehammer"]), (6, ["greatsword", "war_maul"]), (16, ["steel_greatsword", "steel_maul"])]


_ITEMS = json.loads((ROOT / "data/items.json").read_text())
WEAPONS, ACCESSORIES, CONSUMABLES = _ITEMS["weapons"], _ITEMS["accessories"], _ITEMS["consumables"]
BOOSTS = [c for c, v in CONSUMABLES.items() if v["kind"] == "boost"]   # pocoes permanentes: 2 por cidade, em rodizio


def main() -> None:
    d = json.loads((ROOT / "data/campaign.json").read_text())
    bid, n, changed = d["first_battle"], 0, []
    while bid:
        n += 1
        p = ROOT / "data/battles" / f"{bid}.json"
        b = json.loads(p.read_text(encoding="utf-8"))
        town = b.get("town")
        if town:
            shield = [s for start, s, _ in TIERS if n >= start]
            wand = [w for start, _, w in TIERS if n >= start]
            # a cidade vende o tier atual e o anterior
            cap = (n - 1) // 10 + 1
            heavy = [ws for start, ws in HEAVY if n >= start]
            add_items, add_weapons = shield[-2:], wand[-2:] + [w for ws in heavy[-2:] for w in ws]
            cap = (n - 1) // 10 + 1                     # armas com "shop": [cap_ini, cap_fim] / "shop_battle"
            for wid, w in WEAPONS.items():
                if w.get("shop_battle") == bid or ("shop" in w and w["shop"][0] <= cap <= w["shop"][1]):
                    if wid not in add_weapons:
                        add_weapons.append(wid)
            items = town.setdefault("items", [])
            snapshot = (list(items), list(town.get("weapons", [])))
            # acessorios com "shop"/"shop_battle": entram nos capitulos certos e saem dos outros
            for aid, acc in ACCESSORIES.items():
                ok = acc.get("shop_battle") == bid or ("shop" in acc and acc["shop"][0] <= cap <= acc["shop"][1])
                if ok and aid not in items and aid not in add_items:
                    add_items.append(aid)
                elif not ok and ("shop" in acc or "shop_battle" in acc) and aid in items:
                    items.remove(aid)
                    changed.append(f"{bid}: tirou {aid}")
            for cid, c in CONSUMABLES.items():
                ok = c.get("shop_battle") == bid or ("shop" in c and c["shop"][0] <= cap <= c["shop"][1])
                if ok and c["kind"] == "boost":
                    pick = {BOOSTS[(n * 2) % len(BOOSTS)], BOOSTS[(n * 2 + 1) % len(BOOSTS)]}
                    ok = cid in pick
                if ok and cid not in items and cid not in add_items:
                    add_items.append(cid)
                elif not ok and ("shop" in c or "shop_battle" in c) and cid in items:
                    items.remove(cid)
            weapons = town.setdefault("weapons", [])
            items += [i for i in add_items if i not in items]
            weapons += [w for w in add_weapons if w not in weapons]
            if (items, weapons) != snapshot:
                p.write_text(json.dumps(b, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                changed.append(f"{bid} ({town['name']}): {', '.join(add_items + add_weapons)}")
        bid = b.get("next")
    print("\n".join(changed) or "nada a mudar")


if __name__ == "__main__":
    main()
