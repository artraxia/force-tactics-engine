"""Coloca os drops raros de armas (lendarias e epicas) nos inimigos das fases.

    python tools/add_weapon_drops.py

A chance por inimigo e calculada para que, somando todos os inimigos daquela classe no capitulo, a
chance de a arma cair ao menos uma vez na campanha fique perto de TARGET (ex.: 45%). Chefes unicos: chance fixa.
Rode de novo depois de regenerar batalhas com os geradores de capitulo.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# arma: (classe do inimigo, capitulo, chance alvo na campanha %, fixa?)
DROPS = {
    # epicas
    "soul_reaper": ("skeletal_pharaoh", 4, 50, True),
    "saint_relic": ("skeletal_pharaoh", 4, 50, True),
    "blood_harvest": ("lava_golem", 5, 40, False),
    "ragnarok_edge": ("lava_golem", 5, 40, False),
    "wyrm_impaler": ("fire_salamander", 5, 40, False),
    "dragon_soul": ("fire_salamander", 5, 35, False),
    "poseidon_fang": ("sand_djinn", 4, 45, False),
    "phoenix_bow": ("fire_cultist", 5, 45, False),
    "widow_maker": ("nomad_raider", 4, 45, False),
    "heartseeker": ("mummy", 4, 45, False),
    "world_tree_branch": ("imp", 5, 45, False),
    "volcano_heart": ("desert_scorpion", 4, 45, False),
    # lendarias de drop
    "warlord_cleaver": ("nomad_raider", 4, 60, False),
    "ogre_club": ("lava_golem", 5, 60, False),
    "iron_fist_relic": ("mummy", 4, 60, False),
    "storm_lance": ("swamp_witch", 3, 60, False),
    "coral_spear": ("bog_lizard", 3, 60, False),
    "skull_staff": ("bog_necromancer", 3, 100, True),
    "pharaoh_flail": ("mummy", 4, 55, False),
    "bone_wand": ("zombie", 3, 70, False),
}
# acessorios / armaduras epicos (mesma regra)
ACC_DROPS = {
    "nightshade_garb": ("nomad_raider", 4, 40, False),
    "hellforged_plate": ("lava_golem", 5, 40, False),
    "void_robe": ("fire_cultist", 5, 40, False),
    "shadow_weave": ("mummy", 4, 40, False),
    "vampire_ring": ("imp", 5, 40, False),
    "seer_earring": ("sand_djinn", 4, 40, False),
    "soul_chain": ("fire_salamander", 5, 40, False),
    "berserker_band": ("desert_scorpion", 4, 40, False),
}
# consumiveis raros nos chefes (sempre caem)
ITEM_DROPS = {
    "grand_elixir": ("corrupted_druid", 2, 100, True),
    "phoenix_feather": ("bog_necromancer", 3, 100, True),
}


def battles():
    d = json.loads((ROOT / "data/campaign.json").read_text())
    bid, n = d["first_battle"], 0
    while bid:
        n += 1
        p = ROOT / "data/battles" / f"{bid}.json"
        b = json.loads(p.read_text(encoding="utf-8"))
        yield n, p, b
        bid = b.get("next")


def main() -> None:
    counts: dict[tuple[str, int], int] = {}
    for n, _, b in battles():
        cap = (n - 1) // 10 + 1
        for e in b["enemies"]:
            counts[(e["class"], cap)] = counts.get((e["class"], cap), 0) + 1
    report = []
    for n, p, b in battles():
        cap = (n - 1) // 10 + 1
        changed = False
        for e in b["enemies"]:
            for wid, (cls, wcap, target, fixed), kind in [(w, v, "weapon") for w, v in DROPS.items()] + \
                    [(w, v, "accessory") for w, v in ACC_DROPS.items()] + \
                    [(w, v, "consumable") for w, v in ITEM_DROPS.items()]:
                if e["class"] != cls or cap != wcap:
                    continue
                k = counts[(cls, cap)]
                chance = target if fixed else round(100 * (1 - (1 - target / 100) ** (1 / k)), 1)
                drops = e.setdefault("drops", [])
                drops[:] = [d for d in drops if d.get("item", {}).get("id") != wid]
                drops.append({"item": {"kind": kind, "id": wid}, "chance": max(1, chance)})
                changed = True
        if changed:
            p.write_text(json.dumps(b, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for wid, (cls, cap, target, fixed) in {**DROPS, **ACC_DROPS, **ITEM_DROPS}.items():
        k = counts.get((cls, cap), 0)
        report.append(f"{wid}: {cls} cap {cap} x{k} -> {'fixo ' if fixed else ''}{target}% na campanha")
    print("\n".join(report))


if __name__ == "__main__":
    main()
